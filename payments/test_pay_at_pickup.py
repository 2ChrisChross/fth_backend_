"""Ticket 39: a Buyer Pickup is paid for at pickup (ADR 0005).

Accepting asks for nothing; the Farmer marks the Order Picked Up when the
Buyer collects it, which requests the Payment; the Payment clearing completes
the Order and sends the Farmer's Payout. No test calls the real gateway.
"""

import json
import os
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from businesses.models import OrderStatusChange, OrderTerms
from businesses.order_flow import lapse_due_orders
from businesses.test_orders_v3 import OrderFlowTestBase
from farmers.models import Crop, CropCalendar, MarketplaceListing
from payments.gateway import Charge, PayoutResult
from payments.models import Payment, Payout
from payments.xendit import XenditGateway
from shared.models import Notification, PayoutAccount

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
SANDBOX = {
    "XENDIT_SECRET_KEY": "xnd_development_test",
    "XENDIT_CALLBACK_TOKEN": "callback-secret",
    "PAYMENTS_LIVE_MODE": False,
}
WEBHOOK = "/api/payments/xendit/webhook/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(**SANDBOX)
class BuyerPickupPaysAtPickupTests(OrderFlowTestBase):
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

    def accepted_pickup(self):
        response = self.propose(delivery_choice="buyer_pickup")
        self.assertEqual(response.status_code, 201, response.data)
        order_id = response.data["order_id"]
        self.assertEqual(self.accept(order_id).status_code, 200)
        return order_id

    def picked_up(self, order_id):
        return self.farmer_api.post(f"/api/farmers/v3/orders/{order_id}/picked-up/")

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

    def detail(self, order_id):
        return self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data

    def test_the_farmer_marks_an_accepted_pickup_picked_up_with_no_payment(self):
        order_id = self.accepted_pickup()
        accepted = Notification.objects.filter(
            user=self.buyer, kind="order.accepted"
        ).get()
        self.assertNotIn("24 hours", accepted.body)
        self.assertIsNone(self.detail(order_id)["payment_requested_at"])

        response = self.picked_up(order_id)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "picked_up")
        self.assertIsNotNone(response.data["picked_up_at"])
        self.assertIsNotNone(response.data["payment_requested_at"])
        self.assertFalse(Payment.objects.filter(order_id=order_id).exists())
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        request = Notification.objects.get(
            user=self.buyer, kind="order.payment_requested"
        )
        # 10 kg at the Agreed Price of ₱35: produce only, no Delivery Fee.
        self.assertIn("₱350.00", request.body)
        # Marking it again changes nothing.
        self.assertEqual(self.picked_up(order_id).status_code, 409)

    def test_the_buyer_pays_for_the_produce_only_once_it_is_picked_up(self):
        order_id = self.accepted_pickup()
        early = self.pay(order_id)
        self.assertEqual(early.status_code, 409)
        self.assertEqual(self.charges, [])

        self.picked_up(order_id)
        response = self.pay(order_id)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["amount"], Decimal("350.00"))
        self.assertEqual(self.charges[0][1], Decimal("350.00"))
        # Asking again returns the same Payment rather than charging twice.
        self.assertEqual(
            self.pay(order_id).data["payment_id"], response.data["payment_id"]
        )
        self.assertEqual(len(self.charges), 1)

    def test_a_cleared_payment_completes_the_order_and_pays_the_farmer_once(self):
        order_id = self.accepted_pickup()
        self.picked_up(order_id)
        self.pay(order_id)
        payment = Payment.objects.get(order_id=order_id)

        self.assertEqual(self.clear(payment).data["outcome"], "paid")

        detail = self.detail(order_id)
        self.assertEqual(detail["status"], "completed")
        self.assertIsNotNone(detail["completed_at"])
        self.assertEqual(detail["payment"]["status"], "succeeded")
        statuses = [item["status"] for item in detail["history"]]
        self.assertEqual(statuses, ["proposed", "accepted", "picked_up", "completed"])
        payout = Payout.objects.get(order_id=order_id)
        self.assertEqual(payout.kind, "farmer")
        self.assertEqual(payout.recipient_id, self.farmer.pk)
        self.assertEqual(payout.amount, Decimal("350.00"))
        self.assertEqual(
            self.sent, [(payout.reference_id, payout.amount, "+639170000002")]
        )
        for user in (self.buyer, self.farmer):
            self.assertEqual(
                Notification.objects.filter(user=user, kind="order.completed").count(),
                1,
            )

        # The same confirmation again, or a second one, changes nothing.
        self.assertEqual(self.clear(payment).data["outcome"], "duplicate")
        self.assertEqual(
            self.clear(payment, webhook_id="wh_2").data["outcome"], "already"
        )
        self.assertEqual(
            OrderStatusChange.objects.filter(
                order_id=order_id, status="completed"
            ).count(),
            1,
        )
        self.assertEqual(Payout.objects.filter(order_id=order_id).count(), 1)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.pay(order_id).status_code, 409)

    def test_an_accepted_pickup_owes_nothing_so_it_does_not_lapse_unpaid(self):
        order_id = self.accepted_pickup()
        OrderTerms.objects.filter(order_id=order_id).update(
            accepted_at=timezone.now() - timedelta(hours=30)
        )

        self.assertEqual(lapse_due_orders(), 0)

        self.assertEqual(self.detail(order_id)["status"], "accepted")
        self.assertEqual(self.picked_up(order_id).status_code, 200)

    def test_delivered_orders_still_pay_first(self):
        order_id = self.propose().data["order_id"]
        self.accept(order_id)
        accepted = Notification.objects.filter(
            user=self.buyer, kind="order.accepted"
        ).get()
        self.assertIn("within 24 hours", accepted.body)
        # 10 kg x ₱35 + Delivery Fee (49 + 6 x 30 km) = 350 + 229.
        response = self.pay(order_id)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["amount"], Decimal("579.00"))
        self.assertEqual(self.picked_up(order_id).status_code, 404)
        self.clear(Payment.objects.get(order_id=order_id))
        self.assertEqual(self.detail(order_id)["status"], "paid")
        self.assertIsNone(self.detail(order_id)["payment_requested_at"])

    def test_a_preorder_collected_and_paid_does_not_wait_for_the_crop_stage(self):
        today = timezone.localdate()
        crop = Crop.objects.create(farm=self.crop.farm, crop_type=self.crop.crop_type)
        calendar = CropCalendar.objects.create(
            crop=crop,
            pickup_address=self.farm_address,
            expected_quantity_kg=Decimal("100"),
            harvesting_start=today,
            harvesting_end=today + timedelta(days=10),
        )
        listing = MarketplaceListing.objects.create(
            crop=crop,
            calendar=calendar,
            listing_title="This week's tomatoes",
            listing_price_per_kg=Decimal("30.00"),
            is_active=1,
        )
        proposed = self.propose(
            listing_id=listing.pk, quantity="20.00", delivery_choice="buyer_pickup"
        )
        self.assertTrue(proposed.data["is_preorder"])
        order_id = proposed.data["order_id"]
        self.assertEqual(self.accept(order_id, days=1).status_code, 200)
        self.picked_up(order_id)
        self.pay(order_id)

        self.clear(Payment.objects.get(order_id=order_id))

        # The Buyer already has the produce, so the Payout goes out now.
        payout = Payout.objects.get(order_id=order_id)
        self.assertEqual(payout.status, "sent")
        self.assertEqual(payout.amount, Decimal("700.00"))
