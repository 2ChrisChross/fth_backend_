"""Ticket 45: a Buyer Pickup never collected.

A Buyer Pickup not Picked Up within 3 days after its Pickup Date becomes
Lapsed when the deadlines command runs: its stock goes back to the Crop and
the Buyer gets a Strike. (The other half of the ticket, the unchosen
Delivery, is tested in movers/test_releases.py.)"""

import os
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest import skipUnless

from django.core.management import call_command
from django.utils import timezone

from businesses.models import BuyerStrike, OrderTerms
from businesses.test_orders_v3 import OrderFlowTestBase
from shared.models import Notification

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class UncollectedPickupTests(OrderFlowTestBase):
    def accepted(self, delivery_choice="buyer_pickup"):
        response = self.propose(delivery_choice=delivery_choice)
        self.assertEqual(response.status_code, 201, response.data)
        order_id = response.data["order_id"]
        self.assertEqual(self.accept(order_id, days=1).status_code, 200)
        return order_id

    def pickup_was(self, order_id, days_ago):
        """Move the Pickup Date into the past, as if the days had gone by."""
        OrderTerms.objects.filter(order_id=order_id).update(
            pickup_date=timezone.localdate() - timedelta(days=days_ago)
        )

    def run_deadlines(self):
        out = StringIO()
        with self.captureOnCommitCallbacks(execute=True):
            call_command("process_order_deadlines", stdout=out)
        return out.getvalue()

    def status(self, order_id):
        response = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["status"]

    def test_an_uncollected_buyer_pickup_lapses_once_with_one_strike(self):
        order_id = self.accepted()
        self.assertEqual(self.stock(), Decimal("90"))
        # The Buyer has the Pickup Date and the 3 days after it.
        self.pickup_was(order_id, days_ago=3)
        self.run_deadlines()
        self.assertEqual(self.status(order_id), "accepted")

        self.pickup_was(order_id, days_ago=4)
        output = self.run_deadlines()
        self.assertIn("Uncollected Buyer Pickups: 1 lapsed.", output)
        self.assertIn("Uncollected Buyer Pickups: 0 lapsed.", self.run_deadlines())

        self.assertEqual(self.status(order_id), "lapsed")
        self.assertEqual(self.stock(), Decimal("100"))
        strike = BuyerStrike.objects.get()
        self.assertEqual(
            (strike.buyer_id, strike.order_id, strike.reason, strike.recorded_by),
            (self.buyer.pk, order_id, "uncollected_pickup", None),
        )
        history = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data[
            "history"
        ]
        lapsed = [step for step in history if step["status"] == "lapsed"]
        self.assertEqual(len(lapsed), 1)
        self.assertEqual(lapsed[0]["by"], "system")
        for user in (self.buyer, self.farmer):
            self.assertEqual(
                Notification.objects.filter(user=user, kind="order.lapsed").count(),
                1,
            )

    def test_only_uncollected_buyer_pickups_lapse(self):
        collected = self.accepted()
        done = self.farmer_api.post(f"/api/farmers/v3/orders/{collected}/picked-up/")
        self.assertEqual(done.status_code, 200, done.data)
        delivery = self.accepted(delivery_choice="delivery")
        for order_id in (collected, delivery):
            self.pickup_was(order_id, days_ago=10)

        self.run_deadlines()

        self.assertEqual(self.status(collected), "picked_up")
        self.assertEqual(self.status(delivery), "accepted")
        self.assertFalse(BuyerStrike.objects.exists())
