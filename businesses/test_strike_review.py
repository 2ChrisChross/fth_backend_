"""UI refresh ticket 20: a Buyer sees why each Strike was given and what to
do next, and may ask for one Strike Review per Strike within 30 days (see
GLOSSARY.md: Strike, Strike Review). Staff remove the Strike or keep it with
a reply; the Buyer is told either way."""

import os
from datetime import timedelta
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, override_settings
from django.utils import timezone

from businesses.cancellation import cancel
from businesses.models import BulkBuyer, BuyerStrike, OrderTerms, StrikeReview
from businesses.payment_window import flag_overdue_payments
from businesses.strike_review import next_step
from businesses.strikes import strike_buyer
from businesses.test_orders_v3 import OrderFlowTestBase
from dashboard.test_needs_attention import queue, staff_user
from shared.models import AuditLog, EmailAddress, Notification

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
STANDING = "/api/businesses/strikes/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class StrikeNextStepTests(OrderFlowTestBase):
    def order(self):
        response = self.propose()
        self.assertEqual(response.status_code, 201, response.data)
        return OrderTerms.objects.get(order_id=response.data["order_id"])

    @override_settings(CONTACT_PHONE="+63 900 000 0000", CONTACT_EMAIL="help@fth.ph")
    def test_each_strike_says_what_to_do_now(self):
        Reason = BuyerStrike.Reason
        for reason in (
            Reason.LATE_WITHDRAWAL,
            Reason.LATE_PAYMENT,
            Reason.UNCOLLECTED_PICKUP,
            Reason.STAFF_CANCELLATION,
        ):
            strike_buyer(self.order(), reason, note="Asked twice")

        steps = {
            strike["reason"]: strike["next_step"]
            for strike in self.buyer_api.get(STANDING).data["strikes"]
        }

        self.assertEqual(
            steps,
            {
                "late_withdrawal": (
                    "If your plans change, withdraw at least 24 hours before the "
                    "Pickup Date. That leaves the Farmer time to sell the produce "
                    "to someone else."
                ),
                "late_payment": (
                    "Pay within 24 hours of the Payment request on your next "
                    "Orders. The Farmer and the Mover are paid only once you pay."
                ),
                "uncollected_pickup": (
                    "Collect Buyer Pickups within 3 days of the Pickup Date. If "
                    "you can't make it, withdraw at least 24 hours before the "
                    "Pickup Date so the produce isn't wasted."
                ),
                "staff_cancellation": (
                    "Staff's note says why the Order was cancelled. If anything "
                    "is unclear, contact Farm to Home: call +63 900 000 0000 or "
                    "email help@fth.ph."
                ),
            },
        )

    @override_settings(CONTACT_PHONE="+63 900 000 0000", CONTACT_EMAIL="")
    def test_an_unpaid_block_says_to_contact_farm_to_home(self):
        terms = self.order()
        terms.status = OrderTerms.Status.UNPAID
        terms.save(update_fields=["status"])

        block = self.buyer_api.get(STANDING).data["unpaid_blocks"][0]

        self.assertEqual(
            block["next_step"],
            "Contact Farm to Home to settle it: call +63 900 000 0000.",
        )

    def test_the_strike_notification_says_what_to_do_and_offers_a_review(self):
        cancelled = self.order()
        cancel(cancelled.order_id, "farmer", "Buyer stopped answering", strike=True)
        overdue = self.order()
        OrderTerms.objects.filter(pk=overdue.pk).update(
            status=OrderTerms.Status.PICKED_UP,
            fulfilment=OrderTerms.Fulfilment.BUYER_PICKUP,
            payment_requested_at=timezone.now() - timedelta(hours=25),
        )
        flag_overdue_payments()

        bodies = {
            note.data["order_id"]: note.body
            for note in Notification.objects.filter(user=self.buyer).exclude(
                kind="order.proposed"
            )
        }

        offer = (
            " Think it was a mistake? Ask for a review on your Profile within 30 days."
        )
        self.assertTrue(
            bodies[cancelled.order_id].endswith(
                next_step(BuyerStrike.Reason.STAFF_CANCELLATION) + offer
            ),
            bodies[cancelled.order_id],
        )
        self.assertTrue(
            bodies[overdue.order_id].endswith(
                "Pay within 24 hours of the Payment request on your next Orders. "
                "The Farmer and the Mover are paid only once you pay." + offer
            ),
            bodies[overdue.order_id],
        )


def review_url(strike_id):
    return f"{STANDING}{strike_id}/review/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class AskForStrikeReviewTests(OrderFlowTestBase):
    def strike(self, reason=BuyerStrike.Reason.LATE_PAYMENT):
        response = self.propose()
        self.assertEqual(response.status_code, 201, response.data)
        terms = OrderTerms.objects.get(order_id=response.data["order_id"])
        return strike_buyer(terms, reason)

    def mine(self, strike):
        return next(
            item
            for item in self.buyer_api.get(STANDING).data["strikes"]
            if item["strike_id"] == strike.pk
        )

    def test_a_new_strike_can_be_reviewed_for_30_days(self):
        strike = self.strike()

        shown = self.mine(strike)

        self.assertIsNone(shown["review"])
        self.assertIs(shown["can_ask_review"], True)
        self.assertEqual(shown["review_until"], strike.created_at + timedelta(days=30))

    def test_the_buyer_asks_for_a_review_with_a_reason(self):
        strike = self.strike()

        response = self.buyer_api.post(
            review_url(strike.pk),
            {"reason": "  I paid on time; GCash was down.  "},
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        shown = self.mine(strike)
        self.assertEqual(shown["review"]["state"], "asked")
        self.assertEqual(shown["review"]["reason"], "I paid on time; GCash was down.")
        self.assertIsNotNone(shown["review"]["asked_at"])
        self.assertIs(shown["can_ask_review"], False)
        # Asking changes nothing yet: the Strike still counts.
        self.assertEqual(self.buyer_api.get(STANDING).data["count"], 1)

    def ask(self, strike, reason="It was a mistake."):
        return self.buyer_api.post(
            review_url(strike.pk), {"reason": reason}, format="json"
        )

    def test_a_strike_is_reviewed_once(self):
        strike = self.strike()
        self.assertEqual(self.ask(strike).status_code, 201)

        again = self.ask(strike, "Please look again.")

        self.assertEqual(again.status_code, 409)
        self.assertEqual(
            again.data["detail"], "You already asked for a review of this Strike."
        )
        self.assertEqual(self.mine(strike)["review"]["reason"], "It was a mistake.")

    def test_a_review_is_refused_after_30_days(self):
        strike = self.strike()
        BuyerStrike.objects.filter(pk=strike.pk).update(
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
        self.assertIsNone(self.mine(strike)["review"])

    def test_a_buyer_cannot_ask_about_another_buyers_strike(self):
        strike = self.strike()
        other = self.login("businesses", self.other_buyer)

        response = other.post(
            review_url(strike.pk), {"reason": "Not mine"}, format="json"
        )

        self.assertEqual(response.status_code, 404)
        self.assertIsNone(self.mine(strike)["review"])
        self.assertEqual(self.farmer_api.post(review_url(strike.pk)).status_code, 401)

    def test_the_reason_is_required_and_short(self):
        strike = self.strike()

        blank = self.ask(strike, "   ")
        long = self.ask(strike, "x" * 501)

        self.assertEqual(blank.status_code, 400)
        self.assertEqual(
            blank.data["reason"],
            ["Tell Staff why you think this Strike was a mistake."],
        )
        self.assertEqual(long.status_code, 400)
        self.assertEqual(long.data["reason"], ["Keep the reason to 500 characters."])
        self.assertEqual(self.ask(strike, "x" * 500).status_code, 201)


REVIEWS = "/dashboard/strike-reviews/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class StaffDecideStrikeReviewTests(OrderFlowTestBase):
    def setUp(self):
        super().setUp()
        response = self.propose()
        self.assertEqual(response.status_code, 201, response.data)
        self.terms = OrderTerms.objects.get(order_id=response.data["order_id"])
        self.strike = strike_buyer(self.terms, BuyerStrike.Reason.LATE_PAYMENT)
        asked = self.buyer_api.post(
            review_url(self.strike.pk),
            {"reason": "GCash was down all day."},
            format="json",
        )
        self.assertEqual(asked.status_code, 201, asked.data)
        self.review = StrikeReview.objects.get(strike=self.strike)
        EmailAddress.objects.create(user=self.buyer, email_address="buyer@example.org")
        self.staff = get_user_model().objects.create_superuser(
            username="strike_desk", password="LocalStaff!482"
        )
        self.page = Client()
        self.page.force_login(self.staff)

    def decide(self, action, reply="", page=None):
        with self.captureOnCommitCallbacks(execute=True):
            return (page or self.page).post(
                REVIEWS,
                {"review_id": self.review.pk, "action": action, "reply": reply},
                follow=True,
            )

    def standing(self):
        return self.buyer_api.get(STANDING).data

    def test_an_open_review_waits_on_needs_attention_and_its_page(self):
        home = self.page.get("/dashboard/")
        self.assertEqual(queue(home, "strike_reviews"), (1, REVIEWS))

        page = self.page.get(REVIEWS)

        self.assertContains(page, "GCash was down all day.")
        self.assertContains(page, "Did not pay within 24 hours of the Payment request")
        self.assertContains(page, f"Order #{self.terms.order_id}")
        self.assertContains(page, "V3 Buyer")

    def test_staff_remove_the_strike_and_it_stops_counting(self):
        page = self.decide("remove", "Our GCash outage; sorry.")

        self.assertContains(page, "removed: it no longer counts against the Buyer")
        data = self.standing()
        self.assertEqual(data["count"], 0)
        strike = data["strikes"][0]
        self.assertIs(strike["removed"], True)
        self.assertEqual(strike["review"]["state"], "removed")
        self.assertEqual(strike["review"]["reply"], "Our GCash outage; sorry.")
        self.assertEqual(queue(self.page.get("/dashboard/"), "strike_reviews")[0], 0)
        # The Buyer's record that Farmers see no longer counts it.
        detail = self.farmer_api.get(f"/api/farmers/v3/orders/{self.terms.order_id}/")
        self.assertEqual(detail.data["buyer_record"]["strikes"], 0)
        # Told in the app and by email.
        note = Notification.objects.get(user=self.buyer, kind="strike.reviewed")
        self.assertEqual(note.title, "Strike removed after review")
        self.assertEqual(
            note.body,
            f"Farm to Home looked again at the Strike on Order "
            f"#{self.terms.order_id} (Did not pay within 24 hours of the Payment "
            "request) and removed it. It no longer counts against you. Staff "
            "wrote: Our GCash outage; sorry.",
        )
        self.assertEqual(mail.outbox[-1].to, ["buyer@example.org"])
        # Audited, with who decided.
        log = AuditLog.objects.get(action_type="BUYER_STRIKE_REMOVED_AFTER_REVIEW")
        self.assertEqual(
            (log.staff_user, log.user_id, log.target_table, log.target_id),
            (self.staff, self.buyer.pk, "BUYER_STRIKES", self.strike.pk),
        )
        audit = self.page.get("/dashboard/audit-logs/")
        self.assertContains(audit, "Strike removed after review")
        self.assertContains(audit, f"Strike on Order #{self.terms.order_id}")

    def test_staff_keep_the_strike_with_a_reply_the_buyer_reads(self):
        refused = self.decide("keep")
        self.assertContains(refused, "Write the Buyer a reply")
        self.assertEqual(self.standing()["strikes"][0]["review"]["state"], "asked")

        self.decide("keep", "The Payment request was sent on time.")

        data = self.standing()
        self.assertEqual(data["count"], 1)
        self.assertEqual(
            data["strikes"][0]["review"],
            {
                **data["strikes"][0]["review"],
                "state": "kept",
                "reply": "The Payment request was sent on time.",
            },
        )
        note = Notification.objects.get(user=self.buyer, kind="strike.reviewed")
        self.assertEqual(note.title, "Strike kept after review")
        self.assertIn("Staff wrote: The Payment request was sent on time.", note.body)
        self.assertTrue(
            AuditLog.objects.filter(
                action_type="BUYER_STRIKE_KEPT_AFTER_REVIEW",
                target_id=self.strike.pk,
            ).exists()
        )

    def test_a_review_is_decided_once(self):
        self.decide("keep", "Kept.")

        again = self.decide("remove")

        self.assertContains(again, "This review was already decided.")
        self.assertEqual(self.standing()["count"], 1)

    def test_only_staff_who_may_review_strikes_decide(self):
        clerk = staff_user("order_clerk", "businesses.manage_orders")
        page = Client()
        page.force_login(clerk)
        self.assertEqual(page.get(REVIEWS).status_code, 403)
        self.assertIsNone(queue(page.get("/dashboard/"), "strike_reviews"))
        self.assertEqual(self.decide("remove", page=page).status_code, 403)
        self.assertEqual(self.standing()["count"], 1)

        reviewer = staff_user("strike_reviewer", "businesses.review_strikes")
        page.force_login(reviewer)
        self.assertEqual(queue(page.get("/dashboard/"), "strike_reviews")[0], 1)
        self.decide("remove", page=page)
        self.assertEqual(self.standing()["count"], 0)

    def test_the_buyers_staff_page_shows_the_review_beside_the_strike(self):
        business = BulkBuyer.objects.get(user=self.buyer)
        url = f"/dashboard/businesses/{business.pk}/"

        page = self.page.get(url)

        self.assertContains(page, "Review asked")
        self.assertContains(page, "GCash was down all day.")
        self.assertContains(page, f'<input type="hidden" name="next" value="{url}">')
        # Staff who may not decide see the review but no form.
        clerk = Client()
        clerk.force_login(
            staff_user("records_clerk", "farmers.manage_dashboard_records")
        )
        seen = clerk.get(url)
        self.assertContains(seen, "GCash was down all day.")
        self.assertNotContains(seen, 'name="review_id"')
        with self.captureOnCommitCallbacks(execute=True):
            back = self.page.post(
                REVIEWS,
                {"review_id": self.review.pk, "action": "remove", "next": url},
            )
        self.assertRedirects(back, url, fetch_redirect_response=False)
        page = self.page.get(url)
        self.assertContains(page, "<dt>Strikes</dt><dd>0</dd>", html=True)
        self.assertContains(page, "Removed after review")
        self.assertContains(page, "strike_desk")
