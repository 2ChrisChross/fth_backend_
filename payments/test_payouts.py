"""Ticket 19: Farmer Payouts. No test calls the real gateway. Orders here
are Buyer Pickups paid at pickup (ticket 39), so the Farmer's Payout is the
only one."""

import json
import os
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, override_settings
from django.utils import timezone

from businesses.test_orders_v3 import OrderFlowTestBase
from farmers.models import Crop, CropCalendar, MarketplaceListing
from payments.gateway import Charge, GatewayError, PayoutResult
from payments.models import Payment, Payout
from payments.payouts import process_payouts
from payments.xendit import XenditGateway
from shared.models import AuditLog, Notification, PayoutAccount

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
SANDBOX = {
    "XENDIT_SECRET_KEY": "xnd_development_test",
    "XENDIT_CALLBACK_TOKEN": "callback-secret",
    "PAYMENTS_LIVE_MODE": False,
}
WEBHOOK = "/api/payments/xendit/webhook/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(**SANDBOX)
class FarmerPayoutTests(OrderFlowTestBase):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.payout_error = None

        def fake_charge(gateway, reference_id, amount, success_url, failure_url):
            return Charge(f"ewc_{reference_id}", "https://checkout.example/gcash")

        def fake_payout(gateway, reference_id, amount, number, holder, note):
            if self.payout_error:
                raise GatewayError(self.payout_error)
            self.sent.append((reference_id, amount, number))
            return PayoutResult(f"disb_{reference_id}")

        for name, fake in (
            ("create_gcash_charge", fake_charge),
            ("send_gcash_payout", fake_payout),
        ):
            patcher = patch.object(XenditGateway, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def give_number(self, user=None, number="+639171234567"):
        PayoutAccount.objects.create(user=user or self.farmer, gcash_number=number)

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

    def accepted_pickup(self):
        order_id = self.propose(
            quantity="10.00", price="35.00", delivery_choice="buyer_pickup"
        ).data["order_id"]
        self.assertEqual(self.accept(order_id).status_code, 200)
        return order_id

    def paid_order(self, order_id=None):
        """Collected and paid for: the Payment clears and the Order completes."""
        if order_id is None:
            order_id = self.accepted_pickup()
        picked_up = self.farmer_api.post(
            f"/api/farmers/v3/orders/{order_id}/picked-up/"
        )
        self.assertEqual(picked_up.status_code, 200, picked_up.data)
        self.assertEqual(
            self.buyer_api.post(
                f"/api/businesses/v3/orders/{order_id}/pay/"
            ).status_code,
            201,
        )
        payment = Payment.objects.get(order_id=order_id)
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
        self.assertEqual(self.webhook(body, f"pay_{order_id}").data["outcome"], "paid")
        return order_id

    def payout_event(self, payout, status="SUCCEEDED", webhook_id="po_1"):
        return self.webhook(
            {
                "event": f"payout.{status.lower()}",
                "data": {
                    "id": payout.gateway_reference,
                    "reference_id": payout.reference_id,
                    "status": status,
                },
            },
            webhook_id,
        )

    def test_a_paid_order_sends_the_farmer_payout_once(self):
        self.give_number()
        order_id = self.paid_order()
        payout = Payout.objects.get(order_id=order_id)
        # The Farmer gets the produce money only: 10 kg x ₱35.
        self.assertEqual(payout.amount, Decimal("350.00"))
        self.assertEqual(payout.kind, "farmer")
        self.assertEqual(payout.status, "sent")
        self.assertEqual(
            self.sent, [(payout.reference_id, Decimal("350.00"), "+639171234567")]
        )
        self.assertEqual(self.payout_event(payout).data["outcome"], "succeeded")
        self.assertEqual(self.payout_event(payout).data["outcome"], "duplicate")
        self.assertEqual(
            self.payout_event(payout, webhook_id="po_2").data["outcome"], "already"
        )
        payout.refresh_from_db()
        self.assertEqual(payout.status, "succeeded")
        self.assertEqual(
            Notification.objects.filter(user=self.farmer, kind="payout.sent").count(), 1
        )
        process_payouts()
        self.assertEqual(len(self.sent), 1)

    def test_no_payout_number_holds_the_payout_until_one_is_added(self):
        order_id = self.paid_order()
        payout = Payout.objects.get(order_id=order_id)
        self.assertEqual(payout.status, "no_number")
        self.assertEqual(self.sent, [])
        process_payouts()
        self.assertEqual(
            Notification.objects.filter(
                user=self.farmer, kind="payout.needs_number"
            ).count(),
            1,
        )
        staff = get_user_model().objects.create_superuser(
            username="payout_page_staff", password="LocalStaff!482"
        )
        page = Client()
        page.force_login(staff)
        self.assertContains(page.get("/dashboard/payouts/"), "No Payout number")
        with self.captureOnCommitCallbacks(execute=True):
            response = self.farmer_api.put(
                "/api/farmers/payout-number/",
                {"gcash_number": "0917 123 4567"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        payout.refresh_from_db()
        self.assertEqual(payout.status, "sent")
        self.assertEqual(self.sent[0][2], "+639171234567")

    def test_a_preorder_paid_first_waits_for_ready_for_delivery(self):
        # Only an Order paid first waits; one paid on receipt doesn't
        # (payments/test_pay_on_arrival.py). Ticket 41 removes the wait.
        self.give_number()
        today = timezone.localdate()
        crop = Crop.objects.create(farm=self.crop.farm, crop_type=self.crop.crop_type)
        calendar = CropCalendar.objects.create(
            crop=crop,
            pickup_address=self.farm_address,
            expected_quantity_kg=Decimal("100"),
            harvesting_start=today + timedelta(days=30),
            harvesting_end=today + timedelta(days=40),
        )
        listing = MarketplaceListing.objects.create(
            crop=crop,
            calendar=calendar,
            listing_title="Next month's tomatoes",
            listing_price_per_kg=Decimal("30.00"),
            is_active=1,
        )
        order_id = self.buyer_api.post(
            "/api/businesses/v3/orders/",
            {
                "listing_id": listing.pk,
                "quantity_kg": "20.00",
                "agreed_price_per_kg": "30.00",
                "idempotency_key": str(uuid.uuid4()),
            },
            format="json",
        ).data["order_id"]
        accepted = self.farmer_api.post(
            f"/api/farmers/v3/orders/{order_id}/accept/",
            {"pickup_date": (today + timedelta(days=35)).isoformat()},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200, accepted.data)
        self.pay_first(order_id)
        payout = Payout.objects.get(order_id=order_id)
        self.assertEqual(payout.status, "waiting")
        process_payouts()
        self.assertEqual(self.sent, [])
        url = f"/api/farmers/listings/{listing.pk}/calendar/"
        with self.captureOnCommitCallbacks(execute=True):
            self.farmer_api.patch(url, {"crop_stage": "harvesting"}, format="json")
        payout.refresh_from_db()
        self.assertEqual(payout.status, "waiting")
        with self.captureOnCommitCallbacks(execute=True):
            response = self.farmer_api.patch(
                url, {"crop_stage": "ready_for_delivery"}, format="json"
            )
        self.assertEqual(response.status_code, 200, response.data)
        payout.refresh_from_db()
        self.assertEqual(payout.status, "sent")
        self.assertEqual(self.sent[0][1], Decimal("600.00"))

    def test_failed_payouts_are_shown_to_staff_and_can_be_retried(self):
        self.give_number()
        self.payout_error = "The payment gateway refused the request."
        order_id = self.paid_order()
        payout = Payout.objects.get(order_id=order_id)
        self.assertEqual(payout.status, "failed")
        first_reference = payout.reference_id
        staff = get_user_model().objects.create_superuser(
            username="payout_retry_staff", password="LocalStaff!482"
        )
        page = Client()
        page.force_login(staff)
        self.assertContains(page.get("/dashboard/payouts/"), "refused the request")
        self.payout_error = None
        with self.captureOnCommitCallbacks(execute=True):
            page.post("/dashboard/payouts/", {"payout_id": payout.pk})
        payout.refresh_from_db()
        self.assertEqual(payout.status, "sent")
        self.assertEqual(payout.attempts, 2)
        self.assertNotEqual(payout.reference_id, first_reference)
        self.assertEqual(
            AuditLog.objects.get(target_table="PAYOUTS").action_type, "PAYOUT_RETRIED"
        )
        # A failure reported later by the gateway also lands back with Staff.
        self.assertEqual(
            self.payout_event(payout, status="FAILED").data["outcome"], "failed"
        )
        payout.refresh_from_db()
        self.assertEqual(payout.status, "failed")

    def test_interrupted_and_unconfigured_sends_are_picked_up_later(self):
        self.give_number()
        with override_settings(XENDIT_SECRET_KEY=""):
            order_id = self.accepted_pickup()
        order_id = self.paid_order(order_id)
        payout = Payout.objects.get(order_id=order_id)
        # Simulate a crash after the attempt was recorded but before the
        # gateway answered: the sweep resends with the same reference.
        Payout.objects.filter(pk=payout.pk).update(
            status="sending", sending_at=timezone.now() - timedelta(minutes=30)
        )
        reference = payout.reference_id
        self.sent.clear()
        result = process_payouts()
        self.assertEqual(result["resent"], 1)
        self.assertEqual(self.sent[0][0], reference)
        payout.refresh_from_db()
        self.assertEqual(payout.status, "sent")
        # With payments switched off, a pending Payout simply waits.
        Payout.objects.filter(pk=payout.pk).update(status="pending")
        with override_settings(XENDIT_SECRET_KEY=""):
            process_payouts()
        payout.refresh_from_db()
        self.assertEqual(payout.status, "pending")
