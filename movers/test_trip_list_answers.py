"""Performance ticket 11: the Mover's Trips list answers exactly as each Trip
does alone, in a number of queries that doesn't grow with the Trips.

The fixture is rich on purpose: v1 Trips Planned (with the Mover's ETA), In
transit and Completed; an old Trip with no Driver and no stops; v3 Trips
with a Suggested Stop Order and with the Mover's own, Planned, In transit
(so drop-offs have clock-time ETAs) and Completed; a Trip a Delivery was
released from, one every Delivery left (removed, so not listed), one whose
released Delivery still points at it (old data), and the rival Mover's Trip.

With ``FTH_TRIPS_SNAPSHOT=<file>`` the test also writes every answer (the
lists, and each planning, reordering and status answer met on the way) to
that file the first time and compares with it after: run it once before a
change and once after to show the answers are byte for byte the same.
"""

import json
import os
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

from django.db import connection
from django.utils import timezone
from rest_framework.renderers import JSONRenderer

from businesses.test_order_list_answers import Clock, Numbered
from farmers.models import Crop
from movers.models import (
    TRIP_PLANNED,
    Delivery,
    DeliveryAssignment,
    DeliveryTrip,
    Driver,
    Vehicle,
)
from movers.operations import trip_data
from movers.test_route_optimization import RouteTestBase
from movers.test_trips import TripModuleTestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
SNAPSHOT = os.environ.get("FTH_TRIPS_SNAPSHOT")

LISTS = (
    "trips/",
    "trips/?limit=3",
    "trips/?limit=4&offset=2",
    "trips/?limit=100",
)


class TripNumbered(Numbered):
    """Also numbers ``planned_by``, the Mover Manager's account id, and the
    Order ids in ``pickup_order_ids``."""

    def walk(self, value, key=None):
        if key == "planned_by" and isinstance(value, int):
            return self("user_id", value)
        if key == "pickup_order_ids" and isinstance(value, list):
            return super().walk(value, "order_ids")
        return super().walk(value, key)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class TripListAnswersTestBase(RouteTestBase, TripModuleTestBase):
    def setUp(self):
        super().setUp()
        Crop.objects.update(available_stock_kg=Decimal("100000"))
        self.said = []
        self.carriers = 0

    # ---- Trips in every state ----

    def carrier(self):
        """A new Driver and 100 kg Vehicle of Haul Co's, free to plan with."""
        self.carriers += 1
        number = self.carriers
        driver = Driver.objects.create(
            mover=self.haul,
            full_name=f"Driver {number}",
            phone_number=f"0917{number:07d}",
            licence_number=f"LIC{number}",
        )
        vehicle = Vehicle.objects.create(
            user=self.haul.user,
            mover=self.haul,
            plate_number=f"BIG {number}",
            max_weight_capacity_kg=Decimal("100"),
            max_volume_capacity_m3=Decimal("10"),
            body_type=1,
        )
        return driver, vehicle

    def record(self, label, response, status=200):
        self.assertEqual(response.status_code, status, response.content[:300])
        self.said.append((label, response.content.decode()))
        return response.json()

    def plan_on(self, url, order_ids, carrier=None, api=None, **extra):
        driver, vehicle = carrier or self.carrier()
        response = (api or self.haul_api).post(
            f"/api/movers/{url}",
            {
                "driver_id": driver.pk,
                "vehicle_id": vehicle.pk,
                "order_ids": order_ids,
                **extra,
            },
            format="json",
        )
        return self.record(f"POST {url}", response, status=201)["trip_id"]

    def v1_trip(self, count, *statuses, **extra):
        trip_id = self.plan_on(
            "trips/", [self.v1_order("5") for _ in range(count)], **extra
        )
        for status in statuses:
            response = self.haul_api.patch(
                f"/api/movers/trips/{trip_id}/", {"trip_status": status}, format="json"
            )
            self.record("PATCH trips/{id}/", response)
        return trip_id

    def v3_trip(self, order_ids, **extra):
        return self.plan_on("v3/trips/", order_ids, **extra)

    def picked_up(self, order_id):
        self.record("picked-up", self.mover_step(order_id, "picked-up"))

    def arrived(self, order_id):
        self.record("arrived", self.arrive(order_id))

    def reorder(self, trip_id, pickups, dropoffs=None):
        body = {"pickup_order_ids": pickups}
        if dropoffs:
            body["order_ids"] = dropoffs
        response = self.haul_api.put(
            f"/api/movers/v3/trips/{trip_id}/stops/", body, format="json"
        )
        self.record("PUT v3/trips/{id}/stops/", response)

    def suggest(self, trip_id):
        response = self.haul_api.post(f"/api/movers/v3/trips/{trip_id}/optimize/")
        self.record("POST v3/trips/{id}/optimize/", response)

    def release(self, order_id):
        response = self.haul_api.post(f"/api/movers/v3/deliveries/{order_id}/release/")
        self.record("release", response)

    def round(self):
        """One of each kind of Trip."""
        # v1: Planned with the Mover's ETA, In transit, Completed.
        eta = (timezone.now() + timedelta(days=2)).isoformat()
        self.v1_trip(2, eta=eta)
        self.v1_trip(1, 2)
        self.v1_trip(2, 2, 3)
        # An old Trip: no Driver, no one who planned it, no stops.
        old = DeliveryTrip.objects.create(trip_status=TRIP_PLANNED)
        updated = DeliveryAssignment.objects.filter(order_id=self.v1_order()).update(
            trip=old
        )
        self.assertEqual(updated, 1)

        # v3, Planned: a Suggested Stop Order, and the Mover's own with an ETA.
        self.v3_trip(list(self.two_deliveries()), optimize=True)
        first, second = self.two_deliveries()
        trip_id = self.v3_trip([first, second], eta=eta)
        self.reorder(trip_id, [second, first], [second, first])
        # The Mover's pickup order only, on a third Delivery.
        first, third = self.chosen(), self.chosen()
        trip_id = self.v3_trip([first, third])
        self.reorder(trip_id, [third, first])
        # Suggested later, after planning.
        trip_id = self.v3_trip(list(self.two_deliveries()))
        self.suggest(trip_id)

        # v3, In transit: the first pickup gives drop-offs a clock time.
        first, second = self.two_deliveries()
        self.v3_trip([first, second], optimize=True)
        self.picked_up(second)
        first, second = self.two_deliveries()
        trip_id = self.v3_trip([first, second])
        self.reorder(trip_id, [first, second])
        self.picked_up(first)
        self.arrived(first)

        # v3, Completed.
        first, second = self.two_deliveries()
        self.v3_trip([first, second], optimize=True)
        for order_id in (second, first):
            self.picked_up(order_id)
            self.arrived(order_id)

        # A Delivery released from a Planned Trip; one stays on it.
        first, second = self.two_deliveries()
        self.v3_trip([first, second], optimize=True)
        self.release(first)
        # Every Delivery released: the Trip is removed, and not listed.
        alone = self.chosen()
        self.v3_trip([alone])
        self.release(alone)
        # Old data: a released Delivery that still points at its Trip.
        first, second = self.two_deliveries()
        trip_id = self.v3_trip([first, second])
        self.picked_up(first)
        Delivery.objects.filter(order_id=second).update(released_at=timezone.now())

    def rival_trip(self):
        response = self.propose(quantity="10.00")
        self.assertEqual(response.status_code, 201, response.data)
        order_id = response.data["order_id"]
        self.assertEqual(self.accept(order_id).status_code, 200)
        chose = self.rival_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(chose.status_code, 201, chose.data)
        self.plan_on(
            "v3/trips/",
            [order_id],
            carrier=(self.rival_driver, self.rival_truck),
            api=self.rival_api,
        )

    # ---- What the Mover app gets ----

    def answers(self):
        found = {}
        for name, api in (("haul", self.haul_api), ("rival", self.rival_api)):
            for url in LISTS:
                response = api.get(f"/api/movers/{url}")
                self.assertEqual(response.status_code, 200, response.content[:300])
                found[f"{name} {url}"] = response.content.decode()
        return found

    def count(self, api, url):
        statements = []

        def record(execute, sql, params, many, context):
            statements.append(sql)
            return execute(sql, params, many, context)

        with connection.execute_wrapper(record):
            response = api.get(f"/api/movers/{url}")
        self.assertEqual(response.status_code, 200, response.content[:300])
        return len(statements)


class TripListAnswersTests(TripListAnswersTestBase):
    def test_each_listed_trip_answers_as_it_does_alone(self):
        with patch("django.utils.timezone.now", Clock()):
            self.round()
            self.rival_trip()
            answers = self.answers()
            listed = json.loads(answers["haul trips/"])
            alone = [
                json.loads(
                    JSONRenderer().render(
                        trip_data(
                            DeliveryTrip.objects.select_related("driver").get(
                                pk=item["trip_id"]
                            )
                        )
                    )
                )
                for item in listed
            ]
        self.assertEqual(listed, alone)
        # The fixture holds what it says it does.
        self.assertEqual(len(listed), 13)
        kinds = {
            (trip["flow"], trip["trip_status"], trip["stop_order_source"])
            for trip in listed
        }
        for kind in (
            ("v1", 1, "mover"),
            ("v1", 2, "mover"),
            ("v1", 3, "mover"),
            ("v3", 1, "suggested"),
            ("v3", 1, "mover"),
            ("v3", 2, "suggested"),
            ("v3", 2, "mover"),
            ("v3", 3, "suggested"),
        ):
            self.assertIn(kind, kinds)
        self.assertIn([], [trip["stops"] for trip in listed])
        self.assertIn(None, [trip["driver_name"] for trip in listed])
        self.assertTrue(any(trip["eta_is_estimate"] for trip in listed))
        self.assertTrue(
            any(
                stop["eta"] and stop["eta"]["arrives_at"]
                for trip in listed
                for stop in trip["stops"]
            )
        )
        self.assertEqual(json.loads(answers["rival trips/"])[0]["flow"], "v3")
        self.assertEqual(len(json.loads(answers["rival trips/"])), 1)
        self.assertEqual(json.loads(answers["haul trips/?limit=3"])["count"], 13)
        if SNAPSHOT:
            numbered = TripNumbered()
            text = json.dumps(
                [(label, numbered.walk(json.loads(body))) for label, body in self.said]
                + [
                    (route, numbered.walk(json.loads(answer)))
                    for route, answer in answers.items()
                ],
                indent=1,
                ensure_ascii=False,
            )
            path = Path(SNAPSHOT)
            if not path.exists():
                path.write_text(text, encoding="utf-8")
            self.assertEqual(text, path.read_text(encoding="utf-8"))

    def test_queries_do_not_grow_with_the_trips(self):
        self.round()
        self.rival_trip()
        routes = [(self.haul_api, url) for url in LISTS] + [(self.rival_api, "trips/")]
        before = [self.count(api, url) for api, url in routes]
        self.round()
        self.round()
        after = [self.count(api, url) for api, url in routes]
        self.assertEqual(after, before)
