"""Architecture ticket 07 (decision Q38): a Mover sees why each Strike was
given and what to do next, and may ask for one Strike Review per Strike
within 30 days, like a Buyer. Staff with the review permission remove the
Strike or keep it with a reply; the Mover is told either way, and Staff
pages read both parties' Strikes through the Strike module."""

import os
from datetime import timedelta
from unittest import skipUnless

from django.core import mail
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from businesses.models import StrikeReview
from businesses.test_cancellation import PAGE, MoneyTestBase
from dashboard.test_needs_attention import queue, staff_user
from movers.models import Mover, Strike
from shared.models import AuditLog, Notification

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
STRIKES = "/api/movers/strikes/"
REVIEWS = "/dashboard/strike-reviews/"


def review_url(strike_id):
    return f"{STRIKES}{strike_id}/review/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class MoverStrikeReviewTests(MoneyTestBase):
    def chosen(self, days=3):
        order_id = self.accepted_order(days=days)
        response = self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(response.status_code, 201, response.data)
        return order_id

    def no_show(self, note="Never came"):
        order_id = self.chosen()
        response = self.staff_post(action="no_show", order_id=order_id, note=note)
        self.assertEqual(response.status_code, 302)
        return Strike.objects.get(order_id=order_id)

    def late_release(self):
        order_id = self.chosen(days=1)
        released = self.haul_api.post(f"/api/movers/v3/deliveries/{order_id}/release/")
        self.assertEqual(released.data["strike"], True)
        return Strike.objects.get(order_id=order_id)

    def mine(self, strike, api=None):
        return next(
            item
            for item in (api or self.haul_api).get(STRIKES).data["strikes"]
            if item["strike_id"] == strike.pk
        )

    def ask(self, strike, reason="The Farm was closed when we came.", api=None):
        return (api or self.haul_api).post(
            review_url(strike.pk), {"reason": reason}, format="json"
        )

    def decide(self, review, action, reply="", page=None, **extra):
        with self.captureOnCommitCallbacks(execute=True):
            return (page or self.page).post(
                REVIEWS,
                {"review_id": review.pk, "action": action, "reply": reply, **extra},
                follow=not extra,
            )

    def test_each_strike_says_why_what_to_do_now_and_offers_a_review(self):
        strike = self.late_release()

        shown = self.mine(strike)

        self.assertEqual(
            {key: shown[key] for key in ("order_id", "reason", "reason_label", "note")},
            {
                "order_id": strike.order_id,
                "reason": "late_release",
                "reason_label": "Released within 24 hours of the Pickup Date",
                "note": "",
            },
        )
        self.assertTrue(shown["next_step"].startswith("If you can't carry a Delivery"))
        self.assertIs(shown["removed"], False)
        self.assertIsNone(shown["review"])
        self.assertIs(shown["can_ask_review"], True)
        self.assertEqual(shown["review_until"], strike.created_at + timedelta(days=30))
        self.assertIn("created_at", shown)

    def test_a_no_show_tells_the_mover_what_to_do_and_offers_a_review(self):
        strike = self.no_show()

        note = Notification.objects.get(user=self.haul.user, kind="strike.recorded")

        self.assertEqual(note.title, f"No-show Strike on Order #{strike.order_id}")
        self.assertEqual(
            note.body,
            "Staff recorded that you didn't come to the Farm for this Delivery, "
            "so it is open for other Movers again. Collect each Delivery you "
            "choose at the Farm on its Pickup Date. If you can't, give it back "
            "at least 24 hours before so another Mover can choose it. Think it "
            "was a mistake? Ask for a review on your Profile within 30 days.",
        )
        self.assertEqual(
            note.data, {"strike_id": strike.pk, "order_id": strike.order_id}
        )

    def test_the_mover_asks_once_within_30_days(self):
        strike = self.no_show()

        response = self.ask(strike, "  The Farm was closed.  ")

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["review"]["state"], "asked")
        shown = self.mine(strike)
        self.assertEqual(shown["review"]["reason"], "The Farm was closed.")
        self.assertIs(shown["can_ask_review"], False)
        # Asking changes nothing yet: the Strike still counts.
        self.assertEqual(self.haul_api.get(STRIKES).data["count"], 1)
        again = self.ask(strike, "Please look again.")
        self.assertEqual(again.status_code, 409)
        self.assertEqual(
            again.data["detail"], "You already asked for a review of this Strike."
        )

    def test_a_review_is_refused_after_30_days_or_without_a_reason(self):
        strike = self.no_show()
        blank = self.ask(strike, "   ")
        self.assertEqual(blank.status_code, 400)
        self.assertEqual(
            blank.data["reason"],
            ["Tell Staff why you think this Strike was a mistake."],
        )
        Strike.objects.filter(pk=strike.pk).update(
            created_at=timezone.now() - timedelta(days=30, minutes=1)
        )
        self.assertIs(self.mine(strike)["can_ask_review"], False)

        response = self.ask(strike)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data["detail"],
            "A review can be asked within 30 days of a Strike, and that time has "
            "passed for this one.",
        )

    def test_only_the_movers_own_strikes_and_only_movers(self):
        strike = self.no_show()

        self.assertEqual(self.ask(strike, api=self.rival_api).status_code, 404)
        self.assertEqual(self.ask(strike, api=self.buyer_api).status_code, 401)

        self.assertIsNone(self.mine(strike)["review"])
        self.assertFalse(StrikeReview.objects.exists())

    def test_staff_remove_the_strike_and_counts_and_notices_follow(self):
        Mover.objects.filter(pk=self.haul.pk).update(contact_email="haul@example.org")
        strike = self.no_show()
        self.assertEqual(self.ask(strike).status_code, 201)
        self.assertEqual(queue(self.page.get("/dashboard/"), "strike_reviews")[0], 1)
        waiting = self.page.get(REVIEWS)
        self.assertContains(waiting, "The Farm was closed when we came.")
        self.assertContains(waiting, "Haul Co")
        self.assertContains(waiting, "Did not show up at the Farm")
        self.assertContains(waiting, "Reply to the Mover")
        review = StrikeReview.objects.get(mover_strike=strike)

        page = self.decide(review, "remove", "Our mistake.")

        self.assertContains(
            page,
            f"Strike on Order #{strike.order_id} removed: it no longer counts "
            "against the Mover. The Mover is told.",
        )
        data = self.haul_api.get(STRIKES).data
        self.assertEqual(data["count"], 0)
        self.assertIs(data["strikes"][0]["removed"], True)
        self.assertEqual(data["strikes"][0]["review"]["state"], "removed")
        self.assertEqual(data["strikes"][0]["review"]["reply"], "Our mistake.")
        self.assertEqual(queue(self.page.get("/dashboard/"), "strike_reviews")[0], 0)
        note = Notification.objects.get(user=self.haul.user, kind="strike.reviewed")
        self.assertEqual(note.title, "Strike removed after review")
        self.assertEqual(mail.outbox[-1].to, ["haul@example.org"])
        self.assertTrue(
            AuditLog.objects.filter(
                action_type="MOVER_STRIKE_REMOVED_AFTER_REVIEW",
                target_table="STRIKES",
                target_id=strike.pk,
            ).exists()
        )
        audit = self.page.get("/dashboard/audit-logs/")
        self.assertContains(audit, "Strike removed after review")
        self.assertContains(audit, f"Strike on Order #{strike.order_id}")
        # Staff pages count it no more but still show it, marked removed.
        orders = self.page.get(PAGE)
        self.assertContains(orders, "No Mover has a Strike that counts.")
        self.assertContains(orders, "Removed after review")
        detail = self.page.get(f"{PAGE}{strike.order_id}/")
        self.assertContains(detail, "Removed after review")
        mover_page = self.page.get(reverse("movers:detail", args=[self.haul.pk]))
        self.assertContains(mover_page, "<dt>Strikes</dt><dd>0</dd>", html=True)
        self.assertContains(mover_page, "Removed after review")
        self.assertContains(mover_page, "Our mistake.")

    def test_staff_keep_the_strike_with_a_reply_the_mover_reads(self):
        strike = self.no_show()
        self.ask(strike)
        review = StrikeReview.objects.get(mover_strike=strike)

        refused = self.decide(review, "keep")
        self.assertContains(refused, "Write the Mover a reply")
        page = self.decide(review, "keep", "The Farmer waited all morning.")

        self.assertContains(
            page,
            f"Strike on Order #{strike.order_id} kept. The Mover is told and reads "
            "your reply.",
        )
        shown = self.mine(strike)
        self.assertEqual(shown["review"]["state"], "kept")
        self.assertEqual(shown["review"]["reply"], "The Farmer waited all morning.")
        self.assertEqual(self.haul_api.get(STRIKES).data["count"], 1)
        note = Notification.objects.get(user=self.haul.user, kind="strike.reviewed")
        self.assertEqual(note.title, "Strike kept after review")
        recent = self.page.get(REVIEWS)
        self.assertContains(recent, "The Farmer waited all morning.")
        self.assertContains(recent, "Kept")

    def test_the_movers_staff_page_decides_beside_the_strike(self):
        strike = self.no_show()
        self.ask(strike)
        review = StrikeReview.objects.get(mover_strike=strike)
        url = reverse("movers:detail", args=[self.haul.pk])

        page = self.page.get(url)

        self.assertContains(page, "Review asked")
        self.assertContains(page, "The Farm was closed when we came.")
        self.assertContains(page, f'<input type="hidden" name="next" value="{url}">')
        clerk = Client()
        clerk.force_login(staff_user("mover_clerk", "farmers.manage_dashboard_records"))
        seen = clerk.get(url)
        self.assertContains(seen, "The Farm was closed when we came.")
        self.assertNotContains(seen, 'name="review_id"')
        back = self.decide(review, "remove", next=url)
        self.assertRedirects(back, url, fetch_redirect_response=False)
        self.assertContains(self.page.get(url), "<dt>Strikes</dt><dd>0</dd>", html=True)

    def test_only_staff_who_may_review_strikes_decide_a_movers(self):
        strike = self.no_show()
        self.ask(strike)
        review = StrikeReview.objects.get(mover_strike=strike)
        clerk = Client()
        clerk.force_login(staff_user("orders_clerk_07", "businesses.manage_orders"))
        self.assertEqual(self.decide(review, "remove", page=clerk).status_code, 403)
        self.assertEqual(self.haul_api.get(STRIKES).data["count"], 1)
