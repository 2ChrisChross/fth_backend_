"""Architecture ticket 03: one Order lifecycle (``businesses/order_flow.py``).

Every Order Status change, and the switch to Buyer Pickup, is made by the
lifecycle. Each test drives it through its interface with an explicit
``now``: nothing here fakes the clock or forges an Order's row, so the times
the tests state are the times the Order records.

- Each ending (withdraw, cancel, lapse, close as Unpaid, unanswered,
  unchosen) runs one checklist, in order: give back stock, free the
  Delivery, record the status and its cause, Strike if due, audit, notices.
  The order is read from the writes each ending makes.
- The switch to Buyer Pickup is an entry in the Order's history.
- Marking a Delivery on a Trip picked up or arrived advances the Trip in the
  same step, wherever it is marked from.
"""

import json
import os
import re
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import skipUnless
from zoneinfo import ZoneInfo

from django.db import connection
from django.test import SimpleTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from businesses import order_core, order_flow
from businesses.cancellation import Requester
from businesses.lapses import lapse_uncollected_pickups
from businesses.models import BuyerStrike, OrderStatusChange, OrderTerms
from businesses.order_flow import (
    NOT_COLLECTED,
    UNANSWERED,
    cancel,
    close_unpaid,
)
from businesses.order_policy import MOVER, Viewer
from businesses.payment_window import flag_overdue_payments
from movers.models import (
    TRIP_COMPLETED,
    TRIP_IN_TRANSIT,
    TRIP_PLANNED,
    Delivery,
    DeliveryTrip,
)
from movers.open_deliveries import choose
from movers.releases import cancel_unanswered, offer_unchosen_choice
from shared.models import AuditLog, Notification, Order

from .test_cancellation import MoneyTestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
MANILA = ZoneInfo("Asia/Manila")
# A Monday morning in Manila, well after any real clock the tests run on, so
# nothing passes by reading the clock instead of the time given.
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=MANILA)
ROOT = Path(__file__).resolve().parent.parent
Kind = OrderStatusChange.Kind
Role = OrderStatusChange.Role

# The writes that show each checklist step, by the table written.
STEPS = {
    "CROPS": "stock",
    "DELIVERIES": "delivery",
    "ORDER_STATUS_CHANGES": "status",
    "BUYER_STRIKES": "strike",
    "AUDIT_LOGS": "audit",
    "NOTIFICATIONS": "notices",
}


def steps_taken(queries):
    """The checklist steps the queries show, in the order first written."""
    taken = []
    for query in queries:
        match = re.match(r'(?:UPDATE|INSERT INTO) "(\w+)"', query["sql"])
        step = STEPS.get(match.group(1)) if match else None
        if step and step not in taken:
            taken.append(step)
    return taken


def day_start(day):
    return datetime.combine(day, time.min, tzinfo=MANILA)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class LifecycleTestBase(MoneyTestBase):
    """Orders built through the lifecycle at stated times."""

    def proposed(self, now=NOW, delivery_choice=order_flow.DELIVERY, quantity="10"):
        terms, created = order_flow.propose(
            self.buyer,
            self.listing.pk,
            Decimal(quantity),
            Decimal("35.00"),
            str(uuid.uuid4()),
            delivery_choice,
            now=now,
        )
        self.assertTrue(created)
        return terms.order_id

    def accepted(self, pickup_in=3, now=NOW, **propose):
        order_id = self.proposed(now=now, **propose)
        order_flow.accept(self.farmer, order_id, self.pickup(pickup_in, now), now=now)
        return order_id

    def pickup(self, days, now=NOW):
        return timezone.localdate(now) + timedelta(days=days)

    def chosen(self, now=NOW, **accept):
        order_id = self.accepted(now=now, **accept)
        choose(self.haul, self.haul.user, order_id, now=now)
        return order_id

    def on_trip(self, now=NOW, **accept):
        order_id = self.chosen(now=now, **accept)
        self.assertEqual(self.plan([order_id]).status_code, 201)
        return order_id

    def mover(self):
        return Viewer(MOVER, mover_id=self.haul.pk)

    def picked_up(self, order_id, now):
        return order_flow.mark_picked_up(
            order_id, self.haul.user, Role.MOVER, viewer=self.mover(), now=now
        )

    def arrived(self, order_id, now):
        return order_flow.mark_arrived(
            order_id,
            self.haul.user,
            Role.MOVER,
            f"deliveries/{order_id}.jpg",
            viewer=self.mover(),
            now=now,
        )

    def history(self, order_id):
        return list(
            OrderStatusChange.objects.filter(order_id=order_id).values_list(
                "kind", "status", "changed_by_role", "changed_at", "note"
            )
        )

    def last_change(self, order_id):
        return self.history(order_id)[-1]

    def trip(self, order_id):
        return DeliveryTrip.objects.get(deliveries__order_id=order_id)

    def delivery(self, order_id):
        return Delivery.objects.get(order_id=order_id)

    def told(self, order_id, kind):
        """Whom ``kind`` was sent to about the Order."""
        return {
            n.user_id
            for n in Notification.objects.filter(kind=kind)
            if n.data.get("order_id") == order_id
        }

    def audit(self, order_id):
        entry = AuditLog.objects.get(target_table="ORDER_TERMS", target_id=order_id)
        return entry, json.loads(entry.new_values)

    def ending(self, call):
        """Run an ending, returning what it returned and the steps it took."""
        with CaptureQueriesContext(connection) as queries:
            with self.captureOnCommitCallbacks(execute=True):
                result = call()
        return result, steps_taken(queries)


class OneLifecycleTests(SimpleTestCase):
    def test_only_the_lifecycle_writes_an_order_history(self):
        self.assertFalse(hasattr(order_core, "record"))
        writers = []
        for path in ROOT.rglob("*.py"):
            relative = path.relative_to(ROOT).as_posix()
            if relative.startswith((".venv/", "tools/")) or "/test" in relative:
                continue
            if "/migrations/" in relative:
                continue
            text = path.read_text(encoding="utf-8")
            if "OrderStatusChange.objects.create" in text or (
                "status_changes.create" in text
            ):
                writers.append(relative)
        self.assertEqual(writers, ["businesses/order_flow.py"])


class StatusChangeTests(LifecycleTestBase):
    def test_each_step_is_recorded_at_the_time_its_action_was_given(self):
        t0 = NOW
        t1, t2, t3, t4 = (NOW + timedelta(hours=h) for h in (2, 50, 53, 54))
        order_id = self.proposed(now=t0)
        order_flow.accept(self.farmer, order_id, self.pickup(2), now=t1)
        choose(self.haul, self.haul.user, order_id, now=t1)
        self.assertEqual(self.plan([order_id]).status_code, 201)
        self.picked_up(order_id, t2)
        self.arrived(order_id, t3)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertTrue(order_flow.mark_paid(order_id, "pay-1", now=t4))

        self.assertEqual(
            self.history(order_id),
            [
                (Kind.STATUS, "proposed", "buyer", t0, ""),
                (Kind.STATUS, "accepted", "farmer", t1, ""),
                (Kind.STATUS, "picked_up", "mover", t2, ""),
                (Kind.STATUS, "arrived", "mover", t3, ""),
                (Kind.STATUS, "completed", "system", t4, "Paid: Payment pay-1"),
            ],
        )
        terms = self.terms(order_id)
        self.assertEqual(terms.proposed_at, t0)
        self.assertEqual(terms.accepted_at, t1)
        self.assertEqual(terms.picked_up_at, t2)
        self.assertEqual((terms.arrived_at, terms.payment_requested_at), (t3, t3))
        self.assertEqual(terms.completed_at, t4)
        order = Order.objects.get(pk=order_id)
        self.assertEqual((order.created_at, order.updated_at), (t0, t4))

    def test_a_buyer_pickup_collected_is_recorded_at_the_time_given(self):
        order_id = self.accepted(delivery_choice=order_flow.BUYER_PICKUP)
        collected = NOW + timedelta(days=3, hours=2)
        order_flow.collect_buyer_pickup(self.farmer, order_id, now=collected)

        self.assertEqual(
            self.last_change(order_id),
            (Kind.STATUS, "picked_up", "farmer", collected, "Collected by the Buyer"),
        )
        terms = self.terms(order_id)
        self.assertEqual(
            (terms.picked_up_at, terms.payment_requested_at), (collected,) * 2
        )

    def test_the_pickup_date_is_checked_against_the_day_given(self):
        order_id = self.proposed()
        with self.assertRaisesMessage(
            order_core.OrderFlowError, "Pickup date cannot be in the past."
        ):
            order_flow.accept(
                self.farmer, order_id, self.pickup(1), now=NOW + timedelta(days=2)
            )
        order_flow.accept(self.farmer, order_id, self.pickup(1), now=NOW)
        self.assertEqual(self.terms(order_id).status, "accepted")

    def test_withdrawing_is_free_or_late_by_the_time_given(self):
        free, late = self.accepted(pickup_in=2), self.accepted(pickup_in=2)
        self.assertIsNone(order_flow.withdraw(self.buyer, free, now=NOW))
        a_day_before = day_start(self.pickup(2)) - timedelta(hours=23)
        strike = order_flow.withdraw(self.buyer, late, now=a_day_before)
        self.assertEqual(strike.reason, BuyerStrike.Reason.LATE_WITHDRAWAL)
        self.assertEqual(strike.created_at, a_day_before)


class EndingChecklistTests(LifecycleTestBase):
    """Each ending takes every step of the checklist that applies, in order."""

    def test_withdrawing_late_takes_every_step(self):
        order_id = self.on_trip(pickup_in=1)
        trip = self.trip(order_id)
        self.assertEqual(self.stock(), Decimal("90"))

        strike, steps = self.ending(
            lambda: order_flow.withdraw(self.buyer, order_id, now=NOW)
        )

        self.assertEqual(
            steps, ["stock", "delivery", "status", "strike", "audit", "notices"]
        )
        self.assertEqual(self.stock(), Decimal("100"))
        self.assertEqual(self.delivery(order_id).released_at, NOW)
        trip.refresh_from_db()
        self.assertEqual(trip.deleted_at, NOW)  # Planned and left empty
        self.assertEqual(
            self.last_change(order_id), (Kind.STATUS, "withdrawn", "buyer", NOW, "")
        )
        self.assertEqual(
            (strike.reason, strike.created_at),
            (BuyerStrike.Reason.LATE_WITHDRAWAL, NOW),
        )
        entry, after = self.audit(order_id)
        self.assertEqual(entry.action_type, "ORDER_WITHDRAWN_BY_BUYER")
        self.assertEqual(entry.created_at, NOW)
        self.assertEqual(
            after, {"status": "withdrawn", "caused_by": "buyer", "strike": True}
        )
        self.assertEqual(
            self.told(order_id, "order.withdrawn"),
            {self.farmer.pk, self.haul.user_id},
        )

    def test_staff_cancelling_takes_every_step(self):
        order_id = self.chosen()
        at = NOW + timedelta(hours=1)

        (terms, strike), steps = self.ending(
            lambda: cancel(
                order_id,
                Requester.FARMER,
                "Hail",
                staff_user=self.staff,
                strike=True,
                now=at,
            )
        )

        self.assertEqual(
            steps, ["stock", "delivery", "status", "strike", "audit", "notices"]
        )
        self.assertEqual(self.stock(), Decimal("100"))
        self.assertEqual(self.delivery(order_id).released_at, at)
        self.assertEqual(
            self.last_change(order_id), (Kind.STATUS, "cancelled", "staff", at, "Hail")
        )
        self.assertEqual(
            (strike.reason, strike.recorded_by, strike.note, strike.created_at),
            (BuyerStrike.Reason.STAFF_CANCELLATION, self.staff, "Hail", at),
        )
        entry, after = self.audit(order_id)
        self.assertEqual(
            (entry.action_type, entry.staff_user, entry.created_at),
            ("ORDER_CANCELLED_BY_STAFF", self.staff, at),
        )
        self.assertEqual(
            after,
            {
                "status": "cancelled",
                "caused_by": "staff",
                "requested_by": "farmer",
                "strike": True,
                "note": "Hail",
            },
        )
        self.assertEqual(
            self.told(order_id, "order.cancelled"),
            {self.buyer.pk, self.farmer.pk, self.haul.user_id},
        )

    def test_an_uncollected_buyer_pickup_lapsing_takes_every_step(self):
        order_id = self.accepted(pickup_in=1, delivery_choice=order_flow.BUYER_PICKUP)
        lapses_at = day_start(self.pickup(1) + timedelta(days=4))
        self.assertEqual(
            lapse_uncollected_pickups(now=lapses_at - timedelta(minutes=1)), 0
        )

        lapsed, steps = self.ending(lambda: lapse_uncollected_pickups(now=lapses_at))

        self.assertEqual(lapsed, 1)
        self.assertEqual(steps, ["stock", "status", "strike", "audit", "notices"])
        self.assertEqual(self.stock(), Decimal("100"))
        self.assertEqual(
            self.last_change(order_id),
            (Kind.STATUS, "lapsed", "system", lapses_at, NOT_COLLECTED),
        )
        strike = BuyerStrike.objects.get(order_id=order_id)
        self.assertEqual(
            (strike.reason, strike.created_at),
            (BuyerStrike.Reason.UNCOLLECTED_PICKUP, lapses_at),
        )
        entry, after = self.audit(order_id)
        self.assertEqual(
            (entry.action_type, entry.created_at), ("ORDER_LAPSED", lapses_at)
        )
        self.assertTrue(after["strike"])
        self.assertEqual(
            self.told(order_id, "order.lapsed"), {self.buyer.pk, self.farmer.pk}
        )

    def test_closing_as_unpaid_takes_every_step_that_applies(self):
        order_id = self.on_trip(pickup_in=1)
        arrived = day_start(self.pickup(1)) + timedelta(hours=11)
        self.picked_up(order_id, arrived - timedelta(hours=2))
        self.arrived(order_id, arrived)
        overdue = arrived + timedelta(hours=24)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(flag_overdue_payments(now=overdue), 1)
        late_payment = BuyerStrike.objects.get(order_id=order_id)
        self.assertEqual(late_payment.created_at, overdue)
        closed = overdue + timedelta(hours=1)

        _, steps = self.ending(
            lambda: close_unpaid(order_id, self.staff, "Never paid", now=closed)
        )

        # Delivered: the stock stays with the Buyer, the Mover who carried it
        # stays on record, and the Buyer already has their Strike.
        self.assertEqual(steps, ["status", "audit", "notices"])
        self.assertEqual(self.stock(), Decimal("90"))
        self.assertIsNone(self.delivery(order_id).released_at)
        self.assertEqual(
            self.last_change(order_id),
            (Kind.STATUS, "unpaid", "staff", closed, "Never paid"),
        )
        self.assertEqual(
            list(BuyerStrike.objects.filter(order_id=order_id)), [late_payment]
        )
        entry, after = self.audit(order_id)
        self.assertEqual(
            (entry.action_type, entry.staff_user, entry.created_at),
            ("ORDER_CLOSED_UNPAID_BY_STAFF", self.staff, closed),
        )
        self.assertEqual(
            after, {"status": "unpaid", "caused_by": "staff", "note": "Never paid"}
        )
        self.assertEqual(
            self.told(order_id, "order.unpaid"),
            {self.buyer.pk, self.farmer.pk, self.haul.user_id},
        )

    def offered(self, pickup_in=1):
        """An Open Delivery no Mover chose, offered to its Buyer on its
        Pickup Date at 08:00. Returns the Order and when it was offered."""
        order_id = self.accepted(pickup_in=pickup_in)
        offered_at = day_start(self.pickup(pickup_in)) + timedelta(hours=8)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(offer_unchosen_choice(now=offered_at), 1)
        return order_id, offered_at

    def test_cancelling_an_unanswered_offer_takes_every_step_that_applies(self):
        order_id, offered_at = self.offered()
        at = offered_at + timedelta(days=2)
        self.assertEqual(cancel_unanswered(now=at - timedelta(minutes=1)), 0)

        cancelled, steps = self.ending(lambda: cancel_unanswered(now=at))

        self.assertEqual(cancelled, 1)
        self.assertEqual(steps, ["stock", "status", "audit", "notices"])
        self.assertEqual(self.stock(), Decimal("100"))
        self.assertEqual(
            self.last_change(order_id),
            (Kind.STATUS, "cancelled", "system", at, UNANSWERED),
        )
        self.assertFalse(BuyerStrike.objects.filter(order_id=order_id).exists())
        entry, after = self.audit(order_id)
        self.assertEqual(
            (entry.action_type, entry.created_at), ("ORDER_CANCELLED_UNANSWERED", at)
        )
        self.assertEqual(after["strike"], False)
        self.assertEqual(
            self.told(order_id, "order.cancelled"), {self.buyer.pk, self.farmer.pk}
        )

    def test_the_buyer_cancelling_an_unchosen_delivery_takes_every_step(self):
        order_id, offered_at = self.offered()
        at = offered_at + timedelta(hours=3)

        _, steps = self.ending(
            lambda: order_flow.choose_after_unchosen(
                self.buyer, order_id, order_flow.CANCEL, now=at
            )
        )

        self.assertEqual(steps, ["stock", "status", "audit", "notices"])
        self.assertEqual(self.stock(), Decimal("100"))
        self.assertEqual(
            self.last_change(order_id),
            (
                Kind.STATUS,
                "cancelled",
                "buyer",
                at,
                "No Mover chose the Delivery; the Buyer cancelled it",
            ),
        )
        self.assertFalse(BuyerStrike.objects.filter(order_id=order_id).exists())
        entry, after = self.audit(order_id)
        self.assertEqual(
            (entry.action_type, entry.created_at), ("ORDER_CANCELLED_BY_BUYER", at)
        )
        self.assertNotIn("strike", after)
        self.assertEqual(
            self.told(order_id, "order.cancelled"), {self.buyer.pk, self.farmer.pk}
        )


class SwitchToBuyerPickupTests(LifecycleTestBase):
    def switched(self):
        order_id = self.accepted(pickup_in=1)
        offered_at = day_start(self.pickup(1)) + timedelta(hours=8)
        offer_unchosen_choice(now=offered_at)
        at = offered_at + timedelta(hours=5)
        order_flow.choose_after_unchosen(
            self.buyer, order_id, order_flow.BUYER_PICKUP, now=at
        )
        return order_id, at

    def test_the_switch_is_an_entry_in_the_orders_history(self):
        order_id, at = self.switched()

        self.assertEqual(
            self.last_change(order_id),
            (
                Kind.SWITCHED_TO_BUYER_PICKUP,
                "accepted",
                "buyer",
                at,
                "No Mover chose the Delivery",
            ),
        )
        terms = self.terms(order_id)
        self.assertEqual(terms.status, "accepted")
        self.assertEqual(terms.fulfilment, OrderTerms.Fulfilment.BUYER_PICKUP)
        self.assertEqual(terms.switched_to_pickup_at, at)
        self.assertEqual(Order.objects.get(pk=order_id).updated_at, at)

    def test_the_parties_see_the_entry_with_its_type(self):
        order_id, at = self.switched()
        for api, url in (
            (self.buyer_api, f"/api/businesses/v3/orders/{order_id}/"),
            (self.farmer_api, f"/api/farmers/v3/orders/{order_id}/"),
        ):
            with self.subTest(url=url):
                history = api.get(url).data["history"]
                self.assertEqual(
                    [(item["type"], item["status"]) for item in history],
                    [
                        ("status", "proposed"),
                        ("status", "accepted"),
                        ("switched_to_buyer_pickup", "accepted"),
                    ],
                )
                self.assertEqual(history[-1]["by"], "buyer")
                self.assertEqual(history[-1]["note"], "No Mover chose the Delivery")

    def test_staff_see_the_entry_on_the_orders_page(self):
        order_id, _ = self.switched()
        page = self.page.get(f"/dashboard/marketplace-orders/{order_id}/")
        self.assertContains(page, "Switched to Buyer Pickup")

    def test_the_three_days_to_collect_count_from_the_switch(self):
        order_id, at = self.switched()
        lapses_at = day_start(timezone.localdate(at) + timedelta(days=4))
        self.assertEqual(
            lapse_uncollected_pickups(now=lapses_at - timedelta(minutes=1)), 0
        )
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(lapse_uncollected_pickups(now=lapses_at), 1)
        self.assertEqual(self.terms(order_id).status, "lapsed")


class TripProgressTests(LifecycleTestBase):
    """Marking a Delivery advances its Trip in the same step."""

    def test_marking_through_the_lifecycle_advances_the_trip(self):
        order_id = self.on_trip()
        trip = self.trip(order_id)
        self.assertEqual(trip.trip_status, TRIP_PLANNED)

        self.picked_up(order_id, NOW + timedelta(days=3))
        trip.refresh_from_db()
        self.assertEqual(trip.trip_status, TRIP_IN_TRANSIT)
        self.arrived(order_id, NOW + timedelta(days=3, hours=2))
        trip.refresh_from_db()
        self.assertEqual(trip.trip_status, TRIP_COMPLETED)

    def test_a_trip_completes_once_every_delivery_on_it_arrived(self):
        first, second = self.chosen(), self.chosen()
        self.assertEqual(self.plan([first, second]).status_code, 201)
        trip = self.trip(first)
        at = NOW + timedelta(days=3)

        self.picked_up(first, at)
        self.picked_up(second, at)
        self.arrived(first, at + timedelta(hours=1))
        trip.refresh_from_db()
        self.assertEqual(trip.trip_status, TRIP_IN_TRANSIT)
        self.arrived(second, at + timedelta(hours=2))
        trip.refresh_from_db()
        self.assertEqual(trip.trip_status, TRIP_COMPLETED)

    def test_marking_from_the_movers_app_advances_the_trip(self):
        order_id = self.on_trip()
        trip = self.trip(order_id)

        self.assertEqual(self.mover_step(order_id, "picked-up").status_code, 200)
        trip.refresh_from_db()
        self.assertEqual(trip.trip_status, TRIP_IN_TRANSIT)
        self.assertEqual(self.arrive(order_id).status_code, 200)
        trip.refresh_from_db()
        self.assertEqual(trip.trip_status, TRIP_COMPLETED)

    def test_the_trip_views_leave_the_trip_to_the_lifecycle(self):
        source = (ROOT / "movers" / "trips_v3.py").read_text(encoding="utf-8")
        self.assertNotIn("advance_trip", source)
