"""Staff cancellations (tickets 24 and 46), Refunds and amounts owed. No test
calls the real gateway.

Buyers pay on receipt (ADR 0005), so a Staff cancellation moves no money:
no refund, no amount owed, no Payout. Refunds and amounts owed are tested on
their own, on Orders put in the old pay-first state (``paid_first_order``),
until ticket 47 removes them."""

import json
import os
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, override_settings

from businesses.models import BuyerStrike, OrderTerms
from farmers.models import Crop
from movers.models import Delivery, DeliveryTrip
from movers.test_trips_v3 import TripsV3TestBase
from payments.gateway import Charge, GatewayError, PayoutResult, RefundResult
from payments.models import OwedAmount, Payment, Payout, Refund
from payments.xendit import XenditGateway
from shared.models import AuditLog, Notification, PayoutAccount

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
SANDBOX = {
    "XENDIT_SECRET_KEY": "xnd_development_test",
    "XENDIT_CALLBACK_TOKEN": "callback-secret",
    "PAYMENTS_LIVE_MODE": False,
}
WEBHOOK = "/api/payments/xendit/webhook/"
PAGE = "/dashboard/marketplace-orders/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(**SANDBOX)
class MoneyTestBase(TripsV3TestBase):
    """Real Payments through a faked Xendit: charges, Payouts and Refunds."""

    def setUp(self):
        super().setUp()
        self.payouts_sent = []
        self.refunds_sent = []
        self.refund_error = None

        def fake_charge(gateway, reference_id, amount, success_url, failure_url):
            return Charge(f"ewc_{reference_id}", "https://checkout.example/gcash")

        def fake_payout(gateway, reference_id, amount, number, holder, note):
            self.payouts_sent.append((reference_id, amount, number))
            return PayoutResult(f"disb_{reference_id}")

        def fake_refund(gateway, charge_id, reference_id, amount, reason):
            if self.refund_error:
                raise GatewayError(self.refund_error)
            self.refunds_sent.append((charge_id, reference_id, amount))
            return RefundResult(f"ewr_{reference_id}", "pending")

        for name, fake in (
            ("create_gcash_charge", fake_charge),
            ("send_gcash_payout", fake_payout),
            ("refund_gcash_charge", fake_refund),
        ):
            patcher = patch.object(XenditGateway, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        PayoutAccount.objects.create(user=self.farmer, gcash_number="+639170000002")
        self.staff = get_user_model().objects.create_superuser(
            username="orders_staff", password="LocalStaff!482"
        )
        self.page = Client()
        self.page.force_login(self.staff)

    def webhook(self, body, webhook_id):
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

    def paid_first_order(self, quantity="10.00", days=3, **propose):
        """An Order in the old pay-first state: Paid, Farmer paid out."""
        return self.pay_first(self.accepted_order(quantity, days, **propose))

    def staff_post(self, **data):
        with self.captureOnCommitCallbacks(execute=True):
            return self.page.post(PAGE, data)

    def cancel(self, order_id, requested_by, note="Asked by phone", strike=False):
        data = {
            "action": "cancel",
            "order_id": order_id,
            "requested_by": requested_by,
            "note": note,
        }
        if strike:
            data["strike"] = "on"
        return self.staff_post(**data)

    def terms(self, order_id):
        return OrderTerms.objects.get(order_id=order_id)

    def stock(self):
        return Crop.objects.get(pk=self.crop.pk).available_stock_kg


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class CancellationTests(MoneyTestBase):
    def test_staff_choose_whether_the_buyer_gets_a_strike(self):
        struck = self.accepted_order()
        self.cancel(struck, "buyer", "Buyer cancelled the day before", strike=True)
        self.assertEqual(self.terms(struck).status, "cancelled")
        strike = BuyerStrike.objects.get(order_id=struck)
        self.assertEqual(strike.buyer, self.buyer)
        self.assertEqual(strike.reason, "staff_cancellation")
        self.assertEqual(strike.recorded_by, self.staff)
        self.assertEqual(strike.note, "Buyer cancelled the day before")
        buyer_note = Notification.objects.get(
            user=self.buyer, kind="order.cancelled", data__order_id=struck
        )
        self.assertIn("Strike", buyer_note.body)
        audit = AuditLog.objects.get(
            action_type="ORDER_CANCELLED_BY_STAFF", target_id=struck
        )
        self.assertIn('"strike": true', audit.new_values)

        spared = self.accepted_order()
        self.cancel(spared, "buyer")
        self.assertEqual(self.terms(spared).status, "cancelled")
        self.assertFalse(BuyerStrike.objects.filter(order_id=spared).exists())
        buyer_note = Notification.objects.get(
            user=self.buyer, kind="order.cancelled", data__order_id=spared
        )
        self.assertNotIn("Strike", buyer_note.body)

    def test_cancelling_waits_while_the_payment_is_at_the_gateway(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.arrive(order_id)
        paying = self.buyer_api.post(f"/api/businesses/v3/orders/{order_id}/pay/")
        self.assertEqual(paying.status_code, 201, paying.data)

        response = self.cancel(order_id, "farmer")
        self.assertEqual(self.terms(order_id).status, "arrived")
        self.assertContains(
            self.page.get(response.url), "Payment is in progress at the gateway"
        )
        self.assertFalse(AuditLog.objects.filter(target_id=order_id).exists())

        # Once the Payment fails, Staff can cancel; still nothing moves, and
        # the Mover who carried it is paid nothing.
        Payment.objects.filter(order_id=order_id).update(status="failed")
        self.cancel(order_id, "farmer")
        self.assertEqual(self.terms(order_id).status, "cancelled")
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        self.assertFalse(Refund.objects.exists())
        mover_note = Notification.objects.get(
            user=self.haul.user, kind="order.cancelled", data__order_id=order_id
        )
        self.assertIn("no Delivery Fee", mover_note.body)

    def test_cancelling_an_accepted_delivery_moves_no_money(self):
        stock_before_order = self.stock()
        order_id = self.chosen_order()
        trip_id = self.plan([order_id]).data["trip_id"]

        response = self.cancel(order_id, "farmer", "Hail destroyed the crop")
        self.assertEqual(response.status_code, 302)
        terms = self.terms(order_id)
        self.assertEqual(terms.status, "cancelled")
        self.assertFalse(terms.stock_held)
        self.assertEqual(self.stock(), stock_before_order)
        self.assertFalse(Refund.objects.filter(order_id=order_id).exists())
        self.assertFalse(OwedAmount.objects.exists())
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        # The Mover's Delivery is released and its emptied Planned Trip is
        # removed: kept on record, but out of the Mover's Trip list.
        self.assertIsNotNone(Delivery.objects.get(order_id=order_id).released_at)
        self.assertIsNotNone(DeliveryTrip.objects.get(pk=trip_id).deleted_at)
        listed = self.haul_api.get("/api/movers/trips/").data
        self.assertNotIn(trip_id, [item["trip_id"] for item in listed])
        for user in (self.buyer, self.farmer, self.haul.user):
            self.assertTrue(
                Notification.objects.filter(user=user, kind="order.cancelled").exists()
            )
        buyer_note = Notification.objects.get(user=self.buyer, kind="order.cancelled")
        self.assertIn("Nothing was paid", buyer_note.body)
        farmer_note = Notification.objects.get(user=self.farmer, kind="order.cancelled")
        self.assertNotIn("Payout", farmer_note.body)
        audit = AuditLog.objects.get(action_type="ORDER_CANCELLED_BY_STAFF")
        self.assertEqual(audit.target_id, order_id)
        self.assertIn('"requested_by": "farmer"', audit.new_values)

    def test_after_pickup_no_stock_comes_back_and_the_carrier_earns_nothing(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        stock = self.stock()
        self.cancel(order_id, "buyer", "The Buyer's restaurant closed")
        self.assertEqual(self.terms(order_id).status, "cancelled")
        # Picked-up produce is gone: no stock comes back.
        self.assertEqual(self.stock(), stock)
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        self.assertFalse(Refund.objects.exists())
        self.assertFalse(OwedAmount.objects.exists())

    def test_a_paid_order_cannot_be_withdrawn_or_cancelled(self):
        order_id = self.paid_first_order()
        response = self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/withdraw/"
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data["detail"],
            "Only a Proposed or Accepted Order can be withdrawn.",
        )
        # Cancelling it would have to move the money back: refused.
        self.cancel(order_id, "farmer")
        self.assertEqual(self.terms(order_id).status, "paid")
        self.assertEqual(self.stock(), Decimal("90"))
        self.assertFalse(Refund.objects.filter(order_id=order_id).exists())
        self.assertFalse(OwedAmount.objects.exists())

    def test_what_can_be_cancelled(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.arrive(order_id)
        # An Arrived Order with a reported problem can be cancelled.
        self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/report-problem/", {"note": "Rotten"}
        )
        self.cancel(order_id, "farmer")
        self.assertEqual(self.terms(order_id).status, "cancelled")
        self.assertNotContains(self.page.get(PAGE), "Rotten")
        # A Proposed Order can be cancelled too: any Order before Completed.
        proposed = self.propose().data["order_id"]
        self.cancel(proposed, "buyer")
        self.assertEqual(self.terms(proposed).status, "cancelled")
        # Cancelled, Completed and unknown Orders can't; nor without a reason.
        completed = self.accepted_order()
        OrderTerms.objects.filter(order_id=completed).update(status="completed")
        for target in (order_id, completed, 999999):
            self.cancel(target, "farmer")
        self.assertEqual(self.terms(completed).status, "completed")
        accepted = self.accepted_order()
        self.cancel(accepted, "farmer", note="")
        self.assertEqual(self.terms(accepted).status, "accepted")
        self.assertEqual(
            AuditLog.objects.filter(action_type="ORDER_CANCELLED_BY_STAFF").count(), 2
        )
        # Nothing was paid, so nothing is refunded.
        self.assertFalse(Refund.objects.exists())


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RefundsAndAmountsOwedTests(MoneyTestBase):
    """Refunds and amounts owed outlive cancellation (ticket 46) only until
    ticket 47 removes them. Cancelling no longer creates either, so these
    start from a late Payment refunded from the dashboard, or an amount owed
    recorded directly."""

    def late_payment_refund(self):
        order_id = self.paid_first_order()
        payment = Payment.objects.get(order_id=order_id)
        Payment.objects.filter(pk=payment.pk).update(needs_refund=True)
        self.staff_post(action="refund_payment", payment_id=payment.pk)
        return payment, Refund.objects.get(payment=payment)

    def owe(self, order_id, amount):
        return OwedAmount.objects.create(
            user=self.farmer, order_id=order_id, amount=Decimal(amount)
        )

    def test_late_payments_are_refunded_from_the_dashboard(self):
        payment, refund = self.late_payment_refund()
        payment.refresh_from_db()
        self.assertFalse(payment.needs_refund)
        self.assertEqual(refund.amount, payment.amount)
        self.assertEqual(refund.status, "sent")
        self.assertEqual(
            self.refunds_sent,
            [(payment.gateway_reference, refund.reference_id, refund.amount)],
        )

        # The refund confirmation arrives once.
        body = {
            "event": "ewallet.refund",
            "data": {"id": f"ewr_{refund.reference_id}", "status": "SUCCEEDED"},
        }
        self.assertEqual(self.webhook(body, "rf_1").data["outcome"], "succeeded")
        self.assertEqual(self.webhook(body, "rf_1").data["outcome"], "duplicate")
        refund.refresh_from_db()
        self.assertEqual(refund.status, "succeeded")
        self.assertTrue(
            Notification.objects.filter(user=self.buyer, kind="refund.sent").exists()
        )

    def test_failed_refunds_are_retried_by_staff(self):
        self.refund_error = "The payment gateway refused the request."
        _, refund = self.late_payment_refund()
        self.assertEqual(refund.status, "failed")
        self.assertContains(self.page.get(PAGE), "refused the request")
        self.refund_error = None
        self.staff_post(action="retry_refund", refund_id=refund.pk)
        refund.refresh_from_db()
        self.assertEqual(refund.status, "sent")
        self.assertEqual(refund.reference_id, f"fth-refund-{refund.pk}-2")
        self.assertTrue(AuditLog.objects.filter(action_type="REFUND_RETRIED").exists())

    def test_a_refund_confirmation_that_beats_our_record_is_retried(self):
        _, refund = self.late_payment_refund()
        saved = refund.gateway_reference
        # As if the webhook arrived before the refund call returned.
        Refund.objects.filter(pk=refund.pk).update(gateway_reference="")
        body = {"event": "ewallet.refund", "data": {"id": saved, "status": "SUCCEEDED"}}
        early = self.webhook(body, "rf_early")
        self.assertEqual(early.status_code, 409)
        self.assertEqual(early.data["outcome"], "unknown")
        Refund.objects.filter(pk=refund.pk).update(gateway_reference=saved)
        # The gateway's retry (same event id) is applied, not dropped.
        retry = self.webhook(body, "rf_early")
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.data["outcome"], "succeeded")

    def test_owed_amounts_come_out_of_the_next_payouts(self):
        owed = self.owe(self.accepted_order(), "350.00")
        self.assertContains(self.page.get(PAGE), "₱350.00")
        # A smaller Order is swallowed whole by the debt; nothing is sent.
        small = self.paid_first_order(quantity="4.00")
        payout = Payout.objects.get(order_id=small, kind="farmer")
        self.assertEqual(payout.status, "succeeded")
        self.assertEqual(
            (payout.amount, payout.deducted), (Decimal("0.00"), Decimal("140.00"))
        )
        # The next one pays the rest of the debt and sends the remainder.
        sent_before = len(self.payouts_sent)
        big = self.paid_first_order(quantity="10.00")
        payout = Payout.objects.get(order_id=big, kind="farmer")
        self.assertEqual(
            (payout.amount, payout.deducted), (Decimal("140.00"), Decimal("210.00"))
        )
        self.assertEqual(self.payouts_sent[sent_before][1], Decimal("140.00"))
        owed.refresh_from_db()
        self.assertEqual(owed.remaining, 0)

    def test_a_payout_failing_while_owed_is_not_owed(self):
        order_id = self.paid_first_order()
        payout = Payout.objects.get(order_id=order_id, kind="farmer")
        self.owe(order_id, payout.amount)
        body = {
            "event": "payout.failed",
            "data": {
                "id": payout.gateway_reference,
                "reference_id": payout.reference_id,
                "status": "FAILED",
            },
        }
        self.assertEqual(self.webhook(body, "po_fail").data["outcome"], "cancelled")
        payout.refresh_from_db()
        self.assertEqual(payout.status, "cancelled")
        self.assertFalse(OwedAmount.objects.filter(order_id=order_id).exists())
