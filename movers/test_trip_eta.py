"""Ticket 02: the ETA of a Mover's Deliveries and of each stop on a Trip.

The road router is faked at urllib (businesses/test_eta.py); every route is
30 km and 45 minutes.
"""

import os
from datetime import timedelta
from unittest import skipUnless

from django.utils import timezone

from businesses.models import OrderTerms
from businesses.test_eta import FakeRouterMixin
from movers.test_trips_v3 import TripsV3TestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DeliveryEtaTests(FakeRouterMixin, TripsV3TestBase):
    def delivery(self, order_id):
        listed = self.haul_api.get("/api/movers/v3/deliveries/").data
        return next(item for item in listed if item["order_id"] == order_id)

    def test_open_and_chosen_deliveries_carry_the_travel_time_and_eta(self):
        order_id = self.accepted_order(days=2)
        pickup = timezone.localdate() + timedelta(days=2)
        same_day = {
            "estimate": True,
            "arrives_on": pickup,
            "arrives_at": None,
            "travel_minutes": 45,
        }
        open_item = next(
            item
            for item in self.haul_api.get("/api/movers/open-deliveries/").data
            if item["order_id"] == order_id
        )
        self.assertEqual(open_item["travel_minutes"], 45)
        self.assertEqual(open_item["eta"], same_day)
        self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(self.delivery(order_id)["eta"], same_day)

        self.plan([order_id])
        picked = self.mover_step(order_id, "picked-up").data
        left = OrderTerms.objects.get(order_id=order_id).picked_up_at
        self.assertEqual(picked["eta"]["arrives_at"], left + timedelta(minutes=45))
        self.assertEqual(self.arrive(order_id).data["eta"], None)

    def trip(self, trip_id):
        listed = self.haul_api.get("/api/movers/trips/").data
        return next(item for item in listed if item["trip_id"] == trip_id)

    def test_each_stop_has_an_eta_and_the_trip_defaults_to_the_last_one(self):
        first, second = self.chosen_order(), self.chosen_order()
        planned = self.plan([second, first]).data
        self.assertEqual(
            [(stop["order_id"], stop["dropoff_sequence"]) for stop in planned["stops"]],
            [(second, 1), (first, 2)],
        )
        self.assertTrue(
            all(stop["eta"]["arrives_at"] is None for stop in planned["stops"])
        )
        # Before anything is picked up there is no clock time to show.
        self.assertIsNone(planned["eta"])
        self.assertFalse(planned["eta_is_estimate"])

        self.mover_step(second, "picked-up")
        self.mover_step(first, "picked-up")
        trip = self.trip(planned["trip_id"])
        last = OrderTerms.objects.get(order_id=first).picked_up_at + timedelta(
            minutes=45
        )
        self.assertEqual(trip["stops"][1]["eta"]["arrives_at"], last)
        self.assertEqual(trip["eta"], last)
        self.assertTrue(trip["eta_is_estimate"])

    def test_an_eta_the_mover_typed_stays_the_trips_eta(self):
        order_id = self.chosen_order()
        typed = (timezone.now() + timedelta(hours=5)).replace(microsecond=0)
        response = self.haul_api.post(
            "/api/movers/v3/trips/",
            {
                "driver_id": self.driver.pk,
                "vehicle_id": self.truck.pk,
                "order_ids": [order_id],
                "eta": typed.isoformat(),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.mover_step(order_id, "picked-up")
        trip = self.trip(response.data["trip_id"])
        self.assertEqual(trip["eta"], typed)
        self.assertFalse(trip["eta_is_estimate"])
        self.assertIsNotNone(trip["stops"][0]["eta"]["arrives_at"])
