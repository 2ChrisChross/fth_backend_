"""Capstone ticket 09: a Mover filters and sorts the Open Deliveries, and saves
the filters they use as their defaults."""

import os
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.contrib.auth.hashers import make_password
from django.utils import timezone

from businesses.delivery_fees import RoadRoute
from businesses.test_orders_v3 import PASSWORD, OrderFlowTestBase
from movers.models import Mover
from movers.open_delivery_filters import NO_BASE
from shared.models import Address, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
URL = "/api/movers/open-deliveries/"
SAVED = "/api/movers/open-deliveries/filters/"
FILTER_NAMES = (
    "max_km",
    "max_km_to_pickup",
    "max_km_from_dropoff",
    "pickup_from",
    "pickup_to",
    "min_kg",
    "max_kg",
    "min_lead_days",
    "max_lead_days",
    "fits_my_vehicles",
    "sort",
)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class OpenDeliveryFilterTests(OrderFlowTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        user = User.objects.create(
            username="filter_haul",
            password_hash=make_password(PASSWORD),
            role=resolve_enum_order_id("role", "Mover_Manager"),
            is_verified=1,
        )
        cls.haul = Mover.objects.create(user=user, mover_name="Haul Co")

    def setUp(self):
        super().setUp()
        self.mover_api = self.login("movers", self.haul.user)

    def order(self, km="30.00", kg="10.00", days=3):
        """An Open Delivery of ``kg`` over ``km`` of road, picked up in
        ``days`` days."""
        self.road_distance.return_value = RoadRoute(Decimal(km), 45)
        order_id = self.propose(quantity=kg).data["order_id"]
        self.assertEqual(self.accept(order_id, days=days).status_code, 200)
        return order_id

    def listed(self, **params):
        response = self.mover_api.get(URL, params)
        self.assertEqual(response.status_code, 200, response.data)
        return [item["order_id"] for item in response.data]

    def test_max_km_keeps_deliveries_within_that_road_distance(self):
        near = self.order(km="20.00")
        far = self.order(km="60.00")
        self.assertEqual(self.listed(max_km="20"), [near])
        self.assertEqual(self.listed(max_km="60"), [near, far])

    def test_pickup_from_and_to_keep_pickup_dates_in_that_range(self):
        soon = self.order(days=1)
        middle = self.order(days=4)
        late = self.order(days=9)
        start = (timezone.localdate() + timedelta(days=2)).isoformat()
        end = (timezone.localdate() + timedelta(days=4)).isoformat()
        self.assertEqual(self.listed(pickup_from=start), [middle, late])
        self.assertEqual(self.listed(pickup_to=end), [soon, middle])
        self.assertEqual(self.listed(pickup_from=start, pickup_to=end), [middle])

    def test_min_and_max_kg_keep_deliveries_of_that_weight(self):
        light = self.order(kg="5.00")
        middle = self.order(kg="20.00")
        heavy = self.order(kg="40.00")
        self.assertEqual(self.listed(min_kg="20"), [middle, heavy])
        self.assertEqual(self.listed(max_kg="20"), [light, middle])
        self.assertEqual(self.listed(min_kg="6", max_kg="39.5"), [middle])
        refused = self.mover_api.get(URL, {"min_kg": "30", "max_kg": "10"})
        self.assertEqual(refused.status_code, 400)
        self.assertIn("max_kg", refused.data)

    def test_lead_days_count_the_days_from_today_to_the_pickup_date(self):
        today = self.order(days=0)
        in_two = self.order(days=2)
        in_six = self.order(days=6)
        self.assertEqual(self.listed(min_lead_days="1"), [in_two, in_six])
        self.assertEqual(self.listed(max_lead_days="2"), [today, in_two])
        self.assertEqual(self.listed(min_lead_days="2", max_lead_days="5"), [in_two])
        for params in ({"min_lead_days": "1.5"}, {"max_lead_days": "-1"}):
            with self.subTest(params):
                self.assertEqual(self.mover_api.get(URL, params).status_code, 400)
        refused = self.mover_api.get(URL, {"min_lead_days": "4", "max_lead_days": "1"})
        self.assertIn("max_lead_days", refused.data)

    def test_sort_orders_by_pickup_date_fee_fee_per_km_weight_or_distance(self):
        # Fees from the starting Rate Card: up to 20 kg ₱49 + ₱6/km, up to
        # 300 kg ₱115 + ₱20/km.
        a = self.order(km="10.00", kg="10.00", days=3)  # ₱109, ₱10.90/km
        b = self.order(km="50.00", kg="25.00", days=1)  # ₱1,115, ₱22.30/km
        c = self.order(km="30.00", kg="15.00", days=5)  # ₱229, ₱7.63/km
        for sort, expected in (
            (None, [b, a, c]),
            ("pickup_date", [b, a, c]),
            ("-pickup_date", [c, a, b]),
            ("fee", [a, c, b]),
            ("-fee", [b, c, a]),
            ("fee_per_km", [c, a, b]),
            ("-fee_per_km", [b, a, c]),
            ("weight", [a, c, b]),
            ("-weight", [b, c, a]),
            ("distance", [a, c, b]),
            ("-distance", [b, c, a]),
        ):
            with self.subTest(sort):
                params = {"sort": sort} if sort else {}
                self.assertEqual(self.listed(**params), expected)
        refused = self.mover_api.get(URL, {"sort": "nearest"})
        self.assertEqual(refused.status_code, 400)
        self.assertIn("sort", refused.data)

    def based_at(self, gps):
        """Give the Mover a registered address with this map pin."""
        self.haul.address = Address.objects.create(
            street_address="Depot", gps_coordinates=gps
        )
        self.haul.save(update_fields=["address"])

    def test_distance_from_the_movers_address_is_straight_line_km(self):
        # The Farm pin is 74 km in a straight line from the Buyer's Market pin.
        order_id = self.order()
        self.based_at("15.1450, 120.5887")  # at the Farm
        self.assertEqual(self.listed(max_km_to_pickup="5"), [order_id])
        self.assertEqual(self.listed(max_km_from_dropoff="70"), [])
        self.assertEqual(self.listed(max_km_from_dropoff="80"), [order_id])
        self.based_at("14.5995, 120.9842")  # at the Market
        self.assertEqual(self.listed(max_km_to_pickup="70"), [])
        self.assertEqual(self.listed(max_km_from_dropoff="5"), [order_id])
        both = {"max_km_to_pickup": "80", "max_km_from_dropoff": "5"}
        self.assertEqual(self.listed(**both), [order_id])

    def test_a_delivery_without_a_map_pin_is_left_out_of_distance_from(self):
        self.order()
        self.based_at("15.1450, 120.5887")
        Address.objects.filter(pk=self.farm_address.pk).update(gps_coordinates="")
        self.assertEqual(self.listed(max_km_to_pickup="500"), [])
        self.assertEqual(len(self.listed(max_km_from_dropoff="500")), 1)

    def test_a_mover_without_an_address_pin_is_told_why_distance_from_fails(self):
        self.order()
        for gps in (None, "", "Region III"):
            if gps is None:
                self.haul.address = None
                self.haul.save(update_fields=["address"])
            else:
                self.based_at(gps)
            for name in ("max_km_to_pickup", "max_km_from_dropoff"):
                with self.subTest(gps=gps, name=name):
                    response = self.mover_api.get(URL, {name: "20"})
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.data[name], [NO_BASE])
        # The other filters still work without one.
        self.assertEqual(len(self.listed(max_km="50")), 1)

    def test_a_mover_saves_their_filters_as_defaults(self):
        saved = self.mover_api.get(SAVED)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.data, dict.fromkeys(FILTER_NAMES))
        sent = {"max_km": "40", "min_kg": "5.5", "pickup_from": "", "sort": "-fee"}
        response = self.mover_api.put(SAVED, sent, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        expected = dict.fromkeys(FILTER_NAMES) | {
            "max_km": Decimal("40"),
            "min_kg": Decimal("5.5"),
            "sort": "-fee",
        }
        self.assertEqual(response.data, expected)
        self.assertEqual(self.mover_api.get(SAVED).data, expected)
        # Saving replaces them all; an empty body clears them.
        self.mover_api.put(SAVED, {"max_lead_days": 3}, format="json")
        self.assertEqual(
            self.mover_api.get(SAVED).data,
            dict.fromkeys(FILTER_NAMES) | {"max_lead_days": 3},
        )
        self.mover_api.put(SAVED, {}, format="json")
        self.assertEqual(self.mover_api.get(SAVED).data, dict.fromkeys(FILTER_NAMES))

    def test_saved_filters_are_checked_like_query_filters(self):
        self.mover_api.put(SAVED, {"max_km": "40"}, format="json")
        for body, field, message in (
            ({"max_km": "far"}, "max_km", None),
            ({"min_kg": "9", "max_kg": "1"}, "max_kg", None),
            ({"max_km_to_pickup": "20"}, "max_km_to_pickup", NO_BASE),
        ):
            with self.subTest(body):
                response = self.mover_api.put(SAVED, body, format="json")
                self.assertEqual(response.status_code, 400)
                if message:
                    self.assertEqual(response.data[field], [message])
                self.assertIn(field, response.data)
        # Nothing refused was saved.
        self.assertEqual(self.mover_api.get(SAVED).data["max_km"], Decimal("40"))
        self.based_at("15.1450, 120.5887")
        response = self.mover_api.put(SAVED, {"max_km_to_pickup": 20}, format="json")
        self.assertEqual(response.data["max_km_to_pickup"], Decimal("20"))

    def test_filters_that_cannot_be_read_are_refused_by_name(self):
        self.order()
        later = (timezone.localdate() + timedelta(days=5)).isoformat()
        sooner = timezone.localdate().isoformat()
        for params, field in (
            ({"max_km": "far"}, "max_km"),
            ({"max_km": "-1"}, "max_km"),
            ({"pickup_from": "next week"}, "pickup_from"),
            ({"pickup_from": later, "pickup_to": sooner}, "pickup_to"),
        ):
            with self.subTest(params):
                response = self.mover_api.get(URL, params)
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.data)
        # An empty value is not a filter.
        self.assertEqual(len(self.listed(max_km="", pickup_from="")), 1)
