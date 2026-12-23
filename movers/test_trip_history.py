"""Leaving a Trip keeps its history (soft deletes ticket 02, the owner's
rule: nothing a person gave us is erased). ``TRIP_MANIFESTS`` still means
"on the Trip now"; a Delivery that leaves its Trip before pickup is first
copied into ``TRIP_MANIFEST_HISTORY`` (its stop places, when it was added,
when it left and why), in the same transaction."""

import os
from unittest import skipUnless

from django.utils import timezone

from businesses.test_cancellation import MoneyTestBase
from movers.models import Delivery, TripManifest, TripManifestHistory

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
Why = TripManifestHistory.Why


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class LeavingATripKeepsHistoryTests(MoneyTestBase):
    def give_back(self, order_id):
        return self.haul_api.post(f"/api/movers/v3/deliveries/{order_id}/release/")

    def planned(self, count=1):
        order_ids = [self.chosen_order() for _ in range(count)]
        before = timezone.now()
        response = self.plan(order_ids)
        self.assertEqual(response.status_code, 201, response.data)
        self.planned_between = (before, timezone.now())
        return response.data["trip_id"], order_ids

    def test_giving_back_answers_as_before_and_keeps_the_stop(self):
        trip_id, (first, second) = self.planned(count=2)
        TripManifest.objects.filter(trip_id=trip_id, order_id=second).update(
            pickup_sequence=1, pickup_minutes=12, dropoff_minutes=40
        )
        response = self.give_back(second)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["strike"], False)
        # Only what is on the Trip now is live.
        self.assertEqual(
            list(
                TripManifest.objects.filter(trip_id=trip_id).values_list(
                    "order_id", flat=True
                )
            ),
            [first],
        )
        kept = TripManifestHistory.objects.get()
        self.assertEqual(
            (kept.trip_id, kept.order_id, kept.dropoff_sequence, kept.why),
            (trip_id, second, 2, Why.GIVEN_BACK),
        )
        self.assertEqual(
            (kept.pickup_sequence, kept.pickup_minutes, kept.dropoff_minutes),
            (1, 12, 40),
        )
        self.assertTrue(
            self.planned_between[0] <= kept.added_at <= self.planned_between[1]
        )
        self.assertEqual(
            kept.left_at, Delivery.objects.get(order_id=second).released_at
        )
        # The Trip the Mover sees is unchanged by the history.
        listed = {
            item["trip_id"]: item
            for item in self.haul_api.get("/api/movers/trips/").data
        }
        self.assertIn(trip_id, listed)

    def test_a_no_show_staff_record_says_so(self):
        trip_id, (order_id,) = self.planned()
        response = self.staff_post(action="no_show", order_id=order_id, note="Gone")
        self.assertEqual(response.status_code, 302)
        kept = TripManifestHistory.objects.get()
        self.assertEqual((kept.trip_id, kept.why), (trip_id, Why.NO_SHOW))

    def test_an_order_that_ends_takes_its_delivery_off_the_trip(self):
        trip_id, (order_id,) = self.planned()
        self.assertEqual(self.cancel(order_id, "farmer").status_code, 302)
        kept = TripManifestHistory.objects.get()
        self.assertEqual(
            (kept.trip_id, kept.order_id, kept.why),
            (trip_id, order_id, Why.ORDER_ENDED),
        )
        self.assertFalse(TripManifest.objects.filter(order_id=order_id).exists())

    def test_a_delivery_can_go_on_a_trip_again_after_it_left(self):
        first_trip, (order_id,) = self.planned()
        self.assertEqual(self.give_back(order_id).status_code, 200)
        response = self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(response.status_code, 201, response.data)
        response = self.plan([order_id])
        self.assertEqual(response.status_code, 201, response.data)
        second_trip = response.data["trip_id"]
        live = TripManifest.objects.get(order_id=order_id)
        self.assertEqual((live.trip_id, live.dropoff_sequence), (second_trip, 1))
        self.assertIsNotNone(live.added_at)
        self.assertEqual(
            list(TripManifestHistory.objects.values_list("trip_id", flat=True)),
            [first_trip],
        )
        # And it can leave again: each departure is kept.
        self.assertEqual(self.give_back(order_id).status_code, 200)
        self.assertEqual(
            sorted(TripManifestHistory.objects.values_list("trip_id", flat=True)),
            sorted([first_trip, second_trip]),
        )
