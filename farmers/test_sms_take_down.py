"""Architecture ticket 08: an SMS-only Farmer takes a Listing down by text.

``OFF <listing>`` checks the Listing is the sender's, asks for a
Confirmation Code, and ``YES <code>`` takes it down through the Listing
module (``farmers.listings.take_down``). Taking down is never a New
Commitment, so it never waits, not even while Ratings are Due (spec Q20).
"""

from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.utils import timezone

from farmers.models import Farm, MarketplaceListing
from farmers.test_sms_listings import SmsListingTestBase, code_in
from farmers.test_sms_ratings import SmsRatingsTestBase
from shared.models import SmsConfirmation, User
from shared.registration import resolve_enum_order_id
from shared.test_sms_inbound import FARMER_PHONE


def is_on_sale(listing):
    return MarketplaceListing.objects.get(pk=listing.pk).is_active == 1


class OffCommandTests(SmsListingTestBase):
    def test_off_takes_the_listing_down_once_confirmed(self):
        listing = self.listing.pk
        asked = self.reply(FARMER_PHONE, f"OFF {listing}")
        code = code_in(asked)
        self.assertEqual(
            asked,
            f"FTH: Take Listing {listing} V3 tomato off sale? Buyers can't order "
            f"it then. Reply YES {code} within 10 min to confirm. Not you? "
            "Ignore this.",
        )
        self.assertTrue(is_on_sale(self.listing))  # nothing yet

        done = self.reply(FARMER_PHONE, f"FTH yes {code}")

        self.assertEqual(
            done,
            f"FTH: Listing {listing} V3 tomato is off sale. Orders already made "
            "carry on. To sell it again, put it on sale in the app or send "
            "LIST for a new Listing.",
        )
        self.assertFalse(is_on_sale(self.listing))
        self.assertFalse(self.listings()[listing]["is_active"])

    def test_a_listing_already_off_sale_says_so_with_no_code(self):
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(is_active=0)
        listing = self.listing.pk
        self.assertEqual(
            self.reply(FARMER_PHONE, f"OFF #{listing}"),
            f"FTH: Listing {listing} V3 tomato is already off sale. To sell it "
            "again, put it on sale in the app or send LIST for a new "
            "Listing.",
        )
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_an_unknown_listing_is_refused_with_no_code(self):
        self.assertEqual(
            self.reply(FARMER_PHONE, "OFF 99999999"),
            "FTH: You have no Listing 99999999. Listing numbers are in the app "
            "and in the reply to LIST.",
        )
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_another_farmers_listing_is_answered_as_unknown(self):
        other = User.objects.create(
            username="sms_off_other_owner",
            password_hash=make_password("x"),
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=1,
        )
        Farm.objects.filter(user=self.farmer).update(user=other)
        listing = self.listing.pk
        self.assertEqual(
            self.reply(FARMER_PHONE, f"OFF {listing}"),
            f"FTH: You have no Listing {listing}. Listing numbers are in the app "
            "and in the reply to LIST.",
        )
        self.assertFalse(SmsConfirmation.objects.exists())
        self.assertTrue(is_on_sale(self.listing))

    def test_a_listing_gone_before_yes_is_refused(self):
        asked = self.reply(FARMER_PHONE, f"OFF {self.listing.pk}")
        self.crop.deleted_at = timezone.now()
        self.crop.save(update_fields=["deleted_at"])
        self.assertEqual(
            self.reply(FARMER_PHONE, f"YES {code_in(asked)}"),
            f"FTH: You have no Listing {self.listing.pk}. Listing numbers are in "
            "the app and in the reply to LIST.",
        )
        self.assertTrue(is_on_sale(self.listing))

    def test_a_wrong_code_leaves_it_on_sale(self):
        code = code_in(self.reply(FARMER_PHONE, f"OFF {self.listing.pk}"))
        wrong = "0000" if code != "0000" else "1111"
        self.assertEqual(
            self.reply(FARMER_PHONE, f"YES {wrong}"),
            "FTH: That code is not right. Reply YES and the 4-digit code we "
            "texted you.",
        )
        self.assertTrue(is_on_sale(self.listing))

    def test_an_expired_code_leaves_it_on_sale(self):
        code = code_in(self.reply(FARMER_PHONE, f"OFF {self.listing.pk}"))
        SmsConfirmation.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(
            self.reply(FARMER_PHONE, f"YES {code}"),
            "FTH: That code has expired and nothing was changed. Send the "
            "command again for a new one.",
        )
        self.assertTrue(is_on_sale(self.listing))

    def test_help_off_and_a_wrong_off_explain_it(self):
        usage = (
            "FTH: Send OFF <Listing no.> to take a Listing off sale, e.g. OFF 12. "
            "Orders already made on it carry on."
        )
        for body in ("HELP OFF", "OFF", "OFF tomato", "OFF 12 13"):
            with self.subTest(body=body):
                self.assertEqual(self.reply(FARMER_PHONE, body), usage)

    def test_help_lists_off(self):
        self.assertIn("STOCK PRICE OFF EXP", self.reply(FARMER_PHONE, "HELP"))


class OffWhileRatingsDueTests(SmsRatingsTestBase):
    """Taking a Listing down is never a New Commitment (Q20)."""

    def test_off_works_while_ratings_are_due(self):
        done = self.completed_pickup()
        self.on_day(done, 3)
        listing = self.listing.pk
        # STOCK waits for the Rating; OFF does not.
        self.assertIn(
            f"Please rate Order {done} first",
            self.reply(FARMER_PHONE, f"STOCK {listing} 80"),
        )

        _, taken_down = self.confirm(f"OFF {listing}")

        self.assertEqual(
            taken_down,
            f"FTH: Listing {listing} V3 tomato is off sale. Orders already made "
            "carry on. To sell it again, put it on sale in the app or send "
            "LIST for a new Listing.",
        )
        self.assertFalse(is_on_sale(self.listing))

    def test_a_code_asked_before_day_3_still_takes_it_down(self):
        done = self.completed_pickup()
        self.on_day(done, 2, hour=23, minute=55)
        asked = self.reply(FARMER_PHONE, f"OFF {self.listing.pk}")
        self.on_day(done, 3, hour=0, minute=1)

        text = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")

        self.assertIn("is off sale", text)
        self.assertFalse(is_on_sale(self.listing))
