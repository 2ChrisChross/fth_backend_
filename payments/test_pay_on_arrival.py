"""Ticket 40: a delivered Order is paid for on arrival (ADR 0005).

An Accepted Order is an Open Delivery at once (or waits for the Farmer to
carry it). It is Picked Up and then Arrived with a photo, which requests the
Payment (produce plus Delivery Fee). The Payment clearing completes the Order
and sends the Farmer's Payout and the Delivery Fee Payout to whoever carried
it. No test calls the real gateway or photo storage.
"""

import json
import os
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from businesses.models import OrderStatusChange, OrderTerms
from farmers.models import Crop, CropCalendar, MarketplaceListing
from movers.models import Delivery, DeliveryTrip
from movers.test_trips_v3 import TripsV3TestBase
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
class DeliveredOrdersPayOnArrivalTests(TripsV3TestBase):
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

    def choose(self, order_id):
        return self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")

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

    def deadlines(self):
        with self.captureOnCommitCallbacks(execute=True):
            call_command("process_order_deadlines", stdout=StringIO())

    def test_an_accepted_order_is_an_open_delivery_a_mover_can_choose(self):
        order_id = self.accepted_order()
        accepted = Notification.objects.get(user=self.buyer, kind="order.accepted")
        self.assertNotIn("24 hours", accepted.body)

        listed = self.haul_api.get("/api/movers/open-deliveries/").data
        self.assertEqual([item["order_id"] for item in listed], [order_id])

        response = self.choose(order_id)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "accepted")
        self.assertFalse(Payment.objects.filter(order_id=order_id).exists())
        self.assertEqual(self.haul_api.get("/api/movers/open-deliveries/").data, [])

    def chosen_and_arrived(self):
        order_id = self.accepted_order()
        self.choose(order_id)
        trip = self.plan([order_id])
        self.assertEqual(trip.status_code, 201, trip.data)
        response = self.mover_step(order_id, "picked-up")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "picked_up")
        self.assertIsNone(self.detail(order_id)["payment_requested_at"])
        response = self.arrive(order_id)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "arrived")
        return order_id

    def test_a_chosen_delivery_is_picked_up_and_arrives_with_no_payment(self):
        order_id = self.chosen_and_arrived()

        detail = self.detail(order_id)
        self.assertIsNotNone(detail["payment_requested_at"])
        self.assertNotIn("confirm_by", detail)
        self.assertFalse(Payment.objects.filter(order_id=order_id).exists())
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        request = Notification.objects.get(
            user=self.buyer, kind="order.payment_requested"
        )
        # 10 kg x ₱35 + Delivery Fee (49 + 6 x 30 km) = 350 + 229.
        self.assertIn("₱579.00", request.body)
        statuses = [item["status"] for item in detail["history"]]
        self.assertEqual(statuses, ["proposed", "accepted", "picked_up", "arrived"])

    def test_the_buyer_pays_produce_and_delivery_fee_only_once_it_has_arrived(self):
        order_id = self.accepted_order()
        self.assertEqual(self.pay(order_id).status_code, 409)
        self.choose(order_id)
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.assertEqual(self.pay(order_id).status_code, 409)
        self.assertEqual(self.charges, [])

        self.arrive(order_id)
        response = self.pay(order_id)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["amount"], Decimal("579.00"))
        self.assertEqual(self.charges[0][1], Decimal("579.00"))
        self.assertEqual(self.detail(order_id)["payment"]["status"], "pending")

    def test_a_cleared_payment_completes_the_order_and_pays_out_both_once(self):
        order_id = self.chosen_and_arrived()
        self.pay(order_id)
        payment = Payment.objects.get(order_id=order_id)

        self.assertEqual(self.clear(payment).data["outcome"], "paid")

        detail = self.detail(order_id)
        self.assertEqual(detail["status"], "completed")
        self.assertIsNotNone(detail["completed_at"])
        statuses = [item["status"] for item in detail["history"]]
        self.assertEqual(
            statuses, ["proposed", "accepted", "picked_up", "arrived", "completed"]
        )
        payouts = {p.kind: p for p in Payout.objects.filter(order_id=order_id)}
        self.assertEqual(set(payouts), {"farmer", "delivery_fee"})
        self.assertEqual(payouts["farmer"].recipient_id, self.farmer.pk)
        self.assertEqual(payouts["farmer"].amount, Decimal("350.00"))
        self.assertEqual(payouts["delivery_fee"].recipient_id, self.haul.user_id)
        self.assertEqual(payouts["delivery_fee"].amount, Decimal("229.00"))
        self.assertEqual(
            sorted(self.sent),
            sorted(
                [
                    (
                        payouts["farmer"].reference_id,
                        Decimal("350.00"),
                        "+639170000002",
                    ),
                    (
                        payouts["delivery_fee"].reference_id,
                        Decimal("229.00"),
                        "+639170000003",
                    ),
                ]
            ),
        )
        for user in (self.buyer, self.farmer, self.haul.user):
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
        self.assertEqual(Payout.objects.filter(order_id=order_id).count(), 2)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.pay(order_id).status_code, 409)

    def test_the_farmer_carries_an_accepted_order_and_earns_its_delivery_fee(self):
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(
            farmer_delivers=True
        )
        order_id = self.accepted_order()
        self.assertEqual(self.haul_api.get("/api/movers/open-deliveries/").data, [])
        base = "/api/farmers/v3/orders"
        response = self.farmer_api.post(f"{base}/{order_id}/picked-up/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "picked_up")
        token = self.photo_token(self.farmer_api, base, order_id)
        response = self.farmer_api.post(
            f"{base}/{order_id}/arrived/", {"photo": token}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNotNone(response.data["payment_requested_at"])

        self.assertEqual(self.pay(order_id).status_code, 201)
        self.clear(Payment.objects.get(order_id=order_id))

        self.assertEqual(self.detail(order_id)["status"], "completed")
        payouts = Payout.objects.filter(order_id=order_id)
        self.assertEqual(
            sorted((p.kind, p.recipient_id, p.amount) for p in payouts),
            [
                ("delivery_fee", self.farmer.pk, Decimal("229.00")),
                ("farmer", self.farmer.pk, Decimal("350.00")),
            ],
        )

    def test_a_delivered_preorder_is_paid_out_without_waiting_for_the_crop_stage(self):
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
        proposed = self.propose(listing_id=listing.pk, quantity="20.00")
        self.assertTrue(proposed.data["is_preorder"])
        order_id = proposed.data["order_id"]
        self.assertEqual(self.accept(order_id, days=1).status_code, 200)
        self.assertEqual(self.choose(order_id).status_code, 201)
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.arrive(order_id)
        self.pay(order_id)

        self.clear(Payment.objects.get(order_id=order_id))

        # The Buyer already has the produce, so the Payout goes out now.
        payout = Payout.objects.get(order_id=order_id, kind="farmer")
        self.assertEqual(payout.status, "sent")
        self.assertEqual(payout.amount, Decimal("700.00"))

    def test_nothing_lapses_or_completes_an_order_before_the_buyer_pays(self):
        order_id = self.accepted_order()
        OrderTerms.objects.filter(order_id=order_id).update(
            accepted_at=timezone.now() - timedelta(hours=30)
        )
        self.deadlines()
        self.assertEqual(self.detail(order_id)["status"], "accepted")

        self.choose(order_id)
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.arrive(order_id)
        OrderTerms.objects.filter(order_id=order_id).update(
            arrived_at=timezone.now() - timedelta(hours=30)
        )
        self.deadlines()
        # Paying is the only way the Buyer completes it: no confirm step.
        confirm = self.buyer_api.post(f"/api/businesses/v3/orders/{order_id}/confirm/")
        self.assertEqual(confirm.status_code, 404)

        self.assertEqual(self.detail(order_id)["status"], "arrived")
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        self.assertEqual(self.pay(order_id).status_code, 201)

    def test_withdrawing_an_accepted_order_frees_the_delivery_a_mover_chose(self):
        order_id = self.accepted_order()
        self.choose(order_id)
        trip_id = self.plan([order_id]).data["trip_id"]

        response = self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/withdraw/"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "withdrawn")
        self.assertIsNotNone(Delivery.objects.get(order_id=order_id).released_at)
        self.assertIsNotNone(DeliveryTrip.objects.get(pk=trip_id).deleted_at)
        self.assertEqual(self.haul_api.get("/api/movers/v3/deliveries/").data, [])
        self.assertTrue(
            Notification.objects.filter(
                user=self.haul.user, kind="order.withdrawn"
            ).exists()
        )
