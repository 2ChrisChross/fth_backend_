"""Ticket 24: Staff cancellations, Refunds and amounts owed. No test calls
the real gateway.

Since ticket 40 nothing is paid before arrival, so cancelling an Accepted or
Picked Up Order moves no money. Refunds and amounts owed are tested on Orders
put in the old pay-first state (``paid_first_order``) until tickets 46-47
remove them."""

import json
import os
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, override_settings

from businesses.models import OrderTerms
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

    def cancel(self, order_id, requested_by, note="Asked by phone"):
        return self.staff_post(
            action="cancel", order_id=order_id, requested_by=requested_by, note=note
        )

    def terms(self, order_id):
        return OrderTerms.objects.get(order_id=order_id)

    def stock(self):
        return Crop.objects.get(pk=self.crop.pk).available_stock_kg


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class CancellationTests(MoneyTestBase):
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

    def test_farmer_cant_supply_refunds_everything_and_the_farmer_owes(self):
        order_id = self.paid_first_order()
        payment = Payment.objects.get(order_id=order_id)
        farmer_payout = Payout.objects.get(order_id=order_id, kind="farmer")
        self.assertEqual(farmer_payout.status, "sent")

        self.cancel(order_id, "farmer", "Hail destroyed the crop")
        self.assertEqual(self.terms(order_id).status, "cancelled")
        refund = Refund.objects.get(order_id=order_id)
        self.assertEqual(refund.amount, payment.amount)
        self.assertEqual(refund.status, "sent")
        self.assertEqual(
            self.refunds_sent,
            [(payment.gateway_reference, refund.reference_id, refund.amount)],
        )
        owed = OwedAmount.objects.get(order_id=order_id)
        self.assertEqual(owed.user_id, self.farmer.pk)
        self.assertEqual(owed.amount, farmer_payout.amount)
        page = self.page.get(PAGE)
        self.assertContains(page, f"₱{owed.amount}")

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

    def test_buyer_changing_their_mind_gets_only_the_delivery_fee_before_pickup(self):
        order_id = self.paid_first_order()
        self.cancel(order_id, "buyer")
        refund = Refund.objects.get(order_id=order_id)
        self.assertEqual(refund.amount, self.terms(order_id).delivery_fee)
        self.assertFalse(OwedAmount.objects.exists())
        self.assertEqual(
            Payout.objects.get(order_id=order_id, kind="farmer").status, "sent"
        )

        # After pickup nothing is refunded.
        later = self.chosen_order()
        self.plan([later])
        self.mover_step(later, "picked-up")
        stock = self.stock()
        self.cancel(later, "buyer")
        self.assertEqual(self.terms(later).status, "cancelled")
        self.assertFalse(Refund.objects.filter(order_id=later).exists())
        # Picked-up produce is gone: no stock comes back.
        self.assertEqual(self.stock(), stock)

    def test_an_unsent_farmer_payout_is_cancelled_instead_of_owed(self):
        PayoutAccount.objects.filter(user=self.farmer).delete()
        order_id = self.paid_first_order()
        self.assertEqual(Payout.objects.get(order_id=order_id).status, "no_number")
        self.cancel(order_id, "farmer")
        self.assertEqual(Payout.objects.get(order_id=order_id).status, "cancelled")
        self.assertFalse(OwedAmount.objects.exists())

    def test_owed_amounts_come_out_of_the_next_payouts(self):
        first = self.paid_first_order()
        self.cancel(first, "farmer")
        owed = OwedAmount.objects.get()
        self.assertEqual(owed.amount, Decimal("350.00"))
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

    def test_a_payout_failing_after_cancellation_is_not_owed(self):
        order_id = self.paid_first_order()
        payout = Payout.objects.get(order_id=order_id, kind="farmer")
        self.cancel(order_id, "farmer")
        self.assertTrue(OwedAmount.objects.filter(order_id=order_id).exists())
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

    def test_failed_refunds_are_retried_by_staff(self):
        self.refund_error = "The payment gateway refused the request."
        order_id = self.paid_first_order()
        self.cancel(order_id, "farmer")
        refund = Refund.objects.get(order_id=order_id)
        self.assertEqual(refund.status, "failed")
        self.assertContains(self.page.get(PAGE), "refused the request")
        self.refund_error = None
        self.staff_post(action="retry_refund", refund_id=refund.pk)
        refund.refresh_from_db()
        self.assertEqual(refund.status, "sent")
        self.assertEqual(refund.reference_id, f"fth-refund-{refund.pk}-2")
        self.assertTrue(AuditLog.objects.filter(action_type="REFUND_RETRIED").exists())

    def test_late_payments_are_refunded_from_the_dashboard(self):
        order_id = self.paid_first_order()
        payment = Payment.objects.get(order_id=order_id)
        Payment.objects.filter(pk=payment.pk).update(needs_refund=True)
        self.staff_post(action="refund_payment", payment_id=payment.pk)
        payment.refresh_from_db()
        self.assertFalse(payment.needs_refund)
        self.assertEqual(Refund.objects.get(payment=payment).amount, payment.amount)

    def test_a_paid_order_cannot_be_withdrawn(self):
        order_id = self.paid_first_order()
        response = self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/withdraw/"
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data["detail"],
            "Only a Proposed or Accepted Order can be withdrawn.",
        )
        self.assertEqual(self.terms(order_id).status, "paid")
        self.assertEqual(self.stock(), Decimal("90"))
        self.assertFalse(Refund.objects.filter(order_id=order_id).exists())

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
        # Cancelled, Proposed and unknown Orders can't; nor without a reason.
        proposed = self.propose().data["order_id"]
        for target in (order_id, proposed, 999999):
            self.cancel(target, "farmer")
        self.assertEqual(self.terms(proposed).status, "proposed")
        accepted = self.accepted_order()
        self.cancel(accepted, "farmer", note="")
        self.assertEqual(self.terms(accepted).status, "accepted")
        # Nothing was paid, so nothing is refunded.
        self.assertFalse(Refund.objects.exists())

    def test_a_refund_confirmation_that_beats_our_record_is_retried(self):
        order_id = self.paid_first_order()
        self.cancel(order_id, "farmer")
        refund = Refund.objects.get(order_id=order_id)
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
