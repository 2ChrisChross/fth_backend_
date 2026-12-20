"""SMS Listings, stock and expenses (capstone ticket 17): LIST, STOCK, PRICE,
EXP and SUGGEST by text, each change confirmed with a Confirmation Code, and
the Confirmation Code round trip itself (ticket 16)."""

import os
import re
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.contrib.auth.hashers import make_password
from django.test import override_settings
from django.utils import timezone

from farmers.models import CropAlias, CropCalendar, CropType, Farm, ProduceCategory
from farmers.test_crop_types import without_seeded_crop_types
from shared.models import Address, PhoneNumber, SmsConfirmation, SmsMessage, User
from shared.registration import resolve_enum_order_id
from shared.test_sms_inbound import FARMER_PHONE, TOKEN, InboundSmsTestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
OTHER_PHONE = "+639173330003"


def code_in(text):
    match = re.search(r"YES (\d{4})", text)
    assert match, text
    return match.group(1)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake", SMS_INBOUND_TOKEN=TOKEN)
class SmsListingTestBase(InboundSmsTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # Only fruits, vegetables, grains and legumes can be listed (ticket 05).
        CropType.objects.filter(pk=cls.crop.crop_type_id).update(category="vegetable")
        # Crops are named by their own Crop Types and aliases, not the seeded
        # Region III ones of the same names (ticket 44).
        without_seeded_crop_types()

    def listings(self):
        response = self.farmer_api.get("/api/farmers/listings/")
        self.assertEqual(response.status_code, 200)
        return {item["listing_id"]: item for item in response.data}

    def confirm(self, body):
        """Send a command, check it asks for a code, and reply YES with it."""
        asked = self.reply(FARMER_PHONE, body)
        self.assertIn("Reply YES", asked)
        return asked, self.reply(FARMER_PHONE, f"YES {code_in(asked)}")


class ListCommandTests(SmsListingTestBase):
    def test_list_creates_a_listing_once_confirmed(self):
        before = set(self.listings())
        asked = self.reply(FARMER_PHONE, "LIST v3 tomato 50 45")
        self.assertIn("List 50kg V3 tomato at P45.00/kg", asked)
        self.assertEqual(set(self.listings()), before)  # nothing yet
        done = self.reply(FARMER_PHONE, f"FTH yes {code_in(asked)}")
        [new_id] = set(self.listings()) - before
        self.assertIn(f"Listing {new_id} is up: 50kg V3 tomato at P45.00/kg", done)
        listing = self.listings()[new_id]
        self.assertEqual(Decimal(listing["available_stock_kg"]), Decimal("50"))
        self.assertEqual(Decimal(listing["price_per_kg"]), Decimal("45"))
        self.assertEqual(listing["crop_name"], "V3 tomato")
        self.assertTrue(listing["is_active"])

    def test_a_crop_that_cannot_be_listed_is_refused_before_any_code(self):
        CropType.objects.create(crop_name="Shiitake")  # no category (ticket 05)
        before = set(self.listings())
        reply = self.reply(FARMER_PHONE, "LIST shiitake 5 300")
        self.assertIn("Not done: Shiitake can't be listed", reply)
        self.assertNotIn("Reply YES", reply)
        self.assertLessEqual(len(reply), 160)
        self.assertEqual(set(self.listings()), before)

    def test_a_crop_in_a_retired_category_is_refused_before_any_code(self):
        herbs = ProduceCategory.objects.create(
            slug="herb", name="Herbs", retired_at=timezone.now()
        )
        CropType.objects.create(crop_name="Basil", category=herbs)
        reply = self.reply(FARMER_PHONE, "LIST basil 5 120")
        self.assertIn("Not done: Basil can't be listed: Herbs takes no new", reply)
        self.assertNotIn("Reply YES", reply)
        self.assertLessEqual(len(reply), 160)
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_a_crop_may_be_named_by_a_staff_alias(self):
        CropAlias.objects.create(alias="kamatis", crop_type=self.crop.crop_type)
        _, done = self.confirm("LIST Kamatis 10 30")
        self.assertIn("10kg V3 tomato", done)

    def test_an_unknown_crop_is_refused_before_any_code(self):
        text = self.reply(FARMER_PHONE, "LIST dragonfruit 10 30")
        self.assertIn("don't know the crop dragonfruit", text)
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_the_proposers_own_waiting_crop_type_is_found_but_not_listed(self):
        """Ticket 43: a Proposed Crop Type can't be listed until approved."""
        CropType.objects.create(
            crop_name="Kamote Tops",
            category="vegetable",
            proposal_status=CropType.Proposal.WAITING,
            proposed_by=self.farmer,
        )
        reply = self.reply(FARMER_PHONE, "LIST kamote tops 5 40")
        self.assertIn(
            "Not done: Kamote Tops can't be listed until Staff approve it.", reply
        )
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_another_farmers_proposed_crop_type_is_unknown(self):
        other = User.objects.create(
            username="sms_other_proposer",
            password_hash=make_password("unused"),
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=1,
        )
        CropType.objects.create(
            crop_name="Kamote Tops",
            category="vegetable",
            proposal_status=CropType.Proposal.WAITING,
            proposed_by=other,
        )
        text = self.reply(FARMER_PHONE, "LIST kamote tops 5 40")
        self.assertIn("don't know the crop kamote tops", text)
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_with_several_farms_the_farmer_names_one(self):
        upper = Farm.objects.create(
            user=self.farmer,
            farm_name="Upper Farm",
            address=Address.objects.create(
                street_address="Upper road", gps_coordinates="15.1450, 120.5887"
            ),
        )
        text = self.reply(FARMER_PHONE, "LIST v3 tomato 10 30")
        self.assertIn("Which Farm?", text)
        self.assertIn(f"F{upper.pk} Upper Farm", text)
        self.assertIn(
            "no Farm F999", self.reply(FARMER_PHONE, "LIST v3 tomato 10 30 F999")
        )
        asked, done = self.confirm(f"LIST v3 tomato 10 30 F{upper.pk}")
        self.assertIn("from Upper Farm", asked)
        self.assertIn("is up", done)

    def test_a_farmer_with_no_farm_is_told_to_add_one(self):
        Farm.objects.filter(user=self.farmer).update(deleted_at=timezone.now())
        self.assertIn("Add your Farm", self.reply(FARMER_PHONE, "LIST v3 tomato 1 2"))

    def test_a_wrong_list_command_explains_itself(self):
        self.assertIn("LIST <crop> <kg>", self.reply(FARMER_PHONE, "LIST tomato"))


class ConfirmationCodeTests(SmsListingTestBase):
    """Ticket 16's round trip, through LIST."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        PhoneNumber.objects.create(
            user=cls.other_farmer, mobile_number=OTHER_PHONE, is_verified=1
        )

    def test_a_code_works_once(self):
        asked = self.reply(FARMER_PHONE, "LIST v3 tomato 5 30")
        code = code_in(asked)
        self.assertIn("is up", self.reply(FARMER_PHONE, f"YES {code}"))
        count = len(self.listings())
        self.assertIn("nothing to confirm", self.reply(FARMER_PHONE, f"YES {code}"))
        self.assertEqual(len(self.listings()), count)

    def test_an_expired_code_changes_nothing(self):
        before = len(self.listings())
        asked = self.reply(FARMER_PHONE, "LIST v3 tomato 5 30")
        SmsConfirmation.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertIn("expired", self.reply(FARMER_PHONE, f"YES {code_in(asked)}"))
        self.assertEqual(len(self.listings()), before)

    def test_only_the_same_phone_can_confirm(self):
        before = len(self.listings())
        asked = self.reply(FARMER_PHONE, "LIST v3 tomato 5 30")
        self.assertIn(
            "nothing to confirm", self.reply(OTHER_PHONE, f"YES {code_in(asked)}")
        )
        self.assertEqual(len(self.listings()), before)

    def test_three_wrong_codes_cancel_the_change(self):
        before = len(self.listings())
        code = code_in(self.reply(FARMER_PHONE, "LIST v3 tomato 5 30"))
        wrong = "0000" if code != "0000" else "1111"
        self.assertIn("not right", self.reply(FARMER_PHONE, f"YES {wrong}"))
        self.assertIn("not right", self.reply(FARMER_PHONE, f"YES {wrong}"))
        self.assertIn("Too many wrong codes", self.reply(FARMER_PHONE, f"YES {wrong}"))
        self.assertIn("nothing to confirm", self.reply(FARMER_PHONE, f"YES {code}"))
        self.assertEqual(len(self.listings()), before)

    def test_the_code_is_never_kept_in_the_sms_log(self):
        code = code_in(self.reply(FARMER_PHONE, "LIST v3 tomato 5 30"))
        logged = SmsMessage.objects.get(message_id="confirm.list")
        self.assertIn("YES ****", logged.text)
        self.assertNotIn(code, logged.text)


class StockPriceAndExpenseTests(SmsListingTestBase):
    def test_stock_sets_the_stock_for_sale(self):
        asked, done = self.confirm(f"STOCK {self.listing.pk} 80")
        self.assertIn(f"Set Listing {self.listing.pk} V3 tomato stock to 80kg", asked)
        self.assertIn("now has 80kg for sale", done)
        stock = self.listings()[self.listing.pk]["available_stock_kg"]
        self.assertEqual(Decimal(stock), Decimal("80"))

    def test_accepted_preorders_take_their_share_of_new_stock_first(self):
        CropCalendar.objects.filter(pk=self.calendar.pk).update(
            harvesting_start=timezone.localdate() + timedelta(days=5),
            harvesting_end=timezone.localdate() + timedelta(days=9),
            expected_quantity_kg=Decimal("200"),
        )
        self.crop.available_stock_kg = Decimal("0")
        self.crop.save(update_fields=["available_stock_kg"])
        order_id = self.propose(quantity="30.00").data["order_id"]
        self.assertEqual(self.accept(order_id, days=6).status_code, 200)
        _, done = self.confirm(f"STOCK {self.listing.pk} 100")
        self.assertIn("now has 70kg for sale", done)

    def test_price_changes_the_price_per_kg(self):
        asked, done = self.confirm(f"PRICE {self.listing.pk} 52.50")
        self.assertIn("to P52.50/kg", asked)
        self.assertIn("is now P52.50/kg", done)
        price = self.listings()[self.listing.pk]["price_per_kg"]
        self.assertEqual(Decimal(price), Decimal("52.50"))

    def test_exp_logs_an_operating_expense(self):
        asked, done = self.confirm(f"EXP {self.listing.pk} 350 fertilizer 2 sacks")
        self.assertIn("Log P350.00 for fertilizer 2 sacks", asked)
        self.assertIn("Expenses so far: P350.00", done)
        response = self.farmer_api.get(
            f"/api/farmers/listings/{self.listing.pk}/expenses/"
        )
        [expense] = response.data
        self.assertEqual(expense["tag"], "fertilizer 2 sacks")
        self.assertEqual(Decimal(expense["amount"]), Decimal("350"))
        self.assertEqual(expense["expense_date"], timezone.localdate().isoformat())

    def test_suggest_works_out_a_price_from_the_expenses(self):
        self.assertIn(
            "no expenses yet", self.reply(FARMER_PHONE, f"SUGGEST {self.listing.pk}")
        )
        self.confirm(f"EXP {self.listing.pk} 1000 seeds")
        self.assertIn(
            "expected harvest", self.reply(FARMER_PHONE, f"SUGGEST {self.listing.pk}")
        )
        CropCalendar.objects.filter(pk=self.calendar.pk).update(
            expected_quantity_kg=Decimal("200")
        )
        text = self.reply(FARMER_PHONE, f"SUGGEST {self.listing.pk}")
        self.assertIn("suggested P5.00/kg from P1,000.00 of expenses over 200kg", text)
        self.assertIn("An estimate", text)

    def test_another_farmers_listing_is_not_found(self):
        other = User.objects.create(
            username="sms_other_owner",
            password_hash=make_password("x"),
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=1,
        )
        Farm.objects.filter(user=self.farmer).update(user=other)
        for body in (
            f"STOCK {self.listing.pk} 5",
            f"PRICE {self.listing.pk} 5",
            f"EXP {self.listing.pk} 5 seeds",
            f"SUGGEST {self.listing.pk}",
        ):
            with self.subTest(body=body):
                self.assertIn(
                    f"no Listing {self.listing.pk}", self.reply(FARMER_PHONE, body)
                )
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_a_listing_gone_before_yes_is_not_changed(self):
        asked = self.reply(FARMER_PHONE, f"PRICE {self.listing.pk} 60")
        self.crop.deleted_at = timezone.now()
        self.crop.save(update_fields=["deleted_at"])
        text = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")
        self.assertIn(f"no Listing {self.listing.pk}", text)
