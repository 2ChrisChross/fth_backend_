"""Ticket 42: Buyer Strikes, starting with withdrawals.

A Buyer can withdraw an Order until it is Picked Up. Withdrawing is free while
Proposed, and once Accepted until 24 hours before the Pickup Date; after that
it gives the Buyer a Strike. Staff see Buyer Strikes on the dashboard."""

import os
from datetime import datetime, time, timedelta
from decimal import Decimal
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone

from businesses.models import BulkBuyer, BuyerStrike, OrderTerms
from businesses.strikes import strike_buyer
from movers.models import Delivery
from movers.test_trips_v3 import TripsV3TestBase
from shared.models import Notification

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PAGE = "/dashboard/marketplace-orders/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class WithdrawalStrikeTests(TripsV3TestBase):
    def withdraw(self, order_id):
        return self.buyer_api.post(f"/api/businesses/v3/orders/{order_id}/withdraw/")

    def chosen(self, days):
        order_id = self.accepted_order(days=days)
        response = self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(response.status_code, 201, response.data)
        return order_id

    def test_withdrawing_within_24_hours_of_the_pickup_date_gives_a_strike(self):
        # Pickup tomorrow: less than 24 hours from the start of its day.
        order_id = self.chosen(days=1)
        self.assertEqual(self.stock(), Decimal("90"))

        response = self.withdraw(order_id)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "withdrawn")
        self.assertIs(response.data["strike"], True)
        strike = BuyerStrike.objects.get()
        self.assertEqual(
            (strike.buyer_id, strike.order_id, strike.reason, strike.recorded_by),
            (self.buyer.pk, order_id, "late_withdrawal", None),
        )
        # The stock goes back, the Delivery is freed and everyone is told.
        self.assertEqual(self.stock(), Decimal("100"))
        self.assertIsNotNone(Delivery.objects.get(order_id=order_id).released_at)
        for user in (self.farmer, self.haul.user):
            self.assertTrue(
                Notification.objects.filter(user=user, kind="order.withdrawn").exists()
            )

    def test_withdrawing_earlier_or_while_proposed_is_free(self):
        accepted = self.chosen(days=2)
        proposed = self.propose().data["order_id"]

        for order_id in (accepted, proposed):
            response = self.withdraw(order_id)
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data["status"], "withdrawn")
            self.assertIs(response.data["strike"], False)

        self.assertFalse(BuyerStrike.objects.exists())
        self.assertEqual(self.stock(), Decimal("100"))
        self.assertTrue(
            Notification.objects.filter(
                user=self.haul.user, kind="order.withdrawn"
            ).exists()
        )

    def test_an_order_cannot_be_withdrawn_once_picked_up(self):
        order_id = self.chosen(days=1)
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")

        response = self.withdraw(order_id)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data["detail"],
            "Only a Proposed or Accepted Order can be withdrawn.",
        )
        self.assertFalse(BuyerStrike.objects.exists())

    def test_staff_see_buyer_strikes_on_the_dashboard(self):
        late = self.chosen(days=1)
        self.withdraw(late)
        self.withdraw(self.accepted_order(days=0))
        staff = get_user_model().objects.create_superuser(
            username="strike_staff", password="LocalStaff!482"
        )
        page = Client()
        page.force_login(staff)

        overview = page.get(PAGE)

        self.assertContains(overview, "Buyer Strikes")
        business = BulkBuyer.objects.get(user=self.buyer)
        self.assertContains(
            overview,
            f'<tr><td><a href="/dashboard/businesses/{business.pk}/">v3_buyer</a>'
            "</td><td>V3 Buyer</td><td>2</td>",
            html=False,
        )
        # Nothing keeps this Buyer from proposing.
        self.assertContains(
            overview, '<span class="fth-badge tone-done">Allowed</span>', count=1
        )
        self.assertContains(overview, f"#{late}")
        self.assertContains(overview, "Withdrew within 24 hours of the Pickup Date")
        detail = page.get(f"{PAGE}{late}/")
        self.assertContains(detail, "Strikes on this Order")
        self.assertContains(detail, "Withdrew within 24 hours of the Pickup Date")

    def test_the_buyer_sees_until_when_withdrawing_is_free(self):
        proposed = self.propose().data["order_id"]
        accepted = self.accepted_order(days=3)

        def free_until(order_id):
            url = f"/api/businesses/v3/orders/{order_id}/"
            return self.buyer_api.get(url).data["withdraw_free_until"]

        self.assertIsNone(free_until(proposed))
        # The start of the day before the Pickup Date, local time.
        day_before = timezone.localdate() + timedelta(days=2)
        expected = timezone.make_aware(datetime.combine(day_before, time.min))
        self.assertEqual(free_until(accepted), expected)
        self.withdraw(accepted)
        self.assertIsNone(free_until(accepted))

    def test_a_rule_that_runs_twice_records_one_strike(self):
        order_id = self.accepted_order()
        terms = OrderTerms.objects.select_related("order").get(order_id=order_id)
        first = strike_buyer(terms, BuyerStrike.Reason.LATE_WITHDRAWAL)
        again = strike_buyer(terms, BuyerStrike.Reason.LATE_WITHDRAWAL, note="x")
        self.assertEqual(first.pk, again.pk)
        self.assertEqual(BuyerStrike.objects.filter(buyer=self.buyer).count(), 1)
