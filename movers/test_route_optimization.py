"""Ticket 13: the server suggests the stop order of a v3 Trip.

The road router is faked at urllib: places sit on one road, a minute and a
km apart per unit. Farm B (0) and Farm A (20) are north; the Malolos Business
(50) and the Manila Business (70) are south. Best route: Farm B, Farm A,
Malolos, Manila: 70 minutes, 70 km.
"""

import io
import json
import os
import urllib.error
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from businesses.models import BulkBuyer
from businesses.test_eta import FakeRouterMixin, router_answer
from farmers.models import Crop, CropCalendar, Farm, MarketplaceListing
from movers.models import DeliveryTrip
from movers.test_trips_v3 import TripsV3TestBase
from shared.models import Address

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"

FARM_A = "15.1450, 120.5887"  # the base fixtures' Farm
MANILA = "14.5995, 120.9842"  # the base fixtures' Business
FARM_B = "15.4800, 120.5900"
MALOLOS = "14.8400, 120.8100"
ROAD = {FARM_B: 0, FARM_A: 20, MALOLOS: 50, MANILA: 70}


def pin_of(lng_lat):
    lng, lat = lng_lat
    return next(
        pin
        for pin in ROAD
        if abs(float(pin.split(",")[0]) - lat) < 1e-6
        and abs(float(pin.split(",")[1]) - lng) < 1e-6
    )


def matrix_answer(body):
    places = [ROAD[pin_of(point)] for point in body["locations"]]
    minutes = [[abs(a - b) for b in places] for a in places]
    payload = {
        "durations": [[m * 60 for m in row] for row in minutes],
        "distances": [[m * 1000 for m in row] for row in minutes],
    }

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    return Response(json.dumps(payload).encode("utf-8"))


class RouteTestBase(FakeRouterMixin, TripsV3TestBase):
    matrix_down = False

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        farm = Farm.objects.create(
            user=cls.farmer,
            address=Address.objects.create(
                street_address="North farm", gps_coordinates=FARM_B
            ),
        )
        crop = Crop.objects.create(
            farm=farm, crop_type=cls.crop.crop_type, available_stock_kg=Decimal("100")
        )
        cls.north_listing = MarketplaceListing.objects.create(
            crop=crop,
            calendar=CropCalendar.objects.create(
                crop=crop, pickup_address=farm.address
            ),
            listing_title="North tomatoes",
            listing_price_per_kg=Decimal("40.00"),
            is_active=1,
        )
        BulkBuyer.objects.create(
            user=cls.other_buyer,
            business_name="Malolos Buyer",
            address=Address.objects.create(
                street_address="Malolos market", gps_coordinates=MALOLOS
            ),
        )

    def router(self, request):
        if "/matrix" in request.full_url:
            if self.matrix_down:
                raise urllib.error.URLError("down")
            self.matrix_calls += 1
            return matrix_answer(json.loads(request.data))
        return router_answer()

    def setUp(self):
        self.matrix_calls = 0
        super().setUp()
        self.urlopen.side_effect = lambda request, **kwargs: self.router(request)
        self.malolos_api = self.login("businesses", self.other_buyer)

    def chosen(self, listing=None, client=None):
        response = self.propose(
            client=client, listing_id=(listing or self.listing).pk, quantity="10.00"
        )
        self.assertEqual(response.status_code, 201, response.data)
        order_id = response.data["order_id"]
        self.assertEqual(self.accept(order_id).status_code, 200)
        chose = self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(chose.status_code, 201, chose.data)
        return order_id

    def two_deliveries(self):
        """Farm A to Manila, and Farm B to Malolos."""
        return (
            self.chosen(),
            self.chosen(listing=self.north_listing, client=self.malolos_api),
        )

    def plan(self, order_ids, api=None, **extra):
        return (api or self.haul_api).post(
            "/api/movers/v3/trips/",
            {
                "driver_id": self.driver.pk,
                "vehicle_id": self.truck.pk,
                "order_ids": order_ids,
                **extra,
            },
            format="json",
        )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class SuggestStopOrderTests(RouteTestBase):
    def test_planning_with_optimize_suggests_the_stop_order(self):
        manila, malolos = self.two_deliveries()
        response = self.plan([manila, malolos], optimize=True)
        self.assertEqual(response.status_code, 201, response.data)
        data = response.data
        self.assertTrue(data["optimized"])
        self.assertIsNone(data["optimize_detail"])
        # Collect up north first, then drop off on the way south.
        self.assertEqual(data["pickup_order_ids"], [malolos, manila])
        self.assertEqual(data["order_ids"], [malolos, manila])
        route = data["route"]
        self.assertTrue(route["suggestion"])
        self.assertEqual(route["total_minutes"], 70)
        self.assertEqual(route["total_km"], Decimal("70.00"))
        self.assertEqual(
            [
                (
                    stop["kind"],
                    stop["sequence"],
                    stop["order_id"],
                    stop["minutes_from_start"],
                )
                for stop in route["stops"]
            ],
            [
                ("pickup", 1, malolos, 0),
                ("pickup", 2, manila, 20),
                ("dropoff", 1, malolos, 50),
                ("dropoff", 2, manila, 70),
            ],
        )
        self.assertEqual(self.matrix_calls, 1)

    def test_without_optimize_the_movers_order_stands(self):
        manila, malolos = self.two_deliveries()
        data = self.plan([manila, malolos]).data
        self.assertEqual(data["order_ids"], [manila, malolos])
        self.assertIsNone(data["route"])
        self.assertIsNone(data["pickup_order_ids"])
        self.assertEqual(self.matrix_calls, 0)

    def test_a_planned_trip_can_be_reordered_later(self):
        manila, malolos = self.two_deliveries()
        trip_id = self.plan([manila, malolos]).data["trip_id"]
        url = f"/api/movers/v3/trips/{trip_id}/optimize/"
        self.assertEqual(self.rival_api.post(url).status_code, 404)
        response = self.haul_api.post(url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["optimized"])
        self.assertEqual(response.data["order_ids"], [malolos, manila])
        # The Trip keeps both sequences.
        listed = self.haul_api.get("/api/movers/trips/").data
        trip = next(item for item in listed if item["trip_id"] == trip_id)
        self.assertEqual(trip["pickup_order_ids"], [malolos, manila])
        self.assertEqual(
            [
                (stop["order_id"], stop["pickup_sequence"], stop["dropoff_sequence"])
                for stop in trip["stops"]
            ],
            [(malolos, 1, 1), (manila, 2, 2)],
        )
        # Once it is on the road the order is the Driver's.
        self.mover_step(malolos, "picked-up")
        self.assertEqual(self.haul_api.post(url).status_code, 409)

    def test_when_no_router_answers_the_movers_order_is_kept(self):
        self.matrix_down = True
        manila, malolos = self.two_deliveries()
        with self.assertLogs("shared.routing", "WARNING"):
            response = self.plan([manila, malolos], optimize=True)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertFalse(response.data["optimized"])
        self.assertEqual(
            response.data["optimize_detail"],
            "Road travel times are unavailable right now, so your stop order was kept.",
        )
        self.assertEqual(response.data["order_ids"], [manila, malolos])
        self.assertIsNone(response.data["route"])

    def test_after_the_first_pickup_stops_get_clock_times_along_the_route(self):
        manila, malolos = self.two_deliveries()
        trip_id = self.plan([manila, malolos], optimize=True).data["trip_id"]
        self.mover_step(malolos, "picked-up")
        listed = self.haul_api.get("/api/movers/trips/").data
        trip = next(item for item in listed if item["trip_id"] == trip_id)
        started = (
            DeliveryTrip.objects.get(pk=trip_id)
            .deliveries.get(order_id=malolos)
            .order.terms.picked_up_at
        )
        stops = trip["route"]["stops"]
        self.assertEqual(
            [stop["arrives_at"] for stop in stops],
            [started + timedelta(minutes=m) for m in (0, 20, 50, 70)],
        )
        # Each drop-off's ETA follows the route, not the direct drive.
        self.assertEqual(
            [stop["eta"]["arrives_at"] for stop in trip["stops"]],
            [started + timedelta(minutes=50), started + timedelta(minutes=70)],
        )
        self.assertEqual(trip["eta"], started + timedelta(minutes=70))
        self.assertTrue(trip["eta_is_estimate"])

    def test_a_delivery_leaving_the_trip_clears_the_suggestion(self):
        manila, malolos = self.two_deliveries()
        trip_id = self.plan([manila, malolos], optimize=True).data["trip_id"]
        released = self.haul_api.post(f"/api/movers/v3/deliveries/{manila}/release/")
        self.assertEqual(released.status_code, 200, released.data)
        listed = self.haul_api.get("/api/movers/trips/").data
        trip = next(item for item in listed if item["trip_id"] == trip_id)
        self.assertEqual(trip["order_ids"], [malolos])
        self.assertIsNone(trip["route"])
        self.assertIsNone(trip["pickup_order_ids"])
