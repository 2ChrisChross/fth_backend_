"""Capstone ticket 39: Staff moderate Rating comments and Rating Reviews (see
GLOSSARY.md: Rating, Rating Review).

Every comment waits for Staff with ``businesses.moderate_ratings`` before
anyone but its writer sees it. A rejected comment shows its writer "Not
shown" and the reason, and can be rewritten within the 7 days. The person
rated may ask once per Rating for a Rating Review; Staff remove the stars,
the comment or both, or keep it with a note. Every decision is audited.
"""

from decimal import Decimal
from unittest.mock import patch

from django.test import Client

from businesses.models import Rating, RatingReview
from businesses.test_ratings import (
    BUYER_API,
    FARMER_API,
    RatingsTestBase,
)
from dashboard.test_needs_attention import queue, staff_user
from shared.models import AuditLog, Notification

RATINGS_PAGE = "/dashboard/ratings/"
PERMISSION = "businesses.moderate_ratings"


class ModerationTestBase(RatingsTestBase):
    def setUp(self):
        super().setUp()
        self.moderator = staff_user("rating_moderator", PERMISSION)
        self.page = Client()
        self.page.force_login(self.moderator)

    def commented(self, comment="Late and rude", stars=2):
        """The Buyer rates the Farmer with a comment on a Buyer Pickup, and
        the Farmer answers, so the Buyer's Rating is revealed."""
        order_id = self.completed_pickup()
        self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", stars=stars, comment=comment
        )
        self.rate(self.farmer_api, FARMER_API, order_id, "buyer", no_opinion=True)
        return Rating.objects.get(order_id=order_id, rater_role="buyer")

    def decide_comment(self, rating, action, page=None, **form):
        rating.refresh_from_db()
        return (page or self.page).post(
            RATINGS_PAGE,
            {
                "rating_id": rating.pk,
                "seen": rating.comment_changed_at.isoformat(),
                "action": action,
                **form,
            },
        )

    def farmer_received(self):
        return self.received(self.farmer_api, FARMER_API)

    def buyer_given(self):
        response = self.buyer_api.get(f"{BUYER_API}/given/")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data


class CommentApprovalTests(ModerationTestBase):
    def test_a_comment_is_shown_to_the_person_rated_only_once_approved(self):
        rating = self.commented("Good tomatoes", stars=5)
        self.assertIsNone(self.farmer_received()[0]["comment"])
        self.assertContains(self.page.get(RATINGS_PAGE), "Good tomatoes")

        response = self.decide_comment(rating, "approve")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.farmer_received()[0]["comment"], "Good tomatoes")
        self.assertEqual(self.buyer_given()[0]["comment_state"], "approved")
        audit = AuditLog.objects.get(action_type="RATING_COMMENT_APPROVED")
        self.assertEqual(audit.target_id, rating.pk)
        self.assertEqual(audit.staff_user, self.moderator)

    def test_rejecting_shows_the_writer_not_shown_and_the_reason_only(self):
        rating = self.commented("Call me on 0917 111 2222")

        response = self.decide_comment(rating, "reject", reason="personal_details")

        self.assertEqual(response.status_code, 302)
        self.assertIsNone(self.farmer_received()[0]["comment"])
        mine = self.buyer_given()[0]
        self.assertEqual(mine["comment"], "Call me on 0917 111 2222")
        self.assertEqual(mine["comment_state"], "rejected")
        self.assertEqual(mine["comment_not_shown_reason"], "personal_details")
        self.assertEqual(
            mine["comment_not_shown_reason_text"], "Gives personal details"
        )
        self.assertTrue(mine["can_rewrite_comment"])
        note = Notification.objects.get(
            user=self.buyer, kind="rating.comment_not_shown"
        )
        self.assertIn("Gives personal details", note.body)
        self.assertIn("You can rewrite it until", note.body)
        self.assertTrue(
            AuditLog.objects.filter(
                action_type="RATING_COMMENT_REJECTED", target_id=rating.pk
            ).exists()
        )

    def test_a_rejection_needs_a_reason_and_other_needs_a_note(self):
        rating = self.commented()
        self.assertContains(
            self.page.get(RATINGS_PAGE), "Gives personal details"
        )  # the reasons to choose from

        self.decide_comment(rating, "reject")
        self.decide_comment(rating, "reject", reason="other")
        rating.refresh_from_db()
        self.assertEqual(rating.comment_state, "pending")

        self.decide_comment(rating, "reject", reason="other", note="Not English")
        mine = self.buyer_given()[0]
        self.assertEqual(mine["comment_not_shown_reason_text"], "Other")
        self.assertEqual(mine["comment_not_shown_note"], "Not English")

    def test_a_comment_changed_while_staff_read_it_is_refused(self):
        order_id = self.completed_pickup()
        self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", stars=3, comment="Okay"
        )
        rating = Rating.objects.get(order_id=order_id)
        seen = rating.comment_changed_at.isoformat()
        self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", stars=3, comment="Awful"
        )

        response = self.page.post(
            RATINGS_PAGE, {"rating_id": rating.pk, "seen": seen, "action": "approve"}
        )

        self.assertEqual(response.status_code, 302)
        rating.refresh_from_db()
        self.assertEqual(rating.comment_state, "pending")
        page = self.page.get(RATINGS_PAGE)
        self.assertContains(page, "The writer changed this comment")

    def test_a_decided_comment_is_decided_once(self):
        rating = self.commented()
        self.decide_comment(rating, "approve")
        self.page.post(
            RATINGS_PAGE,
            {
                "rating_id": rating.pk,
                "seen": rating.comment_changed_at.isoformat(),
                "action": "reject",
                "reason": "abusive",
            },
        )
        rating.refresh_from_db()
        self.assertEqual(rating.comment_state, "approved")


class RewritingARejectedCommentTests(ModerationTestBase):
    def rewrite(self, rating, comment, api=None):
        return (api or self.buyer_api).put(
            f"{BUYER_API}/given/{rating.pk}/comment/",
            {"comment": comment},
            format="json",
        )

    def test_a_rejected_comment_rewritten_waits_again_then_is_shown(self):
        rating = self.commented("You idiot")
        self.decide_comment(rating, "reject", reason="abusive")

        response = self.rewrite(rating, "  Came two hours late  ")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["comment"], "Came two hours late")
        self.assertEqual(response.data["comment_state"], "pending")
        self.assertIsNone(response.data["comment_not_shown_reason"])
        self.assertEqual(response.data["stars"], 2)
        self.assertEqual(queue(self.page.get("/dashboard/"), "rating_comments")[0], 1)
        self.assertIsNone(self.farmer_received()[0]["comment"])

        self.decide_comment(rating, "approve")

        self.assertEqual(self.farmer_received()[0]["comment"], "Came two hours late")

    def test_the_rewrite_is_refused_after_the_7_days_or_when_not_rejected(self):
        rating = self.commented("You idiot")
        self.assertEqual(self.rewrite(rating, "Nicer").status_code, 409)
        self.decide_comment(rating, "reject", reason="abusive")
        other_farmer = self.login("businesses", self.other_buyer)
        self.assertEqual(self.rewrite(rating, "Mine", other_farmer).status_code, 404)

        with patch("django.utils.timezone.now", return_value=rating.window_closes_at):
            late = self.rewrite(rating, "Nicer")
            self.assertFalse(self.buyer_given()[0]["can_rewrite_comment"])

        self.assertEqual(late.status_code, 409)
        rating.refresh_from_db()
        self.assertEqual(rating.comment, "You idiot")

    def test_an_empty_rewrite_removes_the_comment(self):
        rating = self.commented("You idiot")
        self.decide_comment(rating, "reject", reason="abusive")

        response = self.rewrite(rating, "")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["comment"], "")
        self.assertIsNone(response.data["comment_state"])

    def test_before_reveal_the_writer_changes_a_rejected_comment_as_usual(self):
        order_id = self.completed_pickup()
        self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", stars=2, comment="Idiot"
        )
        rating = Rating.objects.get(order_id=order_id)
        self.decide_comment(rating, "reject", reason="abusive")

        changed = self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", stars=3, comment="Slow"
        )

        self.assertEqual(changed.status_code, 200, changed.data)
        self.assertEqual(changed.data["comment_state"], "pending")
        self.assertIsNone(changed.data["comment_not_shown_reason"])


class RatingReviewTests(ModerationTestBase):
    def ask(self, rating, reason="The Buyer never came on time either.", api=None):
        return (api or self.farmer_api).post(
            f"{FARMER_API}/received/{rating.pk}/review/",
            {"reason": reason},
            format="json",
        )

    def decide_review(self, rating, action, note="", page=None):
        review = RatingReview.objects.get(rating=rating)
        with self.captureOnCommitCallbacks(execute=True):
            return (page or self.page).post(
                RATINGS_PAGE, {"review_id": review.pk, "action": action, "note": note}
            )

    def summary(self):
        return self.farmer_api.get(f"{FARMER_API}/summary/").data

    def three_ratings(self):
        """The Farmer has 5, 5 and a 2 with a comment, all revealed."""
        for stars in (5, 5):
            order_id = self.completed_pickup()
            self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=stars)
            self.rate(self.farmer_api, FARMER_API, order_id, "buyer", no_opinion=True)
        rating = self.commented("Rotten", stars=2)
        self.decide_comment(rating, "approve")
        return rating

    def test_the_person_rated_asks_once_per_rating_with_a_reason(self):
        rating = self.commented()
        self.assertTrue(self.farmer_received()[0]["can_ask_review"])

        self.assertEqual(self.ask(rating, reason=" ").status_code, 400)
        asked = self.ask(rating)

        self.assertEqual(asked.status_code, 201, asked.data)
        self.assertEqual(asked.data["review"]["state"], "asked")
        self.assertFalse(asked.data["can_ask_review"])
        again = self.ask(rating, reason="Please")
        self.assertEqual(again.status_code, 409)
        self.assertEqual(RatingReview.objects.count(), 1)
        self.assertEqual(queue(self.page.get("/dashboard/"), "rating_reviews")[0], 1)
        self.assertContains(
            self.page.get(RATINGS_PAGE), "The Buyer never came on time either."
        )

    def test_only_the_person_rated_asks_and_only_once_revealed(self):
        order_id = self.completed_pickup()
        self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=1)
        hidden = Rating.objects.get(order_id=order_id)
        self.assertEqual(self.ask(hidden).status_code, 404)
        self.rate(self.farmer_api, FARMER_API, order_id, "buyer", no_opinion=True)
        writer = self.buyer_api.post(
            f"{BUYER_API}/received/{hidden.pk}/review/", {"reason": "x"}, format="json"
        )
        self.assertEqual(writer.status_code, 404)
        no_opinion = Rating.objects.get(order_id=order_id, rater_role="farmer")
        refused = self.buyer_api.post(
            f"{BUYER_API}/received/{no_opinion.pk}/review/",
            {"reason": "x"},
            format="json",
        )
        self.assertEqual(refused.status_code, 409)
        self.assertFalse(RatingReview.objects.exists())

    def test_removing_the_stars_changes_the_average(self):
        rating = self.three_ratings()
        self.assertEqual(
            (self.summary()["average"], self.summary()["count"]), (Decimal("4.0"), 3)
        )
        self.ask(rating)

        response = self.decide_review(rating, "remove_stars")

        self.assertEqual(response.status_code, 302)
        mine = self.summary()
        self.assertEqual((mine["average"], mine["count"]), (None, 2))
        self.assertEqual([c["comment"] for c in mine["comments"]], ["Rotten"])
        seen = next(r for r in self.farmer_received() if r["rating_id"] == rating.pk)
        self.assertIsNone(seen["stars"])
        self.assertTrue(seen["stars_removed"])
        self.assertEqual(seen["review"]["state"], "removed_stars")
        note = Notification.objects.get(user=self.farmer, kind="rating.reviewed")
        self.assertIn("no longer count in your average", note.body)
        audit = AuditLog.objects.get(action_type="RATING_REMOVED_AFTER_REVIEW")
        self.assertEqual(audit.target_id, rating.pk)
        rating.refresh_from_db()
        self.assertEqual(rating.stars, 2)  # Staff still see them

    def test_removing_the_comment_or_both(self):
        rating = self.three_ratings()
        self.ask(rating)

        self.decide_review(rating, "remove_both")

        mine = self.summary()
        self.assertEqual(mine["comments"], [])
        self.assertEqual(mine["count"], 2)
        seen = next(r for r in self.farmer_received() if r["rating_id"] == rating.pk)
        self.assertIsNone(seen["comment"])
        self.assertTrue(seen["comment_removed"])
        self.assertEqual(self.buyer_given()[0]["comment_state"], "removed")

    def test_keeping_needs_a_note_the_person_who_asked_reads(self):
        rating = self.three_ratings()
        self.ask(rating)

        self.decide_review(rating, "keep")
        self.assertEqual(RatingReview.objects.get().decision, "")
        self.decide_review(rating, "keep", note="The photos show rotten tomatoes.")

        seen = next(r for r in self.farmer_received() if r["rating_id"] == rating.pk)
        self.assertEqual(seen["review"]["state"], "kept")
        self.assertEqual(seen["review"]["note"], "The photos show rotten tomatoes.")
        self.assertEqual(seen["stars"], 2)
        self.assertEqual(self.summary()["average"], Decimal("4.0"))
        self.assertTrue(
            AuditLog.objects.filter(action_type="RATING_KEPT_AFTER_REVIEW").exists()
        )
        # Decided once.
        self.decide_review(rating, "remove_stars")
        self.assertEqual(RatingReview.objects.get().decision, "kept")
        self.assertEqual(self.summary()["count"], 3)

    def test_staff_see_removed_stars_on_the_account_page(self):
        rating = self.three_ratings()
        self.ask(rating)
        self.decide_review(rating, "remove_stars")
        records = Client()
        records.force_login(
            staff_user("records_clerk", "farmers.manage_dashboard_records")
        )

        page = records.get(f"/dashboard/farmers/{self.farmer.pk}/")

        self.assertContains(page, "2 stars")
        self.assertContains(page, "Stars removed after a Rating Review")


class ModerationPermissionTests(ModerationTestBase):
    def test_only_staff_who_may_moderate_ratings_open_the_page_or_decide(self):
        rating = self.commented()
        clerk = Client()
        clerk.force_login(
            staff_user(
                "strike_clerk", "businesses.review_strikes", "businesses.manage_orders"
            )
        )

        self.assertEqual(clerk.get(RATINGS_PAGE).status_code, 403)
        self.assertEqual(
            self.decide_comment(rating, "approve", page=clerk).status_code, 403
        )
        self.assertIsNone(queue(clerk.get("/dashboard/"), "rating_comments"))
        self.assertNotContains(
            clerk.get("/dashboard/"), 'data-menu-key="rating_moderation"'
        )
        rating.refresh_from_db()
        self.assertEqual(rating.comment_state, "pending")

        home = self.page.get("/dashboard/")
        self.assertEqual(
            queue(home, "rating_comments"), (1, RATINGS_PAGE + "#comments")
        )
        self.assertContains(home, 'data-menu-key="rating_moderation"')

    def test_the_permission_is_in_no_group(self):
        from django.contrib.auth.models import Group

        self.assertFalse(
            Group.objects.exclude(name__endswith=" group")
            .filter(permissions__codename="moderate_ratings")
            .exists()
        )


class LowAverageTests(ModerationTestBase):
    def rated_farmer(self, *stars):
        for count in stars:
            order_id = self.completed_pickup()
            self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=count)
            self.rate(self.farmer_api, FARMER_API, order_id, "buyer", no_opinion=True)

    def test_an_average_below_2_5_across_5_ratings_is_listed_for_information(self):
        self.rated_farmer(1, 2, 3, 2)
        self.assertEqual(queue(self.page.get("/dashboard/"), "low_averages")[0], 0)

        self.rated_farmer(3)  # 11 / 5 = 2.2

        home = self.page.get("/dashboard/")
        self.assertEqual(
            queue(home, "low_averages"), (1, RATINGS_PAGE + "#low-averages")
        )
        page = self.page.get(RATINGS_PAGE)
        self.assertContains(page, "<td>2.2</td>", html=True)
        # Information only: the Farmer can still sell.
        listing = self.buyer_api.get("/api/businesses/v3/listings/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(len(listing.data), 1)

    def test_an_average_of_2_5_is_not_low(self):
        self.rated_farmer(1, 2, 3, 3, 3, 3)  # 15 / 6 = 2.5
        self.assertEqual(queue(self.page.get("/dashboard/"), "low_averages")[0], 0)
