"""Ticket 37: every way an Order ends early leaves an audit entry naming who
or what caused it, and cancelling takes its locks in the documented order.

v3 has no refunds (ticket 47, ADR 0005), so there is no refund to audit.
Each entry is on the Order (`ORDER_TERMS`, the Order's id), names the Buyer's
Account, says what caused it (`caused_by`: `staff`, `buyer` or `system`) and,
for Staff, which Staff member."""

import json
import os
import re
from datetime import datetime, time, timedelta
from types import SimpleNamespace
from unittest import skipUnless
from zoneinfo import ZoneInfo

from django.db import connection
from django.test import SimpleTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from businesses.lapses import lapse_uncollected_pickups
from businesses.order_audit import CausedBy, audit_order_ended
from businesses.payment_window import flag_overdue_payments
from movers.releases import offer_unchosen_choice
from payments.models import Payment
from shared.models import AuditLog

from .test_cancellation import MoneyTestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
MANILA = ZoneInfo("Asia/Manila")
# docs/ARCHITECTURE.md "Lock order": the Order's terms, then its Payments,
# then its Delivery, then the Delivery's Trip.
LOCK_ORDER = ["ORDER_TERMS", "PAYMENTS", "DELIVERIES", "DELIVERY_TRIPS"]


def tables_locked(queries):
    """The tables whose rows the queries lock, in the order first locked:
    SELECT ... FOR UPDATE takes the table it selects from, UPDATE its own."""
    locked = []
    for query in queries:
        sql = query["sql"]
        if " FOR UPDATE" in sql:
            match = re.search(r'FROM "(\w+)"', sql)
        else:
            match = re.match(r'UPDATE "(\w+)"', sql)
        if match and match.group(1) not in locked:
            locked.append(match.group(1))
    return locked


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class OrderEndingsAuditedTests(MoneyTestBase):
    def ending(self, order_id):
        """The one audit entry for how the Order ended."""
        entry = AuditLog.objects.get(target_table="ORDER_TERMS", target_id=order_id)
        return entry, json.loads(entry.old_values), json.loads(entry.new_values)

    def test_the_buyer_withdrawing_is_audited_as_the_buyer(self):
        order_id = self.accepted_order(days=1)  # late: gives a Strike
        response = self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/withdraw/"
        )
        self.assertEqual(response.status_code, 200, response.data)

        entry, before, after = self.ending(order_id)
        self.assertEqual(entry.action_type, "ORDER_WITHDRAWN_BY_BUYER")
        self.assertEqual(entry.user, self.buyer)
        self.assertIsNone(entry.staff_user)
        self.assertEqual(before, {"status": "accepted"})
        self.assertEqual(
            after, {"status": "withdrawn", "caused_by": "buyer", "strike": True}
        )

    def test_the_buyer_cancelling_an_unchosen_delivery_is_audited_as_the_buyer(self):
        order_id = self.accepted_order(days=1)
        offer_unchosen_choice(now=timezone.now() + timedelta(days=1))
        response = self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/unchosen-choice/",
            {"choice": "cancel"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)

        entry, before, after = self.ending(order_id)
        self.assertEqual(entry.action_type, "ORDER_CANCELLED_BY_BUYER")
        self.assertEqual(entry.user, self.buyer)
        self.assertIsNone(entry.staff_user)
        self.assertEqual(before, {"status": "accepted"})
        self.assertEqual(
            after,
            {
                "status": "cancelled",
                "caused_by": "buyer",
                "reason": "No Mover chose the Delivery",
            },
        )

    def test_the_buyer_switching_an_unchosen_delivery_to_pickup_is_audited(self):
        # Not an ending, but the ticket names it: the Order's terms change.
        order_id = self.accepted_order(days=1)
        fee = str(self.terms(order_id).delivery_fee)
        offer_unchosen_choice(now=timezone.now() + timedelta(days=1))
        response = self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/unchosen-choice/",
            {"choice": "buyer_pickup"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)

        entry, before, after = self.ending(order_id)
        self.assertEqual(entry.action_type, "ORDER_SWITCHED_TO_BUYER_PICKUP")
        self.assertEqual(entry.user, self.buyer)
        self.assertIsNone(entry.staff_user)
        self.assertEqual(before, {"fulfilment": "mover", "delivery_fee": fee})
        self.assertEqual(
            after,
            {
                "fulfilment": "buyer_pickup",
                "delivery_fee": "0.00",
                "caused_by": "buyer",
                "reason": "No Mover chose the Delivery",
            },
        )

    def test_a_buyer_pickup_lapsing_is_audited_as_the_system(self):
        order_id = self.accepted_order(delivery_choice="buyer_pickup")
        # The sweep runs on the 4th day after the Pickup Date (the lifecycle
        # takes the time, so nothing is moved back; architecture ticket 03).
        pickup_date = self.terms(order_id).pickup_date
        later = datetime.combine(pickup_date + timedelta(days=4), time(9), MANILA)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(lapse_uncollected_pickups(now=later), 1)
        self.assertEqual(self.terms(order_id).status, "lapsed")

        entry, before, after = self.ending(order_id)
        self.assertEqual(entry.action_type, "ORDER_LAPSED")
        self.assertEqual(entry.user, self.buyer)
        self.assertIsNone(entry.staff_user)
        self.assertEqual(before, {"status": "accepted"})
        self.assertEqual(
            after,
            {
                "status": "lapsed",
                "caused_by": "system",
                "reason": "Not collected within 3 days after the Pickup Date",
                "strike": True,
            },
        )

    def test_staff_cancelling_is_audited_with_the_staff_member(self):
        order_id = self.accepted_order()
        self.cancel(order_id, "farmer", "Hail destroyed the crop", strike=True)
        self.assertEqual(self.terms(order_id).status, "cancelled")

        entry, before, after = self.ending(order_id)
        self.assertEqual(entry.action_type, "ORDER_CANCELLED_BY_STAFF")
        self.assertEqual(entry.user, self.buyer)
        self.assertEqual(entry.staff_user, self.staff)
        self.assertEqual(before, {"status": "accepted"})
        self.assertEqual(
            after,
            {
                "status": "cancelled",
                "caused_by": "staff",
                "requested_by": "farmer",
                "strike": True,
                "note": "Hail destroyed the crop",
            },
        )

    def test_staff_closing_as_unpaid_is_audited_with_the_staff_member(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.arrive(order_id)
        # The window runs out 25 hours on (the sweep takes the time).
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(
                flag_overdue_payments(now=timezone.now() + timedelta(hours=25)), 1
            )
        self.staff_post(
            action="close_unpaid", order_id=order_id, note="Buyer never answered"
        )
        self.assertEqual(self.terms(order_id).status, "unpaid")

        entry, before, after = self.ending(order_id)
        self.assertEqual(entry.action_type, "ORDER_CLOSED_UNPAID_BY_STAFF")
        self.assertEqual(entry.user, self.buyer)
        self.assertEqual(entry.staff_user, self.staff)
        self.assertEqual(before, {"status": "arrived"})
        self.assertEqual(
            after,
            {"status": "unpaid", "caused_by": "staff", "note": "Buyer never answered"},
        )

    def test_staff_sorting_out_a_payment_is_audited_with_the_staff_member(self):
        # A cleared Payment on a cancelled Order (only one paid before
        # ticket 41's migration can have one) is flagged for Staff.
        order_id = self.accepted_order()
        payment = Payment.objects.create(
            order_id=order_id,
            payer=self.buyer,
            amount="579.00",
            gateway="xendit",
            reference_id=f"fth-order-{order_id}-old",
            status=Payment.Status.SUCCEEDED,
        )
        self.cancel(order_id, "farmer")
        self.staff_post(
            action="payment_sorted",
            payment_id=payment.pk,
            note="Refunded in Xendit by hand",
        )

        entry = AuditLog.objects.get(target_table="PAYMENTS", target_id=payment.pk)
        self.assertEqual(entry.action_type, "PAYMENT_SORTED_BY_STAFF")
        self.assertEqual(entry.user, self.buyer)
        self.assertEqual(entry.staff_user, self.staff)
        self.assertEqual(json.loads(entry.old_values), {"needs_attention": True})
        self.assertEqual(
            json.loads(entry.new_values),
            {
                "needs_attention": False,
                "caused_by": "staff",
                "order_id": order_id,
                "note": "Refunded in Xendit by hand",
            },
        )

    def test_cancelling_locks_the_order_then_payments_deliveries_and_trips(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        # A cleared Payment from paying first, so cancelling locks Payments.
        Payment.objects.create(
            order_id=order_id,
            payer=self.buyer,
            amount="579.00",
            gateway="xendit",
            reference_id=f"fth-order-{order_id}-old",
            status=Payment.Status.SUCCEEDED,
        )

        with CaptureQueriesContext(connection) as queries:
            self.cancel(order_id, "buyer")

        self.assertEqual(self.terms(order_id).status, "cancelled")
        locked = [t for t in tables_locked(queries) if t in LOCK_ORDER]
        self.assertEqual(locked, LOCK_ORDER)


class CausedByTests(SimpleTestCase):
    """Ticket 50: ``caused_by`` is one choice type, stored as it always was."""

    def test_the_causes_store_the_same_values_as_before(self):
        self.assertEqual(
            [(cause.value, cause.label) for cause in CausedBy],
            [("staff", "Staff"), ("buyer", "The Buyer"), ("system", "The system")],
        )
        self.assertEqual(
            json.dumps({"caused_by": CausedBy.SYSTEM}), '{"caused_by": "system"}'
        )

    def test_an_unknown_cause_is_refused_before_anything_is_written(self):
        terms = SimpleNamespace(status="cancelled", order_id=1, order=None)
        with self.assertRaises(ValueError):
            audit_order_ended(terms, "ORDER_CANCELLED_BY_STAFF", "accepted", "admin")
