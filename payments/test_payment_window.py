"""Ticket 43: the payment window, overdue Orders and Unpaid.

The Buyer has 24 hours from the Payment request to pay and is reminded once
before it runs out. When it runs out the Buyer gets a Strike and can't
propose new Orders until they pay, Staff are alerted, and the Order stays
open to a late Payment. Staff may close it as Unpaid; then nobody is paid.
No test calls the real gateway or photo storage.
"""

import json
import os
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core import mail
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone

from businesses.models import BuyerStrike, OrderTerms
from businesses.test_orders_v3 import give_business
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
class PaymentWindowTests(TripsV3TestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        give_business(cls.other_buyer)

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

    def arrived_order(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        response = self.arrive(order_id)
        self.assertEqual(response.status_code, 200, response.data)
        return order_id

    def pay(self, order_id):
        return self.buyer_api.post(f"/api/businesses/v3/orders/{order_id}/pay/")

    def requested_hours_ago(self, order_id, hours):
        """Move the Payment request back in time."""
        OrderTerms.objects.filter(order_id=order_id).update(
            payment_requested_at=timezone.now() - timedelta(hours=hours)
        )

    def run_deadlines(self):
        with self.captureOnCommitCallbacks(execute=True):
            call_command("process_order_deadlines", stdout=StringIO())

    def notifications(self, user, kind):
        return Notification.objects.filter(user=user, kind=kind)

    def test_a_reminder_goes_out_once_before_the_24_hours_run_out(self):
        order_id = self.arrived_order()
        detail = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data
        requested = OrderTerms.objects.get(order_id=order_id).payment_requested_at
        self.assertEqual(detail["pay_by"], requested + timedelta(hours=24))

        self.requested_hours_ago(order_id, 10)
        self.run_deadlines()
        self.assertFalse(
            self.notifications(self.buyer, "order.payment_reminder").exists()
        )

        self.requested_hours_ago(order_id, 21)
        self.run_deadlines()
        self.run_deadlines()

        reminders = self.notifications(self.buyer, "order.payment_reminder")
        self.assertEqual(reminders.count(), 1)
        self.assertIn("₱579.00", reminders.get().body)

    def test_when_the_window_runs_out_the_buyer_gets_one_strike_and_staff_one_alert(
        self,
    ):
        order_id = self.arrived_order()
        self.requested_hours_ago(order_id, 23)
        self.run_deadlines()
        self.assertFalse(BuyerStrike.objects.exists())
        self.assertEqual(mail.outbox, [])

        self.requested_hours_ago(order_id, 25)
        self.run_deadlines()
        self.run_deadlines()

        strike = BuyerStrike.objects.get()
        self.assertEqual(
            (strike.buyer_id, strike.order_id, strike.reason, strike.recorded_by),
            (self.buyer.pk, order_id, "late_payment", None),
        )
        alerts = [m for m in mail.outbox if f"#{order_id}" in m.body]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].to, ["ops@example.com"])
        self.assertEqual(
            self.notifications(self.buyer, "order.payment_overdue").count(), 1
        )
        # The Order stays Arrived and can still be paid.
        detail = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data
        self.assertEqual(detail["status"], "arrived")
        self.assertIsNotNone(detail["payment_overdue_at"])
        self.assertEqual(self.pay(order_id).status_code, 201)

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

    def overdue_order(self):
        order_id = self.arrived_order()
        self.requested_hours_ago(order_id, 25)
        self.run_deadlines()
        return order_id

    def test_a_buyer_with_an_overdue_order_cannot_propose_until_they_pay(self):
        order_id = self.overdue_order()

        refused = self.propose()

        self.assertEqual(refused.status_code, 409, refused.data)
        self.assertIn("overdue", refused.data["detail"])
        other = self.propose(client=self.login("businesses", self.other_buyer))
        self.assertEqual(other.status_code, 201, other.data)

        self.pay(order_id)
        self.clear(Payment.objects.get(order_id=order_id))

        allowed = self.propose()
        self.assertEqual(allowed.status_code, 201, allowed.data)

    def test_a_late_payment_still_completes_the_order_and_sends_the_payouts(self):
        order_id = self.overdue_order()
        self.pay(order_id)

        outcome = self.clear(Payment.objects.get(order_id=order_id)).data["outcome"]

        self.assertEqual(outcome, "paid")
        self.assertEqual(self.status(order_id), "completed")
        payouts = {p.kind: p.amount for p in Payout.objects.filter(order_id=order_id)}
        self.assertEqual(
            payouts, {"farmer": Decimal("350.00"), "delivery_fee": Decimal("229.00")}
        )
        self.assertEqual(len(self.sent), 2)
        # The Strike for paying late stays.
        self.assertEqual(BuyerStrike.objects.filter(order_id=order_id).count(), 1)

    def staff_page(self):
        staff = get_user_model().objects.create_superuser(
            username="window_staff", password="LocalStaff!482"
        )
        page = Client()
        page.force_login(staff)
        return page

    def close_unpaid(self, page, order_id, note="Buyer never answered"):
        return page.post(
            f"{PAGE}{order_id}/",
            {"action": "close_unpaid", "order_id": order_id, "note": note},
            follow=True,
        )

    def test_staff_see_overdue_orders_and_close_one_as_unpaid(self):
        on_time = self.arrived_order()
        page = self.staff_page()
        self.assertContains(
            self.close_unpaid(page, on_time), "Only an Order whose Payment is overdue"
        )
        order_id = self.overdue_order()
        overview = page.get(PAGE)
        self.assertContains(overview, "Overdue Payments")
        self.assertContains(overview, f"{PAGE}{order_id}/")

        response = self.close_unpaid(page, order_id)

        self.assertContains(response, f"Order #{order_id} is closed as Unpaid")
        self.assertEqual(self.status(order_id), "unpaid")
        detail = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data
        self.assertEqual(detail["history"][-1]["status"], "unpaid")
        self.assertEqual(detail["history"][-1]["by"], "staff")
        self.assertIsNone(detail["pay_by"])
        audit = AuditLog.objects.get(action_type="ORDER_CLOSED_UNPAID_BY_STAFF")
        self.assertEqual(audit.target_id, order_id)
        for user in (self.buyer, self.farmer, self.haul.user):
            self.assertTrue(self.notifications(user, "order.unpaid").exists())
        # It can't be paid any more, and nobody is paid out.
        refused = self.pay(order_id)
        self.assertEqual(refused.status_code, 409)
        self.assertIn("Unpaid", refused.data["detail"])
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        self.assertEqual(self.sent, [])
        # Closed, it still stops the Buyer proposing (decision of 2026-12-17)
        # until Staff lift the block.
        refused = self.propose()
        self.assertEqual(refused.status_code, 409, refused.data)
        self.assertIn("Unpaid", refused.data["detail"])

    def lift_block(self, page, order_id, note="Paid us in cash at the office"):
        return page.post(
            f"{PAGE}{order_id}/",
            {"action": "lift_block", "order_id": order_id, "note": note},
            follow=True,
        )

    def test_staff_lift_an_unpaid_buyers_block_with_a_note(self):
        order_id = self.overdue_order()
        page = self.staff_page()
        self.assertContains(
            self.lift_block(page, order_id), "Only an Order closed as Unpaid"
        )
        self.close_unpaid(page, order_id)
        self.assertContains(page.get(f"{PAGE}{order_id}/"), "Lift the block")

        refused = self.lift_block(page, order_id, note="  ")
        self.assertContains(refused, "Give a reason for lifting the block.")
        self.assertEqual(self.propose().status_code, 409)

        response = self.lift_block(page, order_id)

        self.assertContains(response, "can propose new Orders again")
        self.assertEqual(self.propose().status_code, 201)
        self.assertEqual(self.status(order_id), "unpaid")
        audit = AuditLog.objects.get(action_type="BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF")
        self.assertEqual(audit.target_id, order_id)
        self.assertEqual(audit.user_id, self.buyer.pk)
        self.assertIn("Paid us in cash at the office", audit.new_values)
        self.assertIn('"caused_by": "staff"', audit.new_values)
        # Once lifted there is nothing more to lift.
        self.assertContains(self.lift_block(page, order_id), "already lifted")
        self.assertEqual(
            AuditLog.objects.filter(
                action_type="BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF"
            ).count(),
            1,
        )

    def test_lifting_the_block_needs_its_own_permission(self):
        order_id = self.overdue_order()
        self.close_unpaid(self.staff_page(), order_id)
        orders = Group.objects.create(name="Order desk")
        orders.permissions.add(Permission.objects.get(codename="manage_orders"))
        clerk = get_user_model().objects.create_user(
            username="order_clerk", password="LocalStaff!482", is_staff=True
        )
        clerk.groups.add(orders)
        page = Client()
        page.force_login(clerk)
        self.assertNotContains(page.get(f"{PAGE}{order_id}/"), "Lift the block")

        response = self.lift_block(page, order_id)

        self.assertContains(response, "You may not lift")
        self.assertEqual(self.propose().status_code, 409)
        orders.permissions.add(Permission.objects.get(codename="lift_unpaid_block"))
        clerk = get_user_model().objects.get(pk=clerk.pk)
        page.force_login(clerk)
        self.lift_block(page, order_id)
        self.assertEqual(self.propose().status_code, 201)

    def test_money_arriving_after_the_order_is_closed_pays_no_one(self):
        order_id = self.overdue_order()
        self.pay(order_id)
        payment = Payment.objects.get(order_id=order_id)
        page = self.staff_page()
        # The Buyer has just started paying: wait for it to clear or fail.
        self.assertContains(
            self.close_unpaid(page, order_id), "The Buyer started a Payment"
        )
        Payment.objects.filter(pk=payment.pk).update(
            created_at=timezone.now() - timedelta(hours=2)
        )
        self.close_unpaid(page, order_id)
        self.assertEqual(self.status(order_id), "unpaid")

        outcome = self.clear(payment).data["outcome"]

        self.assertEqual(outcome, "flagged")
        self.assertEqual(self.status(order_id), "unpaid")
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())

    def test_a_deleted_order_is_never_chased(self):
        order_id = self.arrived_order()
        Order.objects.filter(pk=order_id).update(deleted_at=timezone.now())
        self.requested_hours_ago(order_id, 21)
        self.run_deadlines()
        self.requested_hours_ago(order_id, 25)
        self.run_deadlines()

        self.assertFalse(self.notifications(self.buyer, "order.payment_reminder"))
        self.assertFalse(BuyerStrike.objects.exists())
        self.assertEqual(mail.outbox, [])
        self.assertEqual(self.propose().status_code, 201)
        self.assertNotContains(self.staff_page().get(PAGE), f"{PAGE}{order_id}/")

    def test_a_collected_buyer_pickup_has_the_same_window(self):
        order_id = self.accepted_order(delivery_choice="buyer_pickup")
        collected = self.farmer_api.post(
            f"/api/farmers/v3/orders/{order_id}/picked-up/"
        )
        self.assertEqual(collected.status_code, 200, collected.data)
        self.requested_hours_ago(order_id, 25)

        self.run_deadlines()

        self.assertEqual(self.status(order_id), "picked_up")
        self.assertEqual(BuyerStrike.objects.get().reason, "late_payment")
        self.assertEqual(self.propose().status_code, 409)
        self.close_unpaid(self.staff_page(), order_id)
        self.assertEqual(self.status(order_id), "unpaid")
