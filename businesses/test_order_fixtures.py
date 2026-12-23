"""The Orders the portal JavaScript tests read are the server's own output
(architecture ticket 01, seam 3), so the two can't drift.

This test builds an Order in each state through the real flows, gives every
timestamp a fixed value (Wednesday 16 December 2026, 6 PM in Manila, the
JavaScript tests' "now"), renders the Buyer's, the Farmer's and the Mover's
projections as the APIs do, numbers the ids from fixed bases, and compares
the result with ``shared/test_data/orders_v3.json``. After a change to what
the server sends, write the file again with::

    FTH_WRITE_ORDER_FIXTURES=1 python manage.py test businesses.test_order_fixtures

and commit it with the change.
"""

import json
import os
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import skipUnless
from zoneinfo import ZoneInfo

from django.conf import settings
from rest_framework.renderers import JSONRenderer

from businesses.buyer_record import with_buyer_record
from businesses.models import OrderStatusChange, OrderTerms
from businesses.new_commitments import RATINGS_DUE, RATINGS_DUE_TEXT
from businesses.order_flow import close_unpaid
from businesses.order_policy import MOVER, Reason, Viewer, mover_viewer
from businesses.orders_v3 import buyer_order_data, buyer_terms
from businesses.problems import settle_problem
from businesses.test_cancellation import MoneyTestBase
from farmers.models import MarketplaceListing
from farmers.orders_v3 import farmer_order_data, farmer_terms
from movers.models import Delivery, Driver, Vehicle
from movers.open_deliveries import (
    chosen_delivery_data,
    deliveries_of,
    open_deliveries,
    open_deliveries_data,
)
from movers.vehicle_fit import mover_vehicles
from payments.models import Payment

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
FIXTURES = Path(settings.BASE_DIR) / "shared" / "test_data" / "orders_v3.json"
MANILA = ZoneInfo("Asia/Manila")
NOW = datetime(2026, 12, 16, 18, 0, tzinfo=MANILA)
TOMORROW = date(2026, 12, 17)


def at(hours):
    return NOW + timedelta(hours=hours)


# When each step happened, in hours from NOW, unless a case says otherwise.
TIMES = {
    "proposed_at": -50,
    "accepted_at": -48,
    "picked_up_at": -3,
    "arrived_at": -2,
    "payment_requested_at": -2,
    "payment_reminded_at": None,
    "payment_overdue_at": None,
    "problem_reported_at": -1,
    "problem_settled_at": -0.5,
    "completed_at": -0.25,
    "unchosen_offered_at": -6,
    "unchosen_alerted_at": None,
    "switched_to_pickup_at": -5,
}
STEP_TIME = {
    "proposed": "proposed_at",
    "accepted": "accepted_at",
    "picked_up": "picked_up_at",
    "arrived": "arrived_at",
    "completed": "completed_at",
}
# Ids are numbered from these bases, in the order they are met.
ID_BASES = {
    "order": 101,
    "user": 1,
    "listing": 5,
    "crop": 6,
    "delivery": 201,
    "trip": 301,
    "payment": 401,
    "vehicle": 501,
}
ID_KEYS = {
    "order_id": "order",
    "buyer_id": "user",
    "farmer_id": "user",
    "user_id": "user",
    "listing_id": "listing",
    "crop_id": "crop",
    "delivery_id": "delivery",
    "trip_id": "trip",
    "payment_id": "payment",
    "vehicle_id": "vehicle",
}


class Ids:
    """Stable ids for the fixtures: each real id, by kind, gets the next
    number from its base the first time it is met."""

    def __init__(self):
        self.seen = {kind: {} for kind in ID_BASES}

    def __call__(self, kind, value):
        if value is None:
            return None
        found = self.seen[kind]
        if value not in found:
            found[value] = ID_BASES[kind] + len(found)
        return found[value]

    def walk(self, value):
        if isinstance(value, dict):
            return {
                key: self(ID_KEYS[key], item)
                if key in ID_KEYS and not isinstance(item, (dict, list))
                else self.walk(item)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [self.walk(item) for item in value]
        return value


class OrderStatesMixin:
    """Builds one Order per state the portals draw, through the real flows.
    Mixed into a MoneyTestBase; the Orders lists' answer tests
    (``businesses.test_order_list_answers``) build on it too."""

    def setUp(self):
        super().setUp()
        self.cases = {}
        self.delivered_listing = MarketplaceListing.objects.create(
            crop=self.crop,
            calendar=self.calendar,
            listing_title="Tomatoes, delivered",
            listing_price_per_kg=Decimal("40.00"),
            is_active=1,
            farmer_delivers=True,
        )

    # ---- Building the states through the real flows ----

    def proposed(self, **extra):
        response = self.propose(quantity="5.00", **extra)
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["order_id"]

    def accepted(self, **extra):
        order_id = self.proposed(**extra)
        self.assertEqual(self.accept(order_id).status_code, 200)
        return order_id

    def chosen(self):
        order_id = self.accepted()
        response = self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(response.status_code, 201, response.data)
        return order_id

    def on_trip(self):
        """Chosen and on a Trip of its own, with a Carrier of its own."""
        order_id = self.chosen()
        number = Driver.objects.filter(mover=self.haul).count()
        driver = Driver.objects.create(
            mover=self.haul,
            full_name=f"Driver {number}",
            phone_number=f"1{number}",
            licence_number=f"L{number}",
        )
        vehicle = Vehicle.objects.create(
            user=self.haul.user,
            mover=self.haul,
            plate_number=f"TRK {number}",
            max_weight_capacity_kg=Decimal("25"),
            max_volume_capacity_m3=Decimal("10"),
            body_type=1,
        )
        response = self.haul_api.post(
            "/api/movers/v3/trips/",
            {"driver_id": driver.pk, "vehicle_id": vehicle.pk, "order_ids": [order_id]},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return order_id

    def picked_up(self):
        order_id = self.on_trip()
        self.assertEqual(self.mover_step(order_id, "picked-up").status_code, 200)
        return order_id

    def arrived(self):
        order_id = self.picked_up()
        self.assertEqual(self.arrive(order_id).status_code, 200)
        return order_id

    def paying(self, order_id):
        response = self.buyer_api.post(f"/api/businesses/v3/orders/{order_id}/pay/")
        self.assertEqual(response.status_code, 201, response.data)
        return Payment.objects.get(order_id=order_id)

    def reported(self, order_id):
        response = self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/report-problem/",
            {"kind": "damaged", "note": "Crushed"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        return order_id

    def farmer_step(self, order_id, step):
        response = self.farmer_api.post(f"/api/farmers/v3/orders/{order_id}/{step}/")
        self.assertEqual(response.status_code, 200, response.data)

    def offered(self, order_id):
        """No Mover chose it by its Pickup Date: the Buyer is offered the
        choice (what ``offer_unchosen_choice`` stamps)."""
        OrderTerms.objects.filter(order_id=order_id).update(unchosen_offered_at=at(-6))
        return order_id

    def build(self):
        """{case: (order_id, pickup_date, times)}: every state, in order."""
        cases = {}

        def case(name, order_id, pickup=TOMORROW, **times):
            cases[name] = (order_id, pickup, times)

        case("proposed", self.proposed())
        case("accepted", self.accepted())
        case("unchosen", self.offered(self.accepted()), pickup=date(2026, 12, 16))
        case("chosen", self.chosen())
        case("on_trip", self.on_trip())
        case("picked_up", self.picked_up(), pickup=date(2026, 12, 16))
        case("arrived", self.arrived(), pickup=date(2026, 12, 16))
        paying = self.arrived()
        self.paying(paying)
        case("paying", paying, pickup=date(2026, 12, 16))
        overdue = self.arrived()
        case(
            "overdue",
            overdue,
            pickup=date(2026, 12, 15),
            picked_up_at=-28,
            arrived_at=-27,
            payment_requested_at=-27,
            payment_overdue_at=-3,
        )
        case("problem", self.reported(self.arrived()), pickup=date(2026, 12, 16))
        settled = self.reported(self.arrived())
        settle_problem(settled, Decimal("150.00"), Decimal("50.00"), self.staff)
        case(
            "settled",
            settled,
            pickup=date(2026, 12, 16),
            problem_reported_at=-1.5,
            payment_requested_at=-0.5,
        )
        completed = self.arrived()
        self.clear(self.paying(completed))
        case("completed", completed, pickup=date(2026, 12, 16))
        withdrawn = self.proposed()
        self.buyer_api.post(f"/api/businesses/v3/orders/{withdrawn}/withdraw/")
        case("withdrawn", withdrawn, pickup=None)
        case("pickup", self.accepted(delivery_choice="buyer_pickup"))
        switched = self.offered(self.accepted())
        response = self.buyer_api.post(
            f"/api/businesses/v3/orders/{switched}/unchosen-choice/",
            {"choice": "buyer_pickup"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        # Offered on its Pickup Date, Dec 14; switched on Dec 16.
        case(
            "pickup_switched",
            switched,
            pickup=date(2026, 12, 14),
            unchosen_offered_at=-56,
            switched_to_pickup_at=-10,
        )
        collected = self.accepted(delivery_choice="buyer_pickup")
        self.farmer_step(collected, "picked-up")
        case("pickup_collected", collected, pickup=date(2026, 12, 16))
        listing = {"listing_id": self.delivered_listing.pk}
        case("farmer_delivers", self.accepted(**listing))
        on_road = self.accepted(**listing)
        self.farmer_step(on_road, "picked-up")
        case("farmer_delivers_picked_up", on_road, pickup=date(2026, 12, 16))
        # Last: an Order closed as Unpaid keeps its Buyer from proposing.
        unpaid = self.arrived()
        OrderTerms.objects.filter(order_id=unpaid).update(payment_overdue_at=at(-3))
        close_unpaid(unpaid, self.staff, "Never paid")
        case(
            "unpaid",
            unpaid,
            pickup=date(2026, 12, 14),
            picked_up_at=-52,
            arrived_at=-51,
            payment_requested_at=-51,
            payment_overdue_at=-27,
        )
        return cases


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class OrderFixturesTests(OrderStatesMixin, MoneyTestBase):
    """One Order per state the portals draw."""

    def fix_times(self, order_id, pickup, overrides):
        """Give the Order, its history, Payments and Delivery fixed times."""
        terms = OrderTerms.objects.get(order_id=order_id)
        hours = TIMES | overrides
        values = {"pickup_date": pickup}
        for field, offset in hours.items():
            if getattr(terms, field) is not None or field in overrides:
                values[field] = at(offset) if offset is not None else None
        OrderTerms.objects.filter(order_id=order_id).update(**values)
        for change in OrderStatusChange.objects.filter(order_id=order_id):
            field = STEP_TIME.get(change.status)
            if change.kind == OrderStatusChange.Kind.SWITCHED_TO_BUYER_PICKUP:
                field = "switched_to_pickup_at"
            change.changed_at = values.get(field) or at(-1)
            if change.note and change.note.startswith("Paid: Payment "):
                # The gateway reference is random: give it a fixed one.
                change.note = "Paid: Payment fth-order-reference"
            change.save(update_fields=["changed_at", "note"])
        Payment.objects.filter(order_id=order_id).update(
            created_at=at(-0.5), updated_at=at(-0.5)
        )
        Payment.objects.filter(order_id=order_id, paid_at__isnull=False).update(
            paid_at=at(-0.25)
        )
        Delivery.objects.filter(order_id=order_id).update(chosen_at=at(-40))

    # ---- The projections, as the APIs render them ----

    def projections(self, order_id):
        found = {
            "buyer": buyer_order_data(
                buyer_terms(self.buyer).get(order_id=order_id), now=NOW
            ),
            "farmer": farmer_order_data(
                farmer_terms(self.farmer).get(order_id=order_id), now=NOW
            ),
        }
        viewer = mover_viewer(self.haul, now=NOW)
        delivery = deliveries_of(self.haul).filter(order_id=order_id).first()
        if delivery is not None:
            found["mover"] = chosen_delivery_data(delivery, viewer, NOW)
        open_terms = with_buyer_record(open_deliveries()).filter(order_id=order_id)
        if open_terms:
            vehicles = list(mover_vehicles(self.haul))
            found["mover"] = open_deliveries_data(open_terms, vehicles, viewer, NOW)[0]
            # The same Open Delivery while the Mover has Ratings Due.
            due = Viewer(
                MOVER,
                mover_id=self.haul.pk,
                waits=Reason(RATINGS_DUE, RATINGS_DUE_TEXT),
            )
            found["mover_ratings_due"] = open_deliveries_data(
                open_terms, vehicles, due, NOW
            )[0]
        return found

    def generated(self):
        cases = self.build()
        for order_id, pickup, times in cases.values():
            self.fix_times(order_id, pickup, times)
        ids = Ids()
        for user in (self.buyer, self.farmer, self.haul.user):
            ids("user", user.pk)
        for order_id, _pickup, _times in cases.values():
            ids("order", order_id)
        orders = {
            name: json.loads(JSONRenderer().render(self.projections(order_id)))
            for name, (order_id, _pickup, _times) in cases.items()
        }
        return {
            "now": "2026-12-16T10:00:00Z",
            "about": "Written by businesses/test_order_fixtures.py; do not edit.",
            "orders": ids.walk(orders),
        }

    def test_the_fixtures_are_what_the_server_sends(self):
        text = json.dumps(
            self.generated(), indent=1, sort_keys=True, ensure_ascii=False
        )
        text += "\n"
        if os.environ.get("FTH_WRITE_ORDER_FIXTURES") == "1":
            FIXTURES.parent.mkdir(exist_ok=True)
            FIXTURES.write_text(text, encoding="utf-8")
        self.assertTrue(FIXTURES.exists(), f"Write {FIXTURES} first (see above).")
        self.assertEqual(
            FIXTURES.read_text(encoding="utf-8"),
            text,
            "The server's Orders changed: write the fixtures again with "
            "FTH_WRITE_ORDER_FIXTURES=1 and check the JavaScript tests.",
        )
