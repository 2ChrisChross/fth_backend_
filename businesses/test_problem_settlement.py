"""Ticket 44: a problem at arrival is settled by Staff.

Instead of paying, the Buyer reports short, damaged or wrong produce, which
pauses their Payment. Staff settle it on the dashboard: what the Buyer owes
(from the full amount to nothing) and which Payout bears the shortfall, the
Farmer's or the Delivery Fee of whoever carried the Order. The Payment is
then requested for that amount with a fresh 24-hour window. No test calls
the real gateway or photo storage.

The Order in these tests: 10 kg at ₱35/kg (₱350) plus a ₱229 Delivery Fee.
"""

import json
import os
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone

from businesses.models import BuyerStrike, OrderTerms
from movers.test_trips_v3 import TripsV3TestBase
from payments.gateway import Charge, PayoutResult
from payments.models import Payment, Payout
from payments.xendit import XenditGateway
from shared.models import AuditLog, Notification, Order, PayoutAccount

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
SANDBOX = {
    "XENDIT_SECRET_KEY": "xnd_development_test",
    "XENDIT_CALLBACK_TOKEN": "callback-secret",
    "PAYMENTS_LIVE_MODE": False,
    "STAFF_ALERT_EMAILS": ["ops@example.com"],
}
WEBHOOK = "/api/payments/xendit/webhook/"
PAGE = "/dashboard/marketplace-orders/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(**SANDBOX)
class ProblemSettlementTests(TripsV3TestBase):
    def setUp(self):
        super().setUp()
        self.charges = []
        self.sent = []

        def fake_charge(gateway, reference_id, amount, success_url, failure_url):
            self.charges.append((reference_id, amount))
            return Charge(f"ewc_{len(self.charges)}", "https://checkout.example/gcash")

        def fake_payout(gateway, reference_id, amount, number, holder, note):
            self.sent.append((reference_id, amount, number))
            return PayoutResult(f"disb_{reference_id}")

        for name, fake in (
            ("create_gcash_charge", fake_charge),
            ("send_gcash_payout", fake_payout),
        ):
            patcher = patch.object(XenditGateway, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        PayoutAccount.objects.create(user=self.farmer, gcash_number="+639170000002")
        PayoutAccount.objects.create(user=self.haul.user, gcash_number="+639170000003")

    # The Buyer's side.

    def arrived_order(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        response = self.arrive(order_id)
        self.assertEqual(response.status_code, 200, response.data)
        return order_id

    def report(self, order_id, kind="damaged", note="Half the crates crushed"):
        return self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/report-problem/",
            {"kind": kind, "note": note},
            format="json",
        )

    def detail(self, order_id):
        return self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data

    def pay(self, order_id):
        return self.buyer_api.post(f"/api/businesses/v3/orders/{order_id}/pay/")

    def clear(self, payment, webhook_id="wh_1"):
        body = {
            "event": "ewallet.capture",
            "data": {
                "id": payment.gateway_reference,
                "reference_id": payment.reference_id,
                "status": "SUCCEEDED",
                "charge_amount": float(payment.amount),
                "currency": "PHP",
            },
        }
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                WEBHOOK,
                data=json.dumps(body),
                content_type="application/json",
                headers={
                    "x-callback-token": "callback-secret",
                    "webhook-id": webhook_id,
                },
            )

    def requested_hours_ago(self, order_id, hours):
        OrderTerms.objects.filter(order_id=order_id).update(
            payment_requested_at=timezone.now() - timedelta(hours=hours)
        )

    def run_deadlines(self):
        with self.captureOnCommitCallbacks(execute=True):
            call_command("process_order_deadlines", stdout=StringIO())

    def notifications(self, user, kind):
        return Notification.objects.filter(user=user, kind=kind)

    def test_the_buyer_reports_a_problem_while_asked_to_pay_and_the_window_stops(
        self,
    ):
        order_id = self.arrived_order()
        self.requested_hours_ago(order_id, 10)

        response = self.report(order_id, kind="short", note="Only 8 kg came")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "arrived")
        self.assertEqual(response.data["problem_kind"], "short")
        self.assertEqual(response.data["problem_note"], "Only 8 kg came")
        self.assertIsNone(response.data["pay_by"])
        for user in (self.farmer, self.haul.user):
            self.assertEqual(self.notifications(user, "order.problem").count(), 1)
        # The window stops: no reminder, no Strike, no overdue flag.
        self.requested_hours_ago(order_id, 30)
        self.run_deadlines()
        self.assertFalse(self.notifications(self.buyer, "order.payment_reminder"))
        self.assertFalse(BuyerStrike.objects.exists())
        self.assertIsNone(self.detail(order_id)["payment_overdue_at"])
        # The Payment waits for Staff; one report per Order.
        self.assertEqual(self.pay(order_id).status_code, 409)
        self.assertEqual(self.report(order_id).status_code, 409)

    def test_what_a_buyer_can_report_and_when(self):
        order_id = self.chosen_order()
        self.assertEqual(self.report(order_id).status_code, 409)
        order_id = self.arrived_order()
        self.assertEqual(self.report(order_id, kind="late").status_code, 400)
        self.assertEqual(self.report(order_id, note="").status_code, 400)
        other = self.login("businesses", self.other_buyer)
        refused = other.post(
            f"/api/businesses/v3/orders/{order_id}/report-problem/",
            {"kind": "wrong", "note": "x"},
            format="json",
        )
        self.assertEqual(refused.status_code, 404)
        # A collected Buyer Pickup is asked to pay, so it can be reported too.
        pickup_id = self.accepted_order(delivery_choice="buyer_pickup")
        self.farmer_api.post(f"/api/farmers/v3/orders/{pickup_id}/picked-up/")
        response = self.report(pickup_id, kind="wrong", note="Wrong variety")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "picked_up")

    def test_a_problem_can_be_reported_after_the_24_hours_and_the_strike_stays(
        self,
    ):
        # Decision of 2026-12-17: reporting is open while the Payment is
        # requested and unpaid, even once it is overdue.
        order_id = self.arrived_order()
        self.requested_hours_ago(order_id, 25)
        self.run_deadlines()
        self.assertEqual(BuyerStrike.objects.get().reason, "late_payment")

        response = self.report(order_id, kind="short", note="Only 8 kg came")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["problem_kind"], "short")
        self.settle(self.staff_page(), order_id, "479.00", "100.00")
        self.run_deadlines()
        # The Strike for paying late stays; settling doesn't add another.
        self.assertEqual(BuyerStrike.objects.count(), 1)

    def test_a_payment_clearing_while_a_problem_is_open_completes_nothing(self):
        order_id = self.arrived_order()
        self.pay(order_id)
        stale = Payment.objects.get(order_id=order_id)
        Payment.objects.filter(pk=stale.pk).update(
            created_at=timezone.now() - timedelta(hours=2)
        )
        self.assertEqual(self.report(order_id).status_code, 200)

        self.assertEqual(self.clear(stale).data["outcome"], "flagged")

        stale.refresh_from_db()
        self.assertTrue(stale.needs_attention)
        self.assertEqual(self.status(order_id), "arrived")
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        self.assertEqual(self.sent, [])
        # The problem still waits for Staff, who settle it as usual.
        self.assertIsNone(self.detail(order_id)["problem_settled_at"])
        self.settle(self.staff_page(), order_id, "479.00", "100.00")
        self.assertIsNotNone(self.detail(order_id)["problem_settled_at"])

    # Staff's side.

    def test_a_deleted_order_leaves_the_staff_problem_list(self):
        order_id = self.arrived_order()
        self.report(order_id)
        page = self.staff_page()
        self.assertContains(page.get(PAGE), f"{PAGE}{order_id}/")

        Order.objects.filter(pk=order_id).update(deleted_at=timezone.now())

        self.assertNotContains(page.get(PAGE), f"{PAGE}{order_id}/")
        self.assertNotContains(page.get(f"{PAGE}all/?problem=1"), f"#{order_id}<")

    def staff_page(self):
        staff = get_user_model().objects.create_superuser(
            username="problem_staff", password="LocalStaff!482"
        )
        page = Client()
        page.force_login(staff)
        return page

    def settle(self, page, order_id, amount, farmer_shortfall, note="Agreed"):
        with self.captureOnCommitCallbacks(execute=True):
            return page.post(
                f"{PAGE}{order_id}/",
                {
                    "action": "settle",
                    "order_id": order_id,
                    "amount": amount,
                    "farmer_shortfall": farmer_shortfall,
                    "note": note,
                },
                follow=True,
            )

    def test_staff_settle_an_amount_and_the_payouts_shrink_by_the_split(self):
        order_id = self.arrived_order()
        self.report(order_id, kind="damaged", note="Two crates crushed")
        page = self.staff_page()
        overview = page.get(PAGE)
        self.assertContains(overview, "Two crates crushed")
        self.assertContains(overview, "Damaged")
        # A delivered Order's full amount includes its Delivery Fee (ticket 49).
        self.assertContains(page.get(f"{PAGE}{order_id}/"), ", Delivery Fee ₱")

        # The Buyer owes ₱479 of ₱579: the Farmer's Payout bears ₱60 and the
        # Delivery Fee Payout the other ₱40.
        response = self.settle(page, order_id, "479.00", "60.00", "Crushed in transit")

        self.assertContains(response, f"Order #{order_id} is settled")
        terms = OrderTerms.objects.get(order_id=order_id)
        self.assertEqual(terms.status, "arrived")
        audit = AuditLog.objects.get(action_type="ORDER_PROBLEM_SETTLED_BY_STAFF")
        self.assertEqual(audit.target_id, order_id)
        self.assertEqual(
            json.loads(audit.new_values),
            {
                "amount": "479.00",
                "farmer_shortfall": "60.00",
                "delivery_fee_shortfall": "40.00",
                "caused_by": "staff",
                "note": "Crushed in transit",
            },
        )
        detail = self.detail(order_id)
        self.assertEqual(detail["total"], Decimal("479.00"))
        self.assertEqual(detail["farmer_shortfall"], Decimal("60.00"))
        self.assertEqual(detail["delivery_fee_shortfall"], Decimal("40.00"))
        told = self.notifications(self.buyer, "order.problem_settled").get()
        self.assertIn("₱479.00", told.body)
        for user in (self.farmer, self.haul.user):
            self.assertTrue(self.notifications(user, "order.problem_settled").exists())
        self.assertNotContains(page.get(PAGE), "Two crates crushed")

        self.assertEqual(self.pay(order_id).status_code, 201)
        payment = Payment.objects.get(order_id=order_id)
        self.assertEqual(payment.amount, Decimal("479.00"))
        self.assertEqual(self.clear(payment).data["outcome"], "paid")

        self.assertEqual(self.status(order_id), "completed")
        payouts = {p.kind: p.amount for p in Payout.objects.filter(order_id=order_id)}
        self.assertEqual(
            payouts, {"farmer": Decimal("290.00"), "delivery_fee": Decimal("189.00")}
        )
        self.assertEqual(len(self.sent), 2)

    def test_settling_restarts_the_24_hours_to_pay(self):
        order_id = self.arrived_order()
        self.requested_hours_ago(order_id, 21)
        self.run_deadlines()  # Reminded with 3 hours left.
        self.report(order_id)
        before = timezone.now()

        self.settle(self.staff_page(), order_id, "500.00", "0.00")

        pay_by = self.detail(order_id)["pay_by"]
        self.assertGreaterEqual(pay_by, before + timedelta(hours=24))
        self.assertLessEqual(pay_by, timezone.now() + timedelta(hours=24))
        # The fresh window runs like any other: one reminder, then overdue.
        self.requested_hours_ago(order_id, 21)
        self.run_deadlines()
        self.assertEqual(
            self.notifications(self.buyer, "order.payment_reminder").count(), 2
        )
        self.requested_hours_ago(order_id, 25)
        self.run_deadlines()
        self.assertEqual(BuyerStrike.objects.get().reason, "late_payment")
        self.assertIn(
            "₱500.00",
            self.notifications(self.buyer, "order.payment_overdue").get().body,
        )

    def test_settling_at_nothing_completes_the_order_with_no_payment_or_payouts(
        self,
    ):
        order_id = self.arrived_order()
        self.report(order_id, kind="wrong", note="Potatoes, not tomatoes")

        response = self.settle(self.staff_page(), order_id, "0", "350.00")

        self.assertContains(response, f"Order #{order_id} is settled at nothing")
        self.assertEqual(self.status(order_id), "completed")
        detail = self.detail(order_id)
        self.assertEqual(detail["history"][-1]["by"], "staff")
        self.assertEqual(detail["total"], Decimal("0.00"))
        self.assertEqual(self.pay(order_id).status_code, 409)
        self.assertFalse(Payment.objects.filter(order_id=order_id).exists())
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        self.assertEqual(self.sent, [])
        for user in (self.buyer, self.farmer, self.haul.user):
            self.assertTrue(self.notifications(user, "order.completed").exists())
        self.assertTrue(
            AuditLog.objects.filter(
                action_type="ORDER_PROBLEM_SETTLED_BY_STAFF", target_id=order_id
            ).exists()
        )

    def test_a_settlement_must_add_up_and_happens_once(self):
        page = self.staff_page()
        unreported = self.arrived_order()
        self.assertContains(
            self.settle(page, unreported, "579.00", "0"),
            "Only an Order with a reported problem",
        )
        order_id = self.arrived_order()
        self.report(order_id)
        refused = {
            ("600.00", "0"): "The Buyer owes from ₱0.00 to the full ₱579.00",
            ("-1", "0"): "The Buyer owes from",
            ("100.00", "400.00"): "Payout can bear from ₱0.00 to ₱350.00",
            # ₱479 short, but the Delivery Fee is only ₱229.
            ("100.00", "0"): "must bear exactly that",
            ("500.00", "100.00"): "must bear exactly that",
            ("lots", "0"): "Enter the amounts in pesos",
        }
        for (amount, farmer), message in refused.items():
            self.assertContains(self.settle(page, order_id, amount, farmer), message)
        self.assertFalse(
            AuditLog.objects.filter(action_type="ORDER_PROBLEM_SETTLED_BY_STAFF")
        )
        self.assertEqual(self.pay(order_id).status_code, 409)

        self.settle(page, order_id, "579.00", "0")  # Nothing wrong after all.

        self.assertContains(
            self.settle(page, order_id, "0", "350.00"),
            "Only an Order with a reported problem",
        )
        self.assertEqual(self.report(order_id).status_code, 409)
        self.assertEqual(self.pay(order_id).status_code, 201)

    def test_a_buyer_pickups_shortfall_falls_on_the_farmer(self):
        order_id = self.accepted_order(delivery_choice="buyer_pickup")
        self.farmer_api.post(f"/api/farmers/v3/orders/{order_id}/picked-up/")
        self.report(order_id, kind="short", note="Only 7 kg")
        page = self.staff_page()
        form = page.get(f"{PAGE}{order_id}/")
        self.assertContains(form, "Full amount ₱350.00: produce ₱350.00.")
        self.assertContains(
            self.settle(page, order_id, "245.00", "0"), "must bear exactly that"
        )

        self.settle(page, order_id, "245.00", "105.00")

        self.pay(order_id)
        self.clear(Payment.objects.get(order_id=order_id))
        self.assertEqual(self.status(order_id), "completed")
        payouts = {p.kind: p.amount for p in Payout.objects.filter(order_id=order_id)}
        self.assertEqual(payouts, {"farmer": Decimal("245.00")})

    def test_a_payment_started_before_the_report_cannot_pay_the_old_amount(self):
        order_id = self.arrived_order()
        self.assertEqual(self.pay(order_id).status_code, 201)
        # Paying is in progress, so the Buyer can't report a problem yet.
        self.assertEqual(self.report(order_id).status_code, 409)
        stale = Payment.objects.get(order_id=order_id)
        Payment.objects.filter(pk=stale.pk).update(
            created_at=timezone.now() - timedelta(hours=2)
        )
        self.assertEqual(self.report(order_id).status_code, 200)
        self.settle(self.staff_page(), order_id, "479.00", "60.00")

        # Paying now charges the settled amount, not the old one.
        self.assertEqual(self.pay(order_id).status_code, 201)
        fresh = Payment.objects.exclude(pk=stale.pk).get(order_id=order_id)
        self.assertEqual(fresh.amount, Decimal("479.00"))
        self.assertEqual(
            [amount for _, amount in self.charges],
            [Decimal("579.00"), Decimal("479.00")],
        )
        # If the abandoned ₱579 Payment clears after all, it is flagged for
        # Staff and completes nothing.
        stale.refresh_from_db()
        self.assertEqual(self.clear(stale).data["outcome"], "flagged")
        self.assertEqual(self.status(order_id), "arrived")
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        self.assertEqual(self.clear(fresh, "wh_2").data["outcome"], "paid")
        self.assertEqual(self.status(order_id), "completed")

    def test_an_old_payment_clearing_before_the_buyer_pays_again_is_flagged(self):
        order_id = self.arrived_order()
        self.pay(order_id)
        stale = Payment.objects.get(order_id=order_id)
        Payment.objects.filter(pk=stale.pk).update(
            created_at=timezone.now() - timedelta(hours=2)
        )
        self.report(order_id)
        self.settle(self.staff_page(), order_id, "479.00", "60.00")

        self.assertEqual(self.clear(stale).data["outcome"], "flagged")

        stale.refresh_from_db()
        self.assertTrue(stale.needs_attention)
        self.assertEqual(self.status(order_id), "arrived")
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        # The Buyer can still pay what they owe.
        self.assertEqual(self.pay(order_id).status_code, 201)
        fresh = Payment.objects.exclude(pk=stale.pk).get(order_id=order_id)
        self.assertEqual(self.clear(fresh, "wh_2").data["outcome"], "paid")
        payouts = {p.kind: p.amount for p in Payout.objects.filter(order_id=order_id)}
        self.assertEqual(
            payouts, {"farmer": Decimal("290.00"), "delivery_fee": Decimal("189.00")}
        )
