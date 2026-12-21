"""Capstone ticket 40: Ratings Due (see GLOSSARY.md: Ratings Due).

From day 3 after an Order's completion (Manila days) until the person has
answered everyone they rate on it (stars or "No opinion"), or its 7 days end,
the person has Ratings Due: New Commitments answer 403 ``ratings_pending``,
and everything else keeps working.
"""

import uuid
from datetime import datetime, time, timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings

from businesses.models import OrderTerms, Rating
from businesses.ratings import MANILA, manila_day
from businesses.ratings_due import due
from businesses.test_ratings import BUYER_API, FARMER_API, MOVER_API, RatingsTestBase
from shared import fake_sms
from shared.models import Notification, PhoneNumber, SmsSetting


def manila(day, hour=12, minute=0):
    return datetime.combine(day, time(hour, minute), tzinfo=MANILA)


class RatingsDueTestBase(RatingsTestBase):
    clock = None

    def at(self, moment):
        """Run the code as if it were ``moment``, until the next ``at`` or
        ``back_to_now``."""
        self.back_to_now()
        self.clock = patch("django.utils.timezone.now", return_value=moment)
        self.clock.start()
        self.addCleanup(self.back_to_now)
        return moment

    def back_to_now(self):
        if self.clock is not None:
            self.clock.stop()
            self.clock = None

    def completed_day(self, order_id):
        return manila_day(OrderTerms.objects.get(order_id=order_id).completed_at)

    def on_day(self, order_id, days, hour=12, minute=0):
        """Move the clock to ``days`` Manila days after the Order completed."""
        day = self.completed_day(order_id) + timedelta(days=days)
        return self.at(manila(day, hour, minute))

    def due_ids(self, user):
        return [item["order_id"] for item in due(user)]


class WhenRatingsAreDueTests(RatingsDueTestBase):
    """The rule, tested directly."""

    def test_not_due_before_day_3(self):
        order_id = self.completed_pickup()
        self.on_day(order_id, 2, hour=23, minute=59)
        self.assertEqual(self.due_ids(self.buyer), [])
        self.assertEqual(self.due_ids(self.farmer), [])

    def test_due_from_the_start_of_day_3(self):
        order_id = self.completed_pickup()
        self.on_day(order_id, 3, hour=0, minute=0)
        self.assertEqual(self.due_ids(self.buyer), [order_id])
        self.assertEqual(self.due_ids(self.farmer), [order_id])
        item = due(self.buyer)[0]
        self.assertEqual(
            item["due_since"], self.completed_day(order_id) + timedelta(days=3)
        )
        self.assertEqual([p["rated"] for p in item["people"]], ["farmer"])

    def test_still_due_on_the_last_day_and_gone_when_the_7_days_end(self):
        order_id = self.completed_pickup()
        self.on_day(order_id, 7, hour=23, minute=59)
        self.assertEqual(self.due_ids(self.buyer), [order_id])
        self.on_day(order_id, 8, hour=0, minute=0)
        self.assertEqual(self.due_ids(self.buyer), [])

    def test_answering_everyone_clears_it_for_that_person_only(self):
        order_id = self.completed_by_mover()
        self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=5)
        self.on_day(order_id, 3)
        # One of two answered: still due.
        self.assertEqual(self.due_ids(self.buyer), [order_id])
        self.back_to_now()
        self.rate(self.buyer_api, BUYER_API, order_id, "mover", no_opinion=True)
        self.on_day(order_id, 3)
        self.assertEqual(self.due_ids(self.buyer), [])
        self.assertEqual(self.due_ids(self.farmer), [order_id])
        self.assertEqual(self.due_ids(self.haul.user), [order_id])

    def test_staff_never_have_ratings_due(self):
        order_id = self.completed_pickup()
        self.on_day(order_id, 4)
        staff = get_user_model().objects.create_user(
            "ratings_due_staff", password="x", is_staff=True
        )
        self.assertEqual(due(staff), [])


class RatingsDueEndpointTests(RatingsDueTestBase):
    """GET ratings/due/, and skipping one Order or all of them, over HTTP."""

    def due_list(self, api, base):
        response = api.get(f"{base}/due/")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def skip(self, api, base, order_id):
        return api.post(f"{base}/due/orders/{order_id}/skip/")

    def completed_days_ago(self, days):
        """A Buyer Pickup completed ``days`` Manila days before today."""
        order_id = self.completed_pickup()
        terms = OrderTerms.objects.get(order_id=order_id)
        OrderTerms.objects.filter(order_id=order_id).update(
            completed_at=terms.completed_at - timedelta(days=days)
        )
        return order_id

    def test_the_list_is_empty_until_day_3_then_names_the_people_to_rate(self):
        order_id = self.completed_pickup()
        self.assertEqual(
            self.due_list(self.buyer_api, BUYER_API), {"count": 0, "orders": []}
        )
        self.on_day(order_id, 3)
        listed = self.due_list(self.buyer_api, BUYER_API)
        self.assertEqual(listed["count"], 1)
        order = listed["orders"][0]
        self.assertEqual(order["order_id"], order_id)
        self.assertEqual([p["rated"] for p in order["people"]], ["farmer"])
        self.assertIsNone(order["people"][0]["rating"])
        self.assertIn("due_since", order)
        self.assertIn("rate_by", order)

    def test_the_list_is_newest_completed_first(self):
        older = self.completed_days_ago(2)
        newer = self.completed_pickup()
        self.on_day(newer, 3)
        listed = self.due_list(self.farmer_api, FARMER_API)
        self.assertEqual([o["order_id"] for o in listed["orders"]], [newer, older])

    def test_skipping_an_order_clears_it_and_reveals_the_other_persons_rating(self):
        order_id = self.completed_by_mover()
        given = self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=2)
        self.assertEqual(given.status_code, 201, given.data)
        self.rate(self.buyer_api, BUYER_API, order_id, "mover", stars=5)
        self.on_day(order_id, 3)

        response = self.skip(self.buyer_api, BUYER_API, order_id)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["skipped"], [order_id])
        self.assertEqual(response.data["due"], {"count": 0, "orders": []})
        # Only the one not yet answered became "No opinion".
        farmer = Rating.objects.get(
            order_id=order_id, rater=self.buyer, rated_role="farmer"
        )
        self.assertIsNone(farmer.stars)
        mover = Rating.objects.get(
            order_id=order_id, rater=self.buyer, rated_role="mover"
        )
        self.assertEqual(mover.stars, 5)
        # The answer reveals the Farmer's Rating of the Buyer.
        received = self.received(self.buyer_api, BUYER_API)
        self.assertEqual(
            [(r["order_id"], r["stars"]) for r in received], [(order_id, 2)]
        )
        # A skip is final.
        again = self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=4)
        self.assertEqual(again.status_code, 409)

    def test_skipping_is_refused_off_the_order_and_once_the_7_days_end(self):
        order_id = self.completed_pickup()
        stranger = self.login("businesses", self.other_buyer)
        self.assertEqual(self.skip(stranger, BUYER_API, order_id).status_code, 404)
        self.on_day(order_id, 8, hour=0)
        self.assertEqual(
            self.skip(self.buyer_api, BUYER_API, order_id).status_code, 409
        )
        self.assertFalse(Rating.objects.filter(order_id=order_id).exists())

    def test_skip_all_answers_every_order_with_ratings_due_and_no_other(self):
        older = self.completed_days_ago(1)
        newer = self.completed_pickup()
        not_yet = self.completed_days_ago(-3)  # completes 3 days after `newer`
        self.on_day(newer, 3)
        self.assertEqual(
            [
                o["order_id"]
                for o in self.due_list(self.farmer_api, FARMER_API)["orders"]
            ],
            [newer, older],
        )

        response = self.farmer_api.post(f"{FARMER_API}/due/skip-all/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["skipped"], [newer, older])
        self.assertEqual(response.data["due"], {"count": 0, "orders": []})
        skipped = Rating.objects.filter(rater=self.farmer, stars__isnull=True)
        self.assertEqual(
            sorted(skipped.values_list("order_id", flat=True)), sorted([newer, older])
        )
        self.assertFalse(Rating.objects.filter(order_id=not_yet).exists())


class NewCommitmentsWaitTests(RatingsDueTestBase):
    """While Ratings are Due, a New Commitment answers 403
    ``ratings_pending``; everything under way, and the rest, still passes.
    Kept per screen as a safety net; the gate itself is tested in
    ``test_new_commitments.py`` (architecture ticket 02)."""

    def assertPending(self, response, order_ids):
        self.assertEqual(response.status_code, 403, response.data)
        self.assertEqual(response.data["code"], "ratings_pending")
        self.assertIn("Rate", response.data["detail"])
        self.assertEqual(response.data["count"], len(order_ids))
        self.assertEqual([o["order_id"] for o in response.data["orders"]], order_ids)

    def assertPasses(self, response, status=None):
        """Not stopped by Ratings Due (and, given ``status``, answered so)."""
        self.assertNotEqual(
            (response.data or {}).get("code")
            if isinstance(response.data, dict)
            else None,
            "ratings_pending",
        )
        if status is not None:
            self.assertEqual(response.status_code, status, response.data)

    def proposal(self, **extra):
        return {
            "listing_id": self.listing.pk,
            "quantity_kg": "5.00",
            "agreed_price_per_kg": "35.00",
            "idempotency_key": str(uuid.uuid4()),
            **extra,
        }

    def test_a_buyer_cannot_propose_but_finishes_what_is_under_way(self):
        done = self.completed_pickup()
        proposed = self.propose().data["order_id"]
        self.on_day(done, 3)

        self.assertPending(self.propose(), [done])
        batch = self.buyer_api.post(
            "/api/businesses/v3/orders/batch/",
            {"items": [self.proposal()]},
            format="json",
        )
        self.assertPending(batch, [done])
        legacy = self.buyer_api.post(
            "/api/businesses/v2/orders/",
            {
                "listing_id": self.listing.pk,
                "quantity_kg": "5.00",
                "idempotency_key": str(uuid.uuid4()),
            },
            format="json",
        )
        self.assertPending(legacy, [done])

        # Browsing, the Profile, messages and notifications, Strikes, and
        # the steps of an Order under way all pass.
        self.assertPasses(self.buyer_api.get("/api/businesses/v3/listings/"), 200)
        self.assertPasses(self.buyer_api.get("/api/businesses/me/"), 200)
        self.assertPasses(self.buyer_api.get("/api/businesses/notifications/"), 200)
        self.assertPasses(self.buyer_api.get("/api/businesses/conversations/"), 200)
        self.assertPasses(self.buyer_api.get("/api/businesses/strikes/"), 200)
        review = self.buyer_api.post(
            "/api/businesses/strikes/999999/review/",
            {"reason": "It was the Farmer's mistake."},
            format="json",
        )
        self.assertPasses(review, 404)  # no such Strike, but not held up
        withdrawn = self.buyer_api.post(
            f"/api/businesses/v3/orders/{proposed}/withdraw/", {}, format="json"
        )
        self.assertPasses(withdrawn, 200)

        # Giving the Rating clears it: the Buyer can propose again.
        given = self.rate(self.buyer_api, BUYER_API, done, "farmer", stars=4)
        self.assertPasses(given, 201)
        self.assertPasses(self.propose(), 201)

    def test_a_farmer_cannot_post_or_edit_listings_but_runs_their_orders(self):
        done = self.completed_pickup()
        proposed = self.propose(delivery_choice="buyer_pickup").data["order_id"]
        self.on_day(done, 3)
        listing = f"/api/farmers/listings/{self.listing.pk}"

        created = self.farmer_api.post(
            "/api/farmers/listings/",
            {
                "crop_id": self.crop.pk,
                "title": "More",
                "price_per_kg": "40.00",
                "is_active": True,
            },
            format="json",
        )
        self.assertPending(created, [done])
        self.assertPending(
            self.farmer_api.patch(
                f"{listing}/", {"price_per_kg": "45.00"}, format="json"
            ),
            [done],
        )
        self.assertPending(
            self.farmer_api.patch(
                f"{listing}/pricing/", {"markup_per_kg": "1.00"}, format="json"
            ),
            [done],
        )
        self.assertPending(
            self.farmer_api.patch(
                f"{listing}/calendar/", {"crop_stage": "growing"}, format="json"
            ),
            [done],
        )
        # Taking a Listing down starts nothing new, so it passes.
        down = self.farmer_api.patch(f"{listing}/", {"is_active": False}, format="json")
        self.assertPasses(down, 200)

        # An Order under way: accept it, hand it over.
        self.assertPasses(self.accept(proposed), 200)
        handed = self.farmer_api.post(f"/api/farmers/v3/orders/{proposed}/picked-up/")
        self.assertPasses(handed, 200)
        self.assertPasses(self.farmer_api.get("/api/farmers/listings/"), 200)
        self.assertPasses(self.farmer_api.get("/api/farmers/payouts/"), 200)
        self.assertPasses(self.farmer_api.get("/api/farmers/payout-number/"))
        self.assertPasses(self.farmer_api.get("/api/farmers/me/"), 200)

        # "Skip this Order" clears it.
        self.assertPasses(
            self.farmer_api.post(f"{FARMER_API}/due/orders/{done}/skip/"), 200
        )
        self.assertPasses(
            self.farmer_api.patch(f"{listing}/", {"is_active": True}, format="json"),
            200,
        )

    def test_a_mover_cannot_choose_or_plan_but_carries_what_is_on_a_trip(self):
        done, carrying = self.chosen_order(), self.chosen_order()
        self.assertEqual(self.plan([done, carrying]).status_code, 201)
        for step in ("picked-up",):
            self.assertEqual(self.mover_step(done, step).status_code, 200)
        self.assertEqual(self.arrive(done).status_code, 200)
        self.pay(done)
        waiting = self.chosen_order()
        open_one, open_two = self.accepted_order("5.00"), self.accepted_order("5.00")
        self.on_day(done, 3)

        chosen = self.haul_api.post(f"/api/movers/open-deliveries/{open_one}/choose/")
        self.assertPending(chosen, [done])
        group = self.haul_api.post(
            "/api/movers/open-deliveries/groups/choose/",
            {"order_ids": [open_one, open_two]},
            format="json",
        )
        self.assertPending(group, [done])
        self.assertPending(self.plan([waiting]), [done])
        legacy = self.haul_api.post(
            "/api/movers/trips/",
            {
                "driver_id": self.driver.pk,
                "vehicle_id": self.truck.pk,
                "order_ids": [waiting],
            },
            format="json",
        )
        self.assertPending(legacy, [done])

        # The Trip under way goes on: pick up, arrive, and the Buyer may pay
        # or report a Problem on it.
        self.assertPasses(self.mover_step(carrying, "picked-up"), 200)
        self.assertPasses(self.arrive(carrying), 200)
        self.assertPasses(
            self.buyer_api.post(
                f"/api/businesses/v3/orders/{carrying}/pay/", {}, format="json"
            )
        )
        problem = self.buyer_api.post(
            f"/api/businesses/v3/orders/{carrying}/report-problem/",
            {"reason": "damaged", "note": "Bruised"},
            format="json",
        )
        self.assertPasses(problem)
        self.assertPasses(self.haul_api.get("/api/movers/open-deliveries/"), 200)
        self.assertPasses(self.haul_api.get("/api/movers/payouts/"), 200)
        self.assertPasses(self.haul_api.get("/api/movers/me/"), 200)

        # "Skip all" clears it.
        self.assertPasses(self.haul_api.post(f"{MOVER_API}/due/skip-all/"), 200)
        again = self.haul_api.post(f"/api/movers/open-deliveries/{open_one}/choose/")
        self.assertPasses(again, 201)


class DueReminderTests(RatingsDueTestBase):
    """``rating.due`` on day 3, sent by the 15-minute deadlines job from 08:00
    in Manila, once per person and Order."""

    def reminders(self, user=None):
        found = Notification.objects.filter(kind="rating.due")
        if user is not None:
            found = found.filter(user=user)
        return found

    def run_job(self):
        out = StringIO()
        with self.captureOnCommitCallbacks(execute=True):
            call_command("process_order_deadlines", stdout=out)
        return out.getvalue()

    def test_day_3_reminds_everyone_who_has_not_answered_once(self):
        order_id = self.completed_by_mover()
        self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=4)
        self.rate(self.farmer_api, FARMER_API, order_id, "mover", stars=4)

        self.on_day(order_id, 2, hour=23)
        self.run_job()
        self.assertFalse(self.reminders().exists())
        self.on_day(order_id, 3, hour=7, minute=59)
        self.run_job()
        self.assertFalse(self.reminders().exists())

        self.on_day(order_id, 3, hour=8)
        output = self.run_job()

        self.assertIn("Ratings Due: 2 reminder(s) sent.", output)
        reminded = set(self.reminders().values_list("user_id", flat=True))
        self.assertEqual(reminded, {self.buyer.pk, self.haul.user.pk})
        note = self.reminders(self.buyer).get()
        last_day = self.completed_day(order_id) + timedelta(days=7)
        self.assertEqual(note.title, "Rate your Orders to keep using Farm to Home")
        self.assertEqual(
            note.body,
            f"Order #{order_id} is waiting for your Rating. Rate it or skip it "
            f"by {last_day:%b} {last_day.day}.",
        )
        self.assertEqual(note.data["order_id"], order_id)
        self.assertEqual(note.data["rate_by"], last_day.isoformat())

        self.on_day(order_id, 4)
        self.run_job()
        self.assertEqual(self.reminders().count(), 2)

    def test_no_reminder_once_answered_or_after_the_7_days(self):
        answered = self.completed_pickup()
        self.rate(self.buyer_api, BUYER_API, answered, "farmer", no_opinion=True)
        self.on_day(answered, 8, hour=9)
        self.run_job()
        self.assertFalse(self.reminders().exists())

    @override_settings(
        SMS_PROVIDER="fake",
        NOTIFICATION_CHANNELS=["shared.sms_notifications.SmsChannel"],
    )
    def test_an_sms_only_farmer_is_texted(self):
        PhoneNumber.objects.create(
            user=self.farmer, mobile_number="+639171110002", is_verified=1
        )
        SmsSetting.objects.create(user=self.farmer, enabled=True, sms_only=True)
        order_id = self.completed_pickup()
        fake_sms.clear()
        self.on_day(order_id, 3, hour=9)

        self.run_job()

        last_day = self.completed_day(order_id) + timedelta(days=7)
        texts = [s.text for s in fake_sms.OUTBOX if s.phone == "+639171110002"]
        self.assertEqual(
            texts,
            [
                f"FTH Order {order_id}: please rate 10kg V3 tomato by "
                f"{last_day:%m/%d} to keep using Farm to Home. Reply RATE "
                f"{order_id} 5 (1-5 stars) or SKIP {order_id}."
            ],
        )
