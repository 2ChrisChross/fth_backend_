"""Capstone ticket 41: SMS-only Farmers rate and skip by text.

``RATE <order> <stars>`` rates the Buyer, ``RATE <order> MOVER <stars>`` the
Mover; ``SKIP <order>`` and ``SKIP ALL`` answer "No opinion". Each is
confirmed with a Confirmation Code, and the code's text for a skip is the
"Are you sure?" step. While the Farmer has Ratings Due (ticket 40), the
commands that start new business (LIST, STOCK, PRICE) get the rate prompt
instead of their usual reply, and every other command runs as usual.
"""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.db.models import F
from django.test import override_settings

from businesses.models import OrderTerms, Rating
from businesses.test_ratings_due import RatingsDueTestBase
from farmers.models import CropType, MarketplaceListing
from farmers.test_crop_types import without_seeded_crop_types
from farmers.test_sms_orders import code_in
from shared import fake_sms
from shared.models import Notification, PhoneNumber, SmsConfirmation, SmsSetting
from shared.test_sms_inbound import FARMER_PHONE, TOKEN, InboundSmsTestBase

OTHER_PHONE = "+639173330083"
ASK = "Ratings help everyone on Farm to Home and we really appreciate them."


@override_settings(SMS_PROVIDER="fake", SMS_INBOUND_TOKEN=TOKEN)
class SmsRatingsTestBase(RatingsDueTestBase, InboundSmsTestBase):
    def confirm(self, body):
        asked = self.reply(FARMER_PHONE, body)
        self.assertIn("Reply YES", asked)
        return asked, self.reply(FARMER_PHONE, f"YES {code_in(asked)}")

    def farmer_rating(self, order_id, rated):
        return Rating.objects.filter(
            order_id=order_id, rater_role="farmer", rated_role=rated
        ).first()


class RateByTextTests(SmsRatingsTestBase):
    def test_rate_round_trip_rates_the_buyer(self):
        order_id = self.completed_pickup()

        asked = self.reply(FARMER_PHONE, f"RATE {order_id} 4")

        self.assertIn(f"Order {order_id}", asked)
        self.assertIn("4 of 5 stars", asked)
        self.assertIsNone(self.farmer_rating(order_id, "buyer"))  # not before YES
        done = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")
        self.assertIn(f"Order {order_id} 4 of 5 stars", done)
        rating = self.farmer_rating(order_id, "buyer")
        self.assertEqual(rating.stars, 4)
        self.assertEqual(rating.comment, "")

    def test_mover_rates_the_mover_and_each_reply_names_who_is_left(self):
        order_id = self.completed_by_mover()

        asked, done = self.confirm(f"fth rate #{order_id} 3")
        self.assertIn("the Buyer", asked)
        self.assertIn(f"Now the Mover: reply RATE {order_id} MOVER 5", done)
        asked, done = self.confirm(f"RATE {order_id} mover 5")

        self.assertIn("Haul Co, the Mover", asked)
        self.assertIn(f"You gave the Mover on Order {order_id} 5 of 5 stars", done)
        self.assertNotIn("Now the", done)
        self.assertEqual(self.farmer_rating(order_id, "buyer").stars, 3)
        self.assertEqual(self.farmer_rating(order_id, "mover").stars, 5)

    def test_rating_the_mover_first_then_points_to_the_buyer(self):
        order_id = self.completed_by_mover()
        _, done = self.confirm(f"RATE {order_id} MOVER 2")
        self.assertIn(f"Now the Buyer: reply RATE {order_id} 5", done)

    def test_refused_with_no_code_when_it_cannot_be_rated(self):
        pickup = self.completed_pickup()
        accepted = self.accepted_order(delivery_choice="buyer_pickup")
        closed = self.completed_pickup()
        cases = {
            f"RATE {pickup} MOVER 5": f"No Mover carried Order {pickup}",
            f"RATE {accepted} 5": f"Order {accepted} can be rated once it is",
            "RATE 99999 5": "no Order 99999",
            f"RATE {pickup} 6": "Send RATE <Order no.> <1-5 stars>",
            f"RATE {pickup}": "Send RATE <Order no.> <1-5 stars>",
        }
        for body, expected in cases.items():
            with self.subTest(body=body):
                self.assertIn(expected, self.reply(FARMER_PHONE, body))
        self.on_day(closed, 8)
        text = self.reply(FARMER_PHONE, f"RATE {closed} 5")
        self.assertIn(f"The 7 days to rate Order {closed} have ended", text)
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_a_revealed_rating_is_fixed_and_a_hidden_one_can_change(self):
        order_id = self.completed_pickup()
        self.confirm(f"RATE {order_id} 2")
        self.confirm(f"RATE {order_id} 4")  # still hidden: changed
        self.assertEqual(self.farmer_rating(order_id, "buyer").stars, 4)
        self.rate(
            self.buyer_api, "/api/businesses/ratings", order_id, "farmer", stars=5
        )

        text = self.reply(FARMER_PHONE, f"RATE {order_id} 1")

        self.assertIn(f"Buyer on Order {order_id} is revealed now", text)
        self.assertEqual(self.farmer_rating(order_id, "buyer").stars, 4)

    def test_a_skip_is_final_so_rate_is_refused_without_a_code(self):
        # Owner decision R19 (2026-12-20): skipping is final for that Order.
        order_id = self.completed_pickup()
        self.confirm(f"SKIP {order_id}")
        codes = SmsConfirmation.objects.count()

        text = self.reply(FARMER_PHONE, f"RATE {order_id} 5")

        self.assertIn(f"skipped the Buyer on Order {order_id}", text)
        self.assertEqual(SmsConfirmation.objects.count(), codes)
        self.assertIsNone(self.farmer_rating(order_id, "buyer").stars)

    def test_the_rules_are_checked_again_at_yes(self):
        order_id = self.completed_pickup()
        self.on_day(order_id, 7, hour=23, minute=55)
        asked = self.reply(FARMER_PHONE, f"RATE {order_id} 2")
        self.on_day(order_id, 8, hour=0, minute=1)  # the 7 days end
        text = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")
        self.assertIn("Not done", text)
        self.assertIsNone(self.farmer_rating(order_id, "buyer"))

    def test_another_farmers_order_is_not_found(self):
        order_id = self.completed_pickup()
        PhoneNumber.objects.create(
            user=self.other_farmer, mobile_number=OTHER_PHONE, is_verified=1
        )
        self.assertIn(
            f"no Order {order_id}", self.reply(OTHER_PHONE, f"RATE {order_id} 5")
        )
        self.assertIn(
            f"no Order {order_id}", self.reply(OTHER_PHONE, f"SKIP {order_id}")
        )
        self.assertFalse(SmsConfirmation.objects.exists())


class SkipByTextTests(SmsRatingsTestBase):
    def test_skip_asks_are_you_sure_then_answers_no_opinion_for_everyone_left(self):
        order_id = self.completed_by_mover()
        self.confirm(f"RATE {order_id} MOVER 4")

        asked = self.reply(FARMER_PHONE, f"SKIP {order_id}")

        self.assertIn(ASK, asked)
        self.assertIn(f"to skip Order {order_id} anyway", asked)
        self.assertIsNone(self.farmer_rating(order_id, "buyer"))  # not before YES
        done = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")
        self.assertIn(f"Order {order_id} skipped", done)
        skipped = self.farmer_rating(order_id, "buyer")
        self.assertIsNone(skipped.stars)
        self.assertEqual(self.farmer_rating(order_id, "mover").stars, 4)
        text = self.reply(FARMER_PHONE, f"SKIP {order_id}")
        self.assertIn(f"answered everyone on Order {order_id}", text)

    def test_skip_all_skips_every_order_with_ratings_due_and_no_other(self):
        older, newer = self.completed_pickup(), self.completed_pickup()
        recent = self.completed_pickup()  # completed today: not due yet
        OrderTerms.objects.filter(order_id__in=[older, newer]).update(
            completed_at=F("completed_at") - timedelta(days=3)
        )

        asked = self.reply(FARMER_PHONE, "skip all")

        self.assertIn(ASK, asked)
        self.assertIn("to skip all 2 Orders anyway", asked)
        done = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")
        self.assertIn("2 Order(s) skipped", done)
        self.assertIsNotNone(self.farmer_rating(older, "buyer"))
        self.assertIsNotNone(self.farmer_rating(newer, "buyer"))
        self.assertIsNone(self.farmer_rating(recent, "buyer"))

    def test_skip_all_with_nothing_due_needs_no_code(self):
        self.completed_pickup()  # owed, but not due before day 3
        text = self.reply(FARMER_PHONE, "SKIP ALL")
        self.assertIn("no Orders waiting for a Rating", text)
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_skip_is_refused_once_the_7_days_end_or_before_completion(self):
        closed = self.completed_pickup()
        accepted = self.accepted_order(delivery_choice="buyer_pickup")
        self.assertIn("can be rated once", self.reply(FARMER_PHONE, f"SKIP {accepted}"))
        self.on_day(closed, 8)
        self.assertIn("have ended", self.reply(FARMER_PHONE, f"SKIP {closed}"))
        self.assertIn("Send SKIP <Order no.>", self.reply(FARMER_PHONE, "SKIP"))
        self.assertFalse(SmsConfirmation.objects.exists())


class RatingsDueByTextTests(SmsRatingsTestBase):
    """While Ratings Due, LIST, STOCK and PRICE get the rate prompt; every
    other command runs as usual."""

    def test_a_new_commitment_gets_the_rate_prompt_and_nothing_else_changes(self):
        done = self.completed_pickup()
        self.on_day(done, 3)
        listing = self.listing.pk
        for body in (
            "LIST tomato 100 45",
            f"STOCK {listing} 80",
            f"PRICE {listing} 52",
        ):
            with self.subTest(body=body):
                text = self.reply(FARMER_PHONE, body)
                self.assertIn(f"Please rate Order {done} first", text)
                self.assertIn(f"RATE {done} 5 (1-5 stars) or SKIP {done}", text)
        self.assertFalse(SmsConfirmation.objects.exists())

        # Once skipped, the same command asks for its code as usual.
        self.confirm(f"SKIP {done}")
        self.assertIn("Reply YES", self.reply(FARMER_PHONE, f"STOCK {listing} 80"))

    def test_every_other_command_runs_as_usual_including_yes_for_an_order(self):
        done = self.completed_pickup()
        proposed = self.propose(delivery_choice="buyer_pickup").data["order_id"]
        self.on_day(done, 3)
        listing = self.listing.pk

        self.assertIn(f"{proposed} V3 tomato", self.reply(FARMER_PHONE, "ORDERS"))
        self.assertIn("Listing", self.reply(FARMER_PHONE, f"SUGGEST {listing}"))
        self.assertIn("RATE SKIP", self.reply(FARMER_PHONE, "HELP"))
        _, logged = self.confirm(f"EXP {listing} 350 fertilizer")
        self.assertIn("Logged P350.00", logged)
        _, accepted = self.confirm(f"ACCEPT {proposed} {self.accept_date(4)}")
        self.assertIn(f"Order {proposed} accepted", accepted)
        _, picked = self.confirm(f"PICKED {proposed}")
        self.assertIn(f"Order {proposed} collected", picked)

    def test_a_code_asked_before_day_3_meets_the_prompt_at_yes(self):
        done = self.completed_pickup()
        self.on_day(done, 2, hour=23, minute=55)
        asked = self.reply(FARMER_PHONE, f"PRICE {self.listing.pk} 52")
        self.on_day(done, 3, hour=0, minute=1)

        text = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")

        self.assertIn(f"Please rate Order {done} first", text)
        self.listing.refresh_from_db()
        self.assertEqual(str(self.listing.listing_price_per_kg), "40.00")

    def test_every_listing_code_asked_before_day_3_meets_the_prompt_at_yes(self):
        # Architecture ticket 02: the Listing operations ask the New
        # Commitment gate themselves; the SMS adapter renders its refusal.
        # A crop type that can be listed, by its own name (tickets 05, 44).
        CropType.objects.filter(pk=self.crop.crop_type_id).update(category="vegetable")
        without_seeded_crop_types()
        done = self.completed_pickup()
        self.on_day(done, 2, hour=23, minute=55)
        listing = self.listing.pk
        codes = {
            body: code_in(self.reply(FARMER_PHONE, body))
            for body in ("LIST v3 tomato 100 45", f"STOCK {listing} 80")
        }
        listings_before = MarketplaceListing.objects.count()
        stock_before = self.stock()
        self.on_day(done, 3, hour=0, minute=1)

        for body, code in codes.items():
            with self.subTest(body=body):
                text = self.reply(FARMER_PHONE, f"YES {code}")
                self.assertIn(f"Please rate Order {done} first", text)
                self.assertIn(f"RATE {done} 5 (1-5 stars) or SKIP {done}", text)
        self.assertEqual(MarketplaceListing.objects.count(), listings_before)
        self.assertEqual(self.stock(), stock_before)

    def test_several_orders_due_are_listed_with_skip_all(self):
        older, newer = self.completed_pickup(), self.completed_pickup()
        self.on_day(older, 3)
        text = self.reply(FARMER_PHONE, f"STOCK {self.listing.pk} 80")
        self.assertIn(f"Please rate Orders {newer}, {older} first", text)
        self.assertIn("or SKIP ALL", text)


@override_settings(NOTIFICATION_CHANNELS=["shared.sms_notifications.SmsChannel"])
class OneReminderTextADayTests(SmsRatingsTestBase):
    """SMS-only Farmers get one text a day, from 08:00 Manila, listing the
    Orders with Ratings Due; nobody gets more than one Ratings Due text a
    day."""

    def setUp(self):
        super().setUp()
        self.setting = SmsSetting.objects.create(
            user=self.farmer, enabled=True, sms_only=True
        )

    def run_job(self):
        fake_sms.clear()
        with self.captureOnCommitCallbacks(execute=True):
            call_command("process_order_deadlines", stdout=StringIO())
        return self.replies(FARMER_PHONE)

    def test_one_text_a_day_while_due_then_none_once_answered(self):
        order_id = self.completed_pickup()
        self.on_day(order_id, 3, hour=7, minute=59)
        self.assertEqual(self.run_job(), [])

        self.on_day(order_id, 3, hour=8)
        [first] = self.run_job()
        self.assertIn(f"FTH Order {order_id}: please rate 10kg V3 tomato by", first)
        self.assertIn(f"Reply RATE {order_id} 5 (1-5 stars) or SKIP {order_id}", first)
        self.on_day(order_id, 3, hour=8, minute=15)
        self.assertEqual(self.run_job(), [])  # the same day: no second text

        self.on_day(order_id, 4, hour=9)
        self.assertEqual(self.run_job(), [first])
        self.on_day(order_id, 4, hour=9, minute=1)
        self.confirm(f"SKIP {order_id}")
        self.on_day(order_id, 5, hour=9)
        self.assertEqual(self.run_job(), [])

    def test_several_orders_are_one_text_even_when_one_reaches_day_3(self):
        older, newer = self.completed_pickup(), self.completed_pickup()
        OrderTerms.objects.filter(order_id=older).update(
            completed_at=F("completed_at") - timedelta(days=1)
        )
        self.on_day(newer, 3, hour=9)  # older is on day 4

        [text] = self.run_job()

        self.assertIn(f"Please rate Orders {newer}, {older} to keep using", text)
        self.assertIn("or SKIP ALL", text)
        # The day-3 notification is still in the app's inbox.
        self.assertTrue(
            Notification.objects.filter(
                user=self.farmer, kind="rating.due", data__order_id=newer
            ).exists()
        )

    def test_a_farmer_with_the_app_gets_the_day_3_text_only_one_a_day(self):
        SmsSetting.objects.filter(pk=self.setting.pk).update(sms_only=False)
        first, second = self.completed_pickup(), self.completed_pickup()
        self.on_day(first, 3, hour=9)

        [text] = self.run_job()  # two Orders reached day 3: one text

        self.assertIn("please rate 10kg V3 tomato", text)
        self.on_day(first, 4, hour=9)
        self.assertEqual(self.run_job(), [])  # no daily text with the app
        self.assertEqual(
            Notification.objects.filter(user=self.farmer, kind="rating.due").count(),
            2,
        )
        self.assertNotEqual(first, second)

    def test_no_text_when_the_farmer_turned_the_reminder_off(self):
        SmsSetting.objects.filter(pk=self.setting.pk).update(kinds=["order.proposed"])
        order_id = self.completed_pickup()
        self.on_day(order_id, 4, hour=9)
        self.assertEqual(self.run_job(), [])


class HelpTests(SmsRatingsTestBase):
    def test_help_lists_rate_and_skip_and_explains_each(self):
        self.assertIn("RATE SKIP", self.reply(FARMER_PHONE, "HELP"))
        rate = self.reply(FARMER_PHONE, "HELP RATE")
        self.assertIn("RATE <Order no.> <1-5 stars>", rate)
        self.assertIn("RATE 12 MOVER 5 rates the Mover", rate)
        self.assertIn("SKIP ALL", self.reply(FARMER_PHONE, "HELP SKIP"))
