"""Architecture ticket 12: an SMS-only Farmer puts a Listing back on sale by
text, and STOCK says so when a Listing stays off sale.

``ON <listing>`` checks the Listing is the sender's, asks for a
Confirmation Code, and ``YES <code>`` puts it back on sale through the
Listing module with the very change the app's ``PATCH listings/<id>/``
``{"is_active": true}`` makes (``farmers.listings.change``). So every rule
is the app's: a deleted Listing never comes back, a Farm without a map pin
can't be put up, and putting a Listing back on sale is a New Commitment, so
it waits while Ratings Due (the same rate prompt as STOCK and PRICE).
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.test import SimpleTestCase
from django.utils import timezone

from farmers import listings
from farmers.marketplace import CropListingUpdate, listing_change
from farmers.models import Farm, MarketplaceListing
from farmers.sms_commands import PUT_ON_SALE
from farmers.test_sms_listings import SmsListingTestBase, code_in
from farmers.test_sms_ratings import SmsRatingsTestBase
from shared.models import Address, SmsConfirmation, User
from shared.registration import resolve_enum_order_id
from shared.test_sms_inbound import FARMER_PHONE


def is_on_sale(listing):
    return MarketplaceListing.objects.get(pk=listing.pk).is_active == 1


def take_down(listing):
    MarketplaceListing.objects.filter(pk=listing.pk).update(is_active=0)


UNKNOWN = (
    "FTH: You have no Listing {listing}. Listing numbers are in the app and in "
    "the reply to LIST."
)


class SameChangeAsTheAppTests(SimpleTestCase):
    def test_on_makes_the_change_the_apps_patch_is_active_true_makes(self):
        serializer = CropListingUpdate(data={"is_active": True})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(listing_change(serializer.validated_data), PUT_ON_SALE)
        # Not a take-down, so the New Commitment gate asks (Q20 is OFF only).
        self.assertFalse(PUT_ON_SALE.takes_down_only())


class OnCommandTests(SmsListingTestBase):
    def setUp(self):
        super().setUp()
        take_down(self.listing)

    def test_on_puts_the_listing_back_on_sale_once_confirmed(self):
        listing = self.listing.pk
        asked = self.reply(FARMER_PHONE, f"ON {listing}")
        code = code_in(asked)
        self.assertEqual(
            asked,
            f"FTH: Put Listing {listing} V3 tomato back on sale? Buyers can order "
            f"it then. Reply YES {code} within 10 min to confirm. Not you? "
            "Ignore this.",
        )
        self.assertFalse(is_on_sale(self.listing))  # nothing yet

        done = self.reply(FARMER_PHONE, f"FTH yes {code}")

        self.assertEqual(
            done,
            f"FTH: Listing {listing} V3 tomato is on sale again: 100kg at P40.00/kg.",
        )
        self.assertTrue(is_on_sale(self.listing))
        self.assertTrue(self.listings()[listing]["is_active"])

    def test_a_listing_already_on_sale_says_so_with_no_code(self):
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(is_active=1)
        listing = self.listing.pk
        self.assertEqual(
            self.reply(FARMER_PHONE, f"ON #{listing}"),
            f"FTH: Listing {listing} V3 tomato is already on sale. To take it "
            f"off sale, send OFF {listing}.",
        )
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_a_deleted_listing_never_comes_back(self):
        listings.delete(self.farmer, self.listing.pk)
        listing = self.listing.pk
        self.assertEqual(
            self.reply(FARMER_PHONE, f"ON {listing}"), UNKNOWN.format(listing=listing)
        )
        self.assertFalse(SmsConfirmation.objects.exists())
        self.assertFalse(is_on_sale(self.listing))

    def test_a_listing_deleted_before_yes_is_refused(self):
        asked = self.reply(FARMER_PHONE, f"ON {self.listing.pk}")
        listings.delete(self.farmer, self.listing.pk)
        self.assertEqual(
            self.reply(FARMER_PHONE, f"YES {code_in(asked)}"),
            UNKNOWN.format(listing=self.listing.pk),
        )
        self.assertFalse(is_on_sale(self.listing))

    def test_an_unknown_listing_is_refused_with_no_code(self):
        self.assertEqual(
            self.reply(FARMER_PHONE, "ON 99999999"), UNKNOWN.format(listing=99999999)
        )
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_another_farmers_listing_is_answered_as_unknown(self):
        other = User.objects.create(
            username="sms_on_other_owner",
            password_hash=make_password("x"),
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=1,
        )
        Farm.objects.filter(user=self.farmer).update(user=other)
        listing = self.listing.pk
        self.assertEqual(
            self.reply(FARMER_PHONE, f"ON {listing}"), UNKNOWN.format(listing=listing)
        )
        self.assertFalse(SmsConfirmation.objects.exists())
        self.assertFalse(is_on_sale(self.listing))

    def test_a_farm_without_a_map_pin_is_refused_before_any_code(self):
        Address.objects.filter(pk=self.farm_address.pk).update(gps_coordinates="")
        self.assertEqual(
            self.reply(FARMER_PHONE, f"ON {self.listing.pk}"),
            f"FTH: F{self.crop.farm_id} has no map pin yet, so it can't be listed. "
            "Add the pin in the app, or call Farm to Home and Staff will add it.",
        )
        self.assertFalse(SmsConfirmation.objects.exists())
        self.assertFalse(is_on_sale(self.listing))

    def test_a_map_pin_lost_before_yes_is_refused(self):
        asked = self.reply(FARMER_PHONE, f"ON {self.listing.pk}")
        Address.objects.filter(pk=self.farm_address.pk).update(gps_coordinates="")
        self.assertIn(
            "has no map pin yet", self.reply(FARMER_PHONE, f"YES {code_in(asked)}")
        )
        self.assertFalse(is_on_sale(self.listing))

    def test_a_wrong_code_leaves_it_off_sale(self):
        code = code_in(self.reply(FARMER_PHONE, f"ON {self.listing.pk}"))
        wrong = "0000" if code != "0000" else "1111"
        self.assertEqual(
            self.reply(FARMER_PHONE, f"YES {wrong}"),
            "FTH: That code is not right. Reply YES and the 4-digit code we "
            "texted you.",
        )
        self.assertFalse(is_on_sale(self.listing))

    def test_an_expired_code_leaves_it_off_sale(self):
        code = code_in(self.reply(FARMER_PHONE, f"ON {self.listing.pk}"))
        SmsConfirmation.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertIn("expired", self.reply(FARMER_PHONE, f"YES {code}"))
        self.assertFalse(is_on_sale(self.listing))

    def test_off_then_on_round_trip(self):
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(is_active=1)
        listing = self.listing.pk
        _, off = self.confirm(f"OFF {listing}")
        self.assertIn(f"To sell it again, send ON {listing}", off)
        self.assertFalse(is_on_sale(self.listing))
        _, on = self.confirm(f"ON {listing}")
        self.assertIn("is on sale again", on)
        self.assertTrue(is_on_sale(self.listing))

    def test_help_on_and_a_wrong_on_explain_it(self):
        usage = (
            "FTH: Send ON <Listing no.> to put a Listing you took off sale back "
            "on sale, e.g. ON 12."
        )
        for body in ("HELP ON", "ON", "ON tomato", "ON 12 13"):
            with self.subTest(body=body):
                self.assertEqual(self.reply(FARMER_PHONE, body), usage)

    def test_help_lists_on_after_off(self):
        self.assertIn("STOCK PRICE OFF ON EXP", self.reply(FARMER_PHONE, "HELP"))


class StockOnAHiddenListingTests(SmsListingTestBase):
    def test_stock_on_a_hidden_listing_says_it_is_still_off_sale(self):
        take_down(self.listing)
        listing = self.listing.pk
        _, done = self.confirm(f"STOCK {listing} 80")
        self.assertEqual(
            done,
            f"FTH: Stock saved: Listing {listing} V3 tomato has 80kg. It is still "
            f"off sale; to sell it, send ON {listing}.",
        )
        self.assertFalse(is_on_sale(self.listing))
        stock = self.listings()[listing]["available_stock_kg"]
        self.assertEqual(Decimal(stock), Decimal("80"))

    def test_stock_on_a_listing_on_sale_is_as_before(self):
        listing = self.listing.pk
        _, done = self.confirm(f"STOCK {listing} 80")
        self.assertEqual(
            done, f"FTH: Listing {listing} V3 tomato now has 80kg for sale."
        )

    def test_price_on_a_hidden_listing_never_said_for_sale(self):
        take_down(self.listing)
        listing = self.listing.pk
        _, done = self.confirm(f"PRICE {listing} 52")
        self.assertEqual(done, f"FTH: Listing {listing} V3 tomato is now P52.00/kg.")
        self.assertFalse(is_on_sale(self.listing))


class OnWhileRatingsDueTests(SmsRatingsTestBase):
    """Putting a Listing back on sale is a New Commitment, as in the app.
    The Listing is taken down after its Order completed (a Buyer can't
    order a hidden one)."""

    def test_on_gets_the_rate_prompt_as_the_app_answers_ratings_pending(self):
        done = self.completed_pickup()
        take_down(self.listing)
        self.on_day(done, 3)
        listing = self.listing.pk

        text = self.reply(FARMER_PHONE, f"ON {listing}")

        self.assertEqual(
            text,
            f"FTH: Please rate Order {done} first: reply RATE {done} 5 (1-5 "
            f"stars) or SKIP {done}. Then send your command again. Ratings help "
            "everyone.",
        )
        self.assertFalse(SmsConfirmation.objects.exists())
        self.assertFalse(is_on_sale(self.listing))
        response = self.farmer_api.patch(
            f"/api/farmers/listings/{listing}/", {"is_active": True}, format="json"
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "ratings_pending")

        # Once skipped, ON asks for its code as usual.
        self.confirm(f"SKIP {done}")
        _, on = self.confirm(f"ON {listing}")
        self.assertIn("is on sale again", on)
        self.assertTrue(is_on_sale(self.listing))

    def test_a_code_asked_before_day_3_meets_the_prompt_at_yes(self):
        done = self.completed_pickup()
        take_down(self.listing)
        self.on_day(done, 2, hour=23, minute=55)
        asked = self.reply(FARMER_PHONE, f"ON {self.listing.pk}")
        self.on_day(done, 3, hour=0, minute=1)

        text = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")

        self.assertIn(f"Please rate Order {done} first", text)
        self.assertFalse(is_on_sale(self.listing))
