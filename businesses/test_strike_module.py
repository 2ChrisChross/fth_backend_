"""Architecture ticket 07: one Strike module gives, counts, removes and
reviews Strikes for a Buyer and a Mover alike (see GLOSSARY.md: Strike,
Strike Review; decisions Q38-Q40)."""

import os
from datetime import timedelta
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from businesses import strikes
from businesses.models import BuyerStrike, StrikeReview
from businesses.order_core import OrderFlowError
from businesses.strikes import BUYER, MOVER
from movers.models import Strike
from movers.test_trips_v3 import TripsV3TestBase
from shared.models import AuditLog, Notification

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class StrikeModuleTests(TripsV3TestBase):
    def setUp(self):
        super().setUp()
        self.staff = get_user_model().objects.create_superuser(
            username="strike_module_staff", password="LocalStaff!482"
        )

    def terms(self):
        from businesses.models import OrderTerms

        return OrderTerms.objects.get(order_id=self.accepted_order())

    def give(self, party):
        """One Strike against the party's person, and that person."""
        terms = self.terms()
        if party is BUYER:
            return strikes.strike_buyer(terms, BuyerStrike.Reason.LATE_PAYMENT), (
                self.buyer
            )
        return (
            strikes.strike_mover(
                self.haul, terms.order_id, Strike.Reason.NO_SHOW, "Never came"
            ),
            self.haul,
        )

    def test_a_buyer_gets_one_strike_per_order_and_reason(self):
        terms = self.terms()
        first = strikes.strike_buyer(terms, BuyerStrike.Reason.LATE_PAYMENT)
        again = strikes.strike_buyer(terms, BuyerStrike.Reason.LATE_PAYMENT)
        self.assertEqual(first.pk, again.pk)
        self.assertEqual(strikes.count_for(BUYER, self.buyer), 1)

    def test_a_mover_strike_is_recorded_for_the_order(self):
        strike, mover = self.give(MOVER)
        self.assertEqual(
            (strike.mover, strike.reason, strike.note, strike.recorded_by),
            (mover, "no_show", "Never came", None),
        )
        self.assertIs(strikes.party_of(strike), MOVER)
        self.assertEqual(strikes.count_for(MOVER, self.haul), 1)
        self.assertEqual(strikes.count_for(MOVER, self.rival), 0)

    def test_a_removed_strike_stops_counting_for_either_party(self):
        for party in (BUYER, MOVER):
            with self.subTest(party=party.key):
                strike, who = self.give(party)
                kept, _ = self.give(party)
                self.assertEqual(strikes.count_for(party, who), 2)

                strikes.remove(strike, self.staff)

                self.assertEqual(strikes.count_for(party, who), 1)
                rows = list(strikes.struck_people(party))
                self.assertEqual(
                    [(row["who_id"], row["strike_count"]) for row in rows],
                    [(who.pk, 1)],
                )
                # Staff still see it in the history, marked removed.
                shown = strikes.standing(party, who)
                self.assertEqual(shown["count"], 1)
                self.assertEqual(
                    {item["strike_id"]: item["removed"] for item in shown["strikes"]},
                    {strike.pk: True, kept.pk: False},
                )
                strike.refresh_from_db()
                self.assertEqual(strike.removed_by, self.staff)

    def test_each_mover_strike_says_what_to_do_now(self):
        self.assertEqual(
            strikes.next_step(Strike.Reason.LATE_RELEASE),
            "If you can't carry a Delivery, give it back at least 24 hours "
            "before the Pickup Date. That leaves time for another Mover to "
            "choose it.",
        )
        self.assertEqual(
            strikes.next_step(Strike.Reason.NO_SHOW),
            "Collect each Delivery you choose at the Farm on its Pickup Date. "
            "If you can't, give it back at least 24 hours before so another "
            "Mover can choose it.",
        )

    def test_either_party_asks_once_within_30_days(self):
        for party in (BUYER, MOVER):
            with self.subTest(party=party.key):
                strike, who = self.give(party)
                self.assertIs(strikes.can_ask_review(strike), True)

                asked = strikes.ask_for_review(party, who, strike.pk, " Not me. ")

                review = StrikeReview.objects.get(pk=asked.review.pk)
                self.assertEqual(review.struck, strike)
                self.assertEqual(review.party_label, party.label)
                self.assertEqual(review.reason, "Not me.")
                self.assertIn(review, strikes.open_reviews())
                with self.assertRaisesMessage(
                    OrderFlowError, "You already asked for a review of this Strike."
                ):
                    strikes.ask_for_review(party, who, strike.pk, "Again")

                late, _ = self.give(party)
                party.model.objects.filter(pk=late.pk).update(
                    created_at=timezone.now() - timedelta(days=30, minutes=1)
                )
                with self.assertRaises(OrderFlowError) as refused:
                    strikes.ask_for_review(party, who, late.pk, "Too late")
                self.assertEqual(refused.exception.status_code, 409)

    def test_nobody_asks_about_someone_elses_strike(self):
        mover_strike, _ = self.give(MOVER)
        buyer_strike, _ = self.give(BUYER)
        for party, who, strike in (
            (MOVER, self.rival, mover_strike),
            (BUYER, self.other_buyer, buyer_strike),
        ):
            with self.subTest(party=party.key):
                with self.assertRaises(OrderFlowError) as refused:
                    strikes.ask_for_review(party, who, strike.pk, "Not mine")
                self.assertEqual(refused.exception.status_code, 404)
        self.assertFalse(StrikeReview.objects.exists())

    def test_staff_remove_a_mover_strike_and_the_mover_is_told(self):
        strike, mover = self.give(MOVER)
        strikes.ask_for_review(MOVER, mover, strike.pk, "The Farm was closed.")
        review = StrikeReview.objects.get(mover_strike=strike)

        with self.captureOnCommitCallbacks(execute=True):
            strikes.decide_review(review.pk, self.staff, "remove", "Sorry.")

        self.assertEqual(strikes.count_for(MOVER, mover), 0)
        strike.refresh_from_db()
        self.assertIsNotNone(strike.removed_at)
        note = Notification.objects.get(user=mover.user, kind="strike.reviewed")
        self.assertEqual(note.title, "Strike removed after review")
        self.assertEqual(
            note.body,
            f"Farm to Home looked again at the Strike on Order #{strike.order_id} "
            "(Did not show up at the Farm) and removed it. It no longer counts "
            "against you. Staff wrote: Sorry.",
        )
        self.assertEqual(
            note.data, {"strike_id": strike.pk, "order_id": strike.order_id}
        )
        log = AuditLog.objects.get(action_type="MOVER_STRIKE_REMOVED_AFTER_REVIEW")
        self.assertEqual(
            (log.staff_user, log.user_id, log.target_table, log.target_id),
            (self.staff, mover.user_id, "STRIKES", strike.pk),
        )

    def test_staff_keep_a_mover_strike_only_with_a_reply(self):
        strike, mover = self.give(MOVER)
        strikes.ask_for_review(MOVER, mover, strike.pk, "The Farm was closed.")
        review = StrikeReview.objects.get(mover_strike=strike)

        with self.assertRaisesMessage(
            OrderFlowError, "Write the Mover a reply saying why the Strike stays."
        ):
            strikes.decide_review(review.pk, self.staff, "keep")
        strikes.decide_review(review.pk, self.staff, "keep", "The Farm was open.")

        self.assertEqual(strikes.count_for(MOVER, mover), 1)
        note = Notification.objects.get(user=mover.user, kind="strike.reviewed")
        self.assertEqual(note.title, "Strike kept after review")
        self.assertTrue(
            note.body.endswith(
                "Staff wrote: The Farm was open. "
                + strikes.next_step(Strike.Reason.NO_SHOW)
            ),
            note.body,
        )
        self.assertTrue(
            AuditLog.objects.filter(
                action_type="MOVER_STRIKE_KEPT_AFTER_REVIEW", target_id=strike.pk
            ).exists()
        )

    def test_a_review_points_at_exactly_one_strike(self):
        mover_strike, _ = self.give(MOVER)
        buyer_strike, _ = self.give(BUYER)
        for fields in ({}, {"strike": buyer_strike, "mover_strike": mover_strike}):
            with self.subTest(fields=sorted(fields)):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    StrikeReview.objects.create(reason="x", **fields)

    def test_staff_read_both_parties_strikes_on_an_order(self):
        terms = self.terms()
        buyer_strike = strikes.strike_buyer(terms, BuyerStrike.Reason.LATE_PAYMENT)
        mover_strike = strikes.strike_mover(
            self.haul, terms.order_id, Strike.Reason.LATE_RELEASE
        )
        self.assertEqual(list(strikes.on_order(BUYER, terms.order_id)), [buyer_strike])
        self.assertEqual(list(strikes.on_order(MOVER, terms.order_id)), [mover_strike])
        self.assertEqual(
            strikes.order_ids(MOVER, [mover_strike.pk]),
            {mover_strike.pk: terms.order_id},
        )
