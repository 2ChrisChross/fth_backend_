"""Ticket 22: Completion and Delivery Fee Payouts. Since ticket 40 an
Arrived Order completes when the Buyer's Payment clears; the confirm step and
the completion 24 hours after arrival are left only for Orders paid first."""

import os
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone

from businesses.completion import complete_due_arrivals
from businesses.models import OrderTerms
from businesses.order_flow import mark_paid
from farmers.models import MarketplaceListing
from movers.models import DeliveryTrip
from movers.test_trips_v3 import TripsV3TestBase
from payments.gateway import PayoutResult
from payments.models import Payout
from payments.xendit import XenditGateway
from shared.models import AuditLog, Notification, PayoutAccount

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
SANDBOX = {
    "XENDIT_SECRET_KEY": "xnd_development_test",
    "XENDIT_CALLBACK_TOKEN": "callback-secret",
    "PAYMENTS_LIVE_MODE": False,
}


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(**SANDBOX)
class CompletionTests(TripsV3TestBase):
    def setUp(self):
        super().setUp()
        self.sent = []

        def fake_payout(gateway, reference_id, amount, number, holder, note):
            self.sent.append((reference_id, amount, number))
            return PayoutResult(f"disb_{reference_id}")

        patcher = patch.object(XenditGateway, "send_gcash_payout", fake_payout)
        patcher.start()
        self.addCleanup(patcher.stop)
        PayoutAccount.objects.create(user=self.haul.user, gcash_number="+639170000001")
        PayoutAccount.objects.create(user=self.farmer, gcash_number="+639170000002")

    def arrived_order(self):
        order_id = self.chosen_order()
        self.assertEqual(self.plan([order_id]).status_code, 201)
        self.assertEqual(self.mover_step(order_id, "picked-up").status_code, 200)
        self.assertEqual(self.arrive(order_id).status_code, 200)
        return order_id

    def buyer_step(self, order_id, step, **data):
        with self.captureOnCommitCallbacks(execute=True):
            return self.buyer_api.post(
                f"/api/businesses/v3/orders/{order_id}/{step}/", data, format="json"
            )

    def fee_payouts(self, order_id):
        return Payout.objects.filter(order_id=order_id, kind="delivery_fee")

    def paid(self, order_id):
        """The Buyer's Payment for an Arrived Order cleared (ticket 40)."""
        with self.captureOnCommitCallbacks(execute=True):
            self.assertTrue(mark_paid(order_id, "test-payment"))
        return OrderTerms.objects.get(order_id=order_id)

    def test_the_buyers_payment_completes_it_and_pays_the_mover_its_fee(self):
        order_id = self.arrived_order()
        detail = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data
        self.assertIsNone(detail["confirm_by"])
        # Paying is the Buyer's confirmation; there is no separate one.
        self.assertEqual(self.buyer_step(order_id, "confirm").status_code, 409)
        terms = self.paid(order_id)
        self.assertEqual(terms.status, "completed")
        self.assertIsNotNone(terms.completed_at)
        payout = self.fee_payouts(order_id).get()
        terms = OrderTerms.objects.get(order_id=order_id)
        self.assertGreater(terms.delivery_fee, 0)
        self.assertEqual(payout.recipient_id, self.haul.user_id)
        self.assertEqual(payout.amount, terms.delivery_fee)
        self.assertEqual(payout.status, "sent")
        self.assertEqual(
            self.sent, [(payout.reference_id, payout.amount, "+639170000001")]
        )
        for user in (self.buyer, self.farmer, self.haul.user):
            self.assertTrue(
                Notification.objects.filter(user=user, kind="order.completed").exists()
            )
        # Once only.
        self.assertEqual(self.buyer_step(order_id, "confirm").status_code, 409)
        self.assertEqual(self.fee_payouts(order_id).count(), 1)
        self.assertEqual(len(self.sent), 1)
        # The Trip stays Completed.
        delivery_trip = DeliveryTrip.objects.get(manifests__order_id=order_id)
        self.assertEqual(delivery_trip.trip_status, 3)

    def test_a_mover_without_a_payout_number_is_paid_once_they_add_one(self):
        PayoutAccount.objects.filter(user=self.haul.user).delete()
        order_id = self.arrived_order()
        self.paid(order_id)
        payout = self.fee_payouts(order_id).get()
        self.assertEqual(payout.status, "no_number")
        self.assertEqual(self.sent, [])
        with self.captureOnCommitCallbacks(execute=True):
            response = self.haul_api.put(
                "/api/movers/payout-number/",
                {"gcash_number": "0917 555 0101"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        payout.refresh_from_db()
        self.assertEqual(payout.status, "sent")
        self.assertEqual(
            self.sent, [(payout.reference_id, payout.amount, "+639175550101")]
        )

    def test_only_the_buyer_of_an_arrived_order_can_confirm(self):
        order_id = self.chosen_order()
        self.assertEqual(self.buyer_step(order_id, "confirm").status_code, 409)
        self.assertEqual(
            self.buyer_step(order_id, "report-problem", note="x").status_code, 409
        )
        other = self.login("businesses", self.other_buyer)
        self.assertEqual(
            other.post(f"/api/businesses/v3/orders/{order_id}/confirm/").status_code,
            404,
        )

    def test_unpaid_arrivals_never_complete_by_themselves(self):
        old = self.arrived_order()
        OrderTerms.objects.filter(order_id=old).update(
            arrived_at=timezone.now() - timedelta(hours=25)
        )
        with self.captureOnCommitCallbacks(execute=True):
            call_command("process_order_deadlines", stdout=open(os.devnull, "w"))
        self.assertEqual(self.status(old), "arrived")
        self.assertEqual(complete_due_arrivals(), 0)
        self.assertFalse(Payout.objects.filter(order_id=old).exists())

    def test_a_reported_problem_waits_for_staff(self):
        order_id = self.arrived_order()
        response = self.buyer_step(order_id, "report-problem", note="Half spoiled")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "arrived")
        self.assertEqual(response.data["problem_note"], "Half spoiled")
        self.assertIsNone(response.data["confirm_by"])
        for user in (self.farmer, self.haul.user):
            self.assertTrue(
                Notification.objects.filter(user=user, kind="order.problem").exists()
            )
        self.assertEqual(
            self.buyer_step(order_id, "report-problem", note="again").status_code, 409
        )
        self.assertEqual(self.buyer_step(order_id, "confirm").status_code, 409)
        # The Payment waits for Staff to settle the problem (ADR 0005).
        self.assertEqual(self.buyer_step(order_id, "pay").status_code, 409)
        # It never completes by itself.
        OrderTerms.objects.filter(order_id=order_id).update(
            arrived_at=timezone.now() - timedelta(hours=48)
        )
        self.assertEqual(complete_due_arrivals(), 0)
        self.assertFalse(self.fee_payouts(order_id).exists())

        staff = get_user_model().objects.create_superuser(
            username="problem_staff", password="LocalStaff!482"
        )
        page = Client()
        page.force_login(staff)
        listing = page.get("/dashboard/marketplace-orders/")
        self.assertContains(listing, "Half spoiled")
        self.assertContains(listing, f"#{order_id}")
        with self.captureOnCommitCallbacks(execute=True):
            response = page.post(
                "/dashboard/marketplace-orders/",
                {
                    "order_id": order_id,
                    "action": "complete",
                    "note": "Refunded off-app",
                },
            )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.status(order_id), "completed")
        # The Buyer paid nothing, so nobody is paid out.
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        audit = AuditLog.objects.get(action_type="ORDER_COMPLETED_BY_STAFF")
        self.assertEqual(audit.target_id, order_id)
        self.assertNotContains(
            page.get("/dashboard/marketplace-orders/"), "Half spoiled"
        )

    def test_problems_must_be_reported_within_24_hours(self):
        order_id = self.arrived_order()
        OrderTerms.objects.filter(order_id=order_id).update(
            arrived_at=timezone.now() - timedelta(hours=25)
        )
        response = self.buyer_step(order_id, "report-problem", note="Late report")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.buyer_step(order_id, "report-problem").status_code, 400)

    def test_the_farmer_who_delivers_earns_the_delivery_fee(self):
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(
            farmer_delivers=True
        )
        order_id = self.accepted_order()
        base = "/api/farmers/v3/orders"
        self.farmer_api.post(f"{base}/{order_id}/picked-up/")
        token = self.photo_token(self.farmer_api, base, order_id)
        self.farmer_api.post(
            f"{base}/{order_id}/arrived/", {"photo": token}, format="json"
        )
        self.paid(order_id)
        payout = self.fee_payouts(order_id).get()
        self.assertEqual(payout.recipient_id, self.farmer.pk)
        self.assertEqual(self.sent[0][2], "+639170000002")

    def test_a_paid_buyer_pickup_completes_when_the_farmer_marks_it_picked_up(self):
        # A Buyer Pickup is paid at pickup (ticket 39, payments/
        # test_pay_at_pickup.py). One is already Paid only when it was a
        # Delivery the Buyer switched to collecting under the old pay-first
        # flow (ticket 23); ticket 41 removes this path.
        order_id = self.pay_first(self.accepted_order())
        OrderTerms.objects.filter(order_id=order_id).update(
            fulfilment="buyer_pickup", delivery_fee=0, distance_km=None
        )
        with self.captureOnCommitCallbacks(execute=True):
            response = self.farmer_api.post(
                f"/api/farmers/v3/orders/{order_id}/picked-up/"
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "completed")
        statuses = [item["status"] for item in response.data["history"]]
        self.assertEqual(statuses[-2:], ["picked_up", "completed"])
        # No Delivery Fee for a Buyer Pickup.
        self.assertFalse(self.fee_payouts(order_id).exists())
        # Buyer Pickups have no "Arrived" step.
        self.assertEqual(
            self.farmer_api.post(
                f"/api/farmers/v3/orders/{order_id}/arrived/", {"photo": "x"}
            ).status_code,
            404,
        )
