"""Ticket 23: releases, Strikes and unchosen Deliveries. Since ticket 40 a
Delivery is open from acceptance and nothing is paid before arrival."""

import os
from datetime import UTC, date, datetime, time, timedelta
from io import StringIO
from unittest import skipUnless
from zoneinfo import ZoneInfo

from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from businesses.lapses import lapse_uncollected_pickups
from businesses.models import BuyerStrike, OrderStatusChange, OrderTerms
from businesses.order_flow import choose_after_unchosen
from businesses.test_cancellation import PAGE, MoneyTestBase
from movers.models import Delivery, DeliveryTrip, Strike
from movers.releases import alert_unchosen, offer_unchosen_choice
from payments.models import Payment
from shared.models import AuditLog, Notification

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
MANILA = ZoneInfo("Asia/Manila")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ReleaseTests(MoneyTestBase):
    def release(self, order_id, api=None):
        return (api or self.haul_api).post(
            f"/api/movers/v3/deliveries/{order_id}/release/"
        )

    def chosen(self, days):
        order_id = self.accepted_order(days=days)
        response = self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(response.status_code, 201, response.data)
        return order_id

    def open_ids(self):
        return [
            item["order_id"]
            for item in self.rival_api.get("/api/movers/open-deliveries/").data
        ]

    def test_releasing_early_reopens_without_a_strike(self):
        order_id = self.chosen(days=3)
        trip_id = self.plan([order_id]).data["trip_id"]
        response = self.release(order_id)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["strike"], False)
        self.assertFalse(Strike.objects.exists())
        self.assertIn(order_id, self.open_ids())
        # Its Planned Trip had nothing else on it: it is kept on record as
        # removed, leaves the Mover's Trip list, and frees the Carrier.
        trip = DeliveryTrip.objects.get(pk=trip_id)
        self.assertIsNotNone(trip.deleted_at)
        self.assertEqual(
            (trip.driver_id, trip.vehicle_id), (self.driver.pk, self.truck.pk)
        )
        listed = [
            item["trip_id"] for item in self.haul_api.get("/api/movers/trips/").data
        ]
        self.assertNotIn(trip_id, listed)
        self.assertEqual(self.plan([self.chosen_order()]).status_code, 201)
        for user in (self.buyer, self.farmer):
            self.assertTrue(
                Notification.objects.filter(
                    user=user, kind="delivery.released"
                ).exists()
            )
        # Another Mover can now choose it.
        response = self.rival_api.post(
            f"/api/movers/open-deliveries/{order_id}/choose/"
        )
        self.assertEqual(response.status_code, 201)

    def test_releasing_late_records_a_strike(self):
        order_id = self.chosen(days=1)
        response = self.release(order_id)
        self.assertEqual(response.data["strike"], True)
        strike = Strike.objects.get()
        self.assertEqual(
            (strike.mover_id, strike.order_id, strike.reason),
            (self.haul.pk, order_id, "late_release"),
        )
        self.assertIsNone(strike.recorded_by)
        self.assertIn(order_id, self.open_ids())

    def test_only_unpicked_deliveries_you_chose_can_be_released(self):
        order_id = self.chosen(days=3)
        self.assertEqual(self.release(order_id, api=self.rival_api).status_code, 404)
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.assertEqual(self.release(order_id).status_code, 409)

    def test_staff_record_a_no_show(self):
        order_id = self.chosen(days=3)
        response = self.staff_post(
            action="no_show", order_id=order_id, note="Never came"
        )
        self.assertEqual(response.status_code, 302)
        strike = Strike.objects.get()
        self.assertEqual(strike.reason, "no_show")
        self.assertEqual(strike.recorded_by, self.staff)
        self.assertIsNotNone(Delivery.objects.get(order_id=order_id).released_at)
        self.assertIn(order_id, self.open_ids())
        self.assertTrue(
            AuditLog.objects.filter(action_type="MOVER_NO_SHOW_STRIKE").exists()
        )
        page = self.page.get(PAGE)
        self.assertContains(page, "Haul Co")
        self.assertContains(page, "Did not show up at the Farm")
        # Nothing to record once nobody holds the Delivery.
        self.staff_post(action="no_show", order_id=order_id)
        self.assertEqual(Strike.objects.count(), 1)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class UnchosenTests(MoneyTestBase):
    def open_ids(self):
        return [
            item["order_id"]
            for item in self.rival_api.get("/api/movers/open-deliveries/").data
        ]

    def age(self, order_id, hours):
        OrderStatusChange.objects.filter(order_id=order_id, status="accepted").update(
            changed_at=timezone.now() - timedelta(hours=hours)
        )

    @override_settings(STAFF_ALERT_EMAILS=["ops@example.com"])
    def test_staff_are_alerted_once_after_48_hours(self):
        old, fresh = self.accepted_order(), self.accepted_order()
        self.age(old, 49)
        self.assertEqual(alert_unchosen(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(f"Order #{old}", mail.outbox[0].body)
        self.assertNotIn(f"Order #{fresh}", mail.outbox[0].body)
        self.assertEqual(alert_unchosen(), 0)
        page = self.page.get(PAGE)
        self.assertContains(page, f"#{old}")
        # Chosen, then released: the 48 hours start again.
        self.haul_api.post(f"/api/movers/open-deliveries/{old}/choose/")
        self.assertEqual(alert_unchosen(), 0)
        self.haul_api.post(f"/api/movers/v3/deliveries/{old}/release/")
        self.assertEqual(alert_unchosen(), 0)

    def offered(self):
        order_id = self.accepted_order(days=1)
        tomorrow = timezone.now() + timedelta(days=1)
        self.assertEqual(offer_unchosen_choice(now=timezone.now()), 0)
        self.assertEqual(offer_unchosen_choice(now=tomorrow), 1)
        self.assertEqual(offer_unchosen_choice(now=tomorrow), 0)
        return order_id

    def test_the_offer_comes_on_the_manila_pickup_date_before_8_am(self):
        order_id = self.accepted_order(days=1)
        OrderTerms.objects.filter(order_id=order_id).update(
            pickup_date=date(2026, 12, 18)
        )
        # 04:00 on 18 December in Manila is still 17 December in UTC.
        early = datetime(2026, 12, 17, 20, 0, tzinfo=UTC)
        self.assertEqual(offer_unchosen_choice(now=early - timedelta(hours=5)), 0)
        self.assertEqual(offer_unchosen_choice(now=early), 1)
        self.assertEqual(self.terms(order_id).unchosen_offered_at, early)

    def choose(self, order_id, choice):
        with self.captureOnCommitCallbacks(execute=True):
            return self.buyer_api.post(
                f"/api/businesses/v3/orders/{order_id}/unchosen-choice/",
                {"choice": choice},
                format="json",
            )

    def test_buyer_switches_to_pickup_and_owes_no_delivery_fee(self):
        order_id = self.offered()
        offer = Notification.objects.get(user=self.buyer, kind="delivery.unchosen")
        self.assertNotIn("refund", offer.body)
        response = self.choose(order_id, "buyer_pickup")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["fulfilment"], "buyer_pickup")
        self.assertEqual(response.data["delivery_fee"], 0)
        self.assertEqual(response.data["total"], response.data["produce_total"])
        # Nothing is carried to the Buyer now, so there is no ETA (ticket 02).
        self.assertIsNone(response.data["travel_minutes"])
        self.assertIsNone(response.data["eta"])
        terms = self.terms(order_id)
        self.assertEqual(
            terms.order.total_payment, terms.quantity_kg * terms.agreed_price_per_kg
        )
        self.assertNotIn(
            order_id,
            [
                i["order_id"]
                for i in self.haul_api.get("/api/movers/open-deliveries/").data
            ],
        )
        # The Buyer is asked to pay for the produce once they collect it.
        done = self.farmer_api.post(f"/api/farmers/v3/orders/{order_id}/picked-up/")
        self.assertEqual(done.data["status"], "picked_up")
        self.assertIsNotNone(done.data["payment_requested_at"])

    def test_buyer_cancels_free_and_no_money_moves(self):
        order_id = self.offered()
        stock = self.stock()
        response = self.choose(order_id, "cancel")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "cancelled")
        self.assertEqual(self.stock(), stock + self.terms(order_id).quantity_kg)
        self.assertFalse(Payment.objects.filter(order_id=order_id).exists())
        change = self.terms(order_id).order.status_changes.last()
        self.assertEqual(
            (change.status, change.changed_by_role), ("cancelled", "buyer")
        )
        # It isn't the Buyer's fault that no Mover came: no Strike.
        self.assertFalse(BuyerStrike.objects.exists())
        # The old name for this choice is gone (ticket 45).
        other = self.offered()
        self.assertEqual(self.choose(other, "refund").status_code, 400)

    def test_the_choice_needs_an_offer_and_no_mover(self):
        def choice_open(order_id):
            url = f"/api/businesses/v3/orders/{order_id}/"
            return self.buyer_api.get(url).data["unchosen_choice_open"]

        not_offered = self.accepted_order()
        self.assertFalse(choice_open(not_offered))
        self.assertEqual(self.choose(not_offered, "cancel").status_code, 409)
        order_id = self.offered()
        self.assertTrue(choice_open(order_id))
        detail = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data
        self.assertEqual(
            detail["unchosen_choice_until"],
            self.terms(order_id).unchosen_offered_at + timedelta(days=2),
        )
        self.assertEqual(self.choose(order_id, "maybe").status_code, 400)

    def test_an_offered_delivery_is_no_longer_open_to_movers(self):
        order_id = self.offered()

        self.assertNotIn(order_id, self.open_ids())
        response = self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(response.status_code, 404, response.data)
        self.assertFalse(Delivery.objects.filter(order_id=order_id).exists())

    def run_deadlines(self):
        out = StringIO()
        with self.captureOnCommitCallbacks(execute=True):
            call_command("process_order_deadlines", stdout=out)
        return out.getvalue()

    def offered_hours_ago(self, order_id, hours):
        OrderTerms.objects.filter(order_id=order_id).update(
            unchosen_offered_at=timezone.now() - timedelta(hours=hours)
        )

    def test_an_unanswered_choice_cancels_the_order_for_free_after_two_days(self):
        order_id = self.offered()
        stock = self.stock()
        self.offered_hours_ago(order_id, 47)
        self.assertIn("0 unanswered", self.run_deadlines())
        self.assertEqual(self.terms(order_id).status, "accepted")

        self.offered_hours_ago(order_id, 49)
        self.assertIn("1 unanswered", self.run_deadlines())
        self.assertIn("0 unanswered", self.run_deadlines())

        terms = self.terms(order_id)
        self.assertEqual(terms.status, "cancelled")
        self.assertEqual(self.stock(), stock + terms.quantity_kg)
        change = terms.order.status_changes.last()
        self.assertEqual(
            (change.status, change.changed_by_role), ("cancelled", "system")
        )
        self.assertFalse(BuyerStrike.objects.exists())
        self.assertFalse(Payment.objects.filter(order_id=order_id).exists())
        audit = AuditLog.objects.get(target_id=order_id)
        self.assertEqual(audit.action_type, "ORDER_CANCELLED_UNANSWERED")
        self.assertIn('"caused_by": "system"', audit.new_values)
        self.assertIn('"strike": false', audit.new_values)
        for user in (self.buyer, self.farmer):
            self.assertEqual(
                Notification.objects.filter(
                    user=user, kind="order.cancelled", data__order_id=order_id
                ).count(),
                1,
            )
        self.assertNotIn(order_id, self.open_ids())

    def test_an_answered_choice_is_never_cancelled_by_the_deadline(self):
        order_id = self.offered()
        self.choose(order_id, "buyer_pickup")
        self.offered_hours_ago(order_id, 72)
        self.run_deadlines()
        self.assertEqual(self.terms(order_id).status, "accepted")

    def test_a_late_switch_to_buyer_pickup_gets_three_full_days(self):
        order_id = self.offered()
        pickup_date = self.terms(order_id).pickup_date

        def day(days, *at):
            """A time on the day so many days after the Pickup Date, Manila."""
            when = time(*at) if at else time(9)
            return datetime.combine(pickup_date + timedelta(days=days), when, MANILA)

        # The Buyer answers long after the Pickup Date. The lifecycle takes
        # the time, so nothing is moved back (architecture ticket 03).
        with self.captureOnCommitCallbacks(execute=True):
            choose_after_unchosen(self.buyer, order_id, "buyer_pickup", now=day(10))
        detail = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data
        self.assertIsNotNone(detail["switched_to_pickup_at"])
        self.assertEqual(self.terms(order_id).switched_to_pickup_at, day(10))

        self.assertEqual(lapse_uncollected_pickups(now=day(10, 10)), 0)
        self.assertEqual(self.terms(order_id).status, "accepted")
        self.assertFalse(BuyerStrike.objects.exists())
        # The 3 days count from the switch: the day of it and 3 more.
        self.assertEqual(lapse_uncollected_pickups(now=day(13, 23, 59)), 0)
        self.assertEqual(self.terms(order_id).status, "accepted")
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(lapse_uncollected_pickups(now=day(14, 0, 1)), 1)
        self.assertEqual(self.terms(order_id).status, "lapsed")
        self.assertEqual(BuyerStrike.objects.get().reason, "uncollected_pickup")
        lapsed = Notification.objects.get(user=self.buyer, kind="order.lapsed")
        self.assertIn("switching to Buyer Pickup", lapsed.body)
