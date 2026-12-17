"""Staff cancellations (tickets 24 and 46) and Payments flagged to Staff
(ticket 47). No test calls the real gateway.

Buyers pay on receipt (ADR 0005), so a Staff cancellation moves no money:
no refund, no amount owed, no Payout. v3 has no refunds at all: a Payment
that clears on a closed Order is flagged for Staff to sort out by hand."""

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
from farmers.models import Crop
from movers.models import Delivery, DeliveryTrip
from movers.test_trips_v3 import TripsV3TestBase
from payments.gateway import Charge, PayoutResult
from payments.models import Payment, Payout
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
    """Real Payments through a faked Xendit: charges and Payouts."""

    def setUp(self):
        super().setUp()
        self.payouts_sent = []

        def fake_charge(gateway, reference_id, amount, success_url, failure_url):
            return Charge(f"ewc_{reference_id}", "https://checkout.example/gcash")

        def fake_payout(gateway, reference_id, amount, number, holder, note):
            self.payouts_sent.append((reference_id, amount, number))
            return PayoutResult(f"disb_{reference_id}")

        for name, fake in (
            ("create_gcash_charge", fake_charge),
            ("send_gcash_payout", fake_payout),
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

    def arrived_and_paying(self):
        """A Mover's Delivery that has Arrived, with the Buyer's Payment
        started at the gateway (pending)."""
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.arrive(order_id)
        paying = self.buyer_api.post(f"/api/businesses/v3/orders/{order_id}/pay/")
        self.assertEqual(paying.status_code, 201, paying.data)
        return order_id, Payment.objects.get(order_id=order_id)

    def clear(self, payment, webhook_id="wh_clear"):
        """The gateway confirms the Payment cleared."""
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
        return self.webhook(body, webhook_id)

    def paid_order(self):
        """An Order paid on arrival: Completed, its Payouts sent."""
        order_id, payment = self.arrived_and_paying()
        self.assertEqual(self.clear(payment).data["outcome"], "paid")
        return order_id

    def staff_post(self, **data):
        # An Order's actions are taken on its own page; the Orders list only
        # sorts out flagged Payments (code review P8).
        page = f"{PAGE}{data['order_id']}/" if "order_id" in data else PAGE
        with self.captureOnCommitCallbacks(execute=True):
            return self.page.post(page, data)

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

        # A checkout the Buyer abandoned (still pending after an hour, the
        # same rule as closing as Unpaid) no longer stops Staff; still
        # nothing moves, and the Mover who carried it is paid nothing.
        Payment.objects.filter(order_id=order_id).update(
            created_at=timezone.now() - timedelta(hours=2)
        )
        self.cancel(order_id, "farmer")
        self.assertEqual(self.terms(order_id).status, "cancelled")
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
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

    def test_a_cleared_payment_on_a_cancelled_order_is_flagged_to_staff(self):
        # Only an Order paid before ticket 41's migration can still be
        # cancelled with a cleared Payment; its row is written directly.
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
        self.assertEqual(self.terms(order_id).status, "cancelled")
        payment.refresh_from_db()
        self.assertTrue(payment.needs_attention)
        self.assertEqual(payment.status, "succeeded")
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())

    def test_what_can_be_cancelled(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.arrive(order_id)
        # An Arrived Order with a reported problem can be cancelled.
        self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/report-problem/",
            {"kind": "damaged", "note": "Rotten"},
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


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FlaggedPaymentTests(MoneyTestBase):
    """v3 has no refunds (ticket 47, ADR 0005): a Payment that clears on a
    closed Order is flagged, and Staff sort it out by hand."""

    def flagged_payment(self):
        order_id, payment = self.arrived_and_paying()
        # Closed some other way while the Buyer was paying.
        OrderTerms.objects.filter(order_id=order_id).update(status="withdrawn")
        self.assertEqual(self.clear(payment).data["outcome"], "flagged")
        return payment

    def test_staff_sort_out_a_flagged_payment_by_hand(self):
        payment = self.flagged_payment()
        sort_form = f'name="payment_id" value="{payment.pk}"'
        page = self.page.get(PAGE)
        self.assertContains(page, "Payments to sort out")
        self.assertContains(page, sort_form)
        # No refund actions and no amounts owed anywhere.
        for text in ("Refund in full", "retry_refund", "Amounts owed"):
            self.assertNotContains(page, text)
        detail = self.page.get(f"/dashboard/marketplace-orders/{payment.order_id}/")
        self.assertContains(detail, "sort it out by hand")
        self.assertNotContains(detail, "Refunds")
        # Payouts points to them; they are sorted out on the Orders page.
        payouts_page = self.page.get("/dashboard/payouts/")
        self.assertContains(payouts_page, "1 Payment cleared on a closed Order")
        self.assertContains(payouts_page, f'href="{PAGE}#flagged-payments"')

        # The old refund action does nothing.
        self.staff_post(action="refund_payment", payment_id=payment.pk)
        payment.refresh_from_db()
        self.assertTrue(payment.needs_attention)
        # Clearing the flag needs a note of what Staff did.
        self.staff_post(action="payment_sorted", payment_id=payment.pk, note="")
        payment.refresh_from_db()
        self.assertTrue(payment.needs_attention)

        self.staff_post(
            action="payment_sorted",
            payment_id=payment.pk,
            note="Refunded in Xendit by hand",
        )
        payment.refresh_from_db()
        self.assertFalse(payment.needs_attention)
        self.assertEqual(payment.status, "succeeded")
        audit = AuditLog.objects.get(action_type="PAYMENT_SORTED_BY_STAFF")
        self.assertEqual(audit.target_id, payment.pk)
        self.assertEqual(audit.staff_user, self.staff)
        self.assertIn("Refunded in Xendit by hand", audit.new_values)
        self.assertNotContains(self.page.get(PAGE), sort_form)
        # Changes nothing else: no Payout, the Order stays closed.
        self.assertFalse(Payout.objects.filter(order_id=payment.order_id).exists())
        self.assertEqual(self.terms(payment.order_id).status, "withdrawn")
        # A second time there is nothing to sort out.
        response = self.staff_post(
            action="payment_sorted", payment_id=payment.pk, note="Again"
        )
        self.assertContains(self.page.get(response.url), "nothing to sort out")
        self.assertEqual(
            AuditLog.objects.filter(action_type="PAYMENT_SORTED_BY_STAFF").count(), 1
        )

    def test_payouts_are_never_reduced_and_the_deadlines_send_no_refunds(self):
        order_id = self.paid_order()
        terms = self.terms(order_id)
        # 10 kg at the Agreed Price of ₱35, in full.
        farmer = Payout.objects.get(order_id=order_id, kind="farmer")
        self.assertEqual(farmer.amount, Decimal("350.00"))
        self.assertIn(
            (farmer.reference_id, Decimal("350.00"), "+639170000002"),
            self.payouts_sent,
        )
        fee = Payout.objects.get(order_id=order_id, kind="delivery_fee")
        self.assertEqual(fee.amount, terms.delivery_fee)
        output = StringIO()
        call_command("process_order_deadlines", stdout=output)
        self.assertNotIn("Refund", output.getvalue())

    def test_a_refund_made_by_hand_in_xendit_is_ignored(self):
        payment = self.flagged_payment()
        body = {
            "event": "ewallet.refund",
            "data": {
                "id": "ewr_by_hand",
                "reference_id": payment.reference_id,
                "status": "SUCCEEDED",
                "charge_amount": float(payment.amount),
                "currency": "PHP",
            },
        }
        response = self.webhook(body, "rf_1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["outcome"], "ignored")
        payment.refresh_from_db()
        self.assertTrue(payment.needs_attention)
