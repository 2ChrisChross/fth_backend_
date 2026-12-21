"""Each Listing refusal as each adapter renders it (architecture ticket 05).

The Listing module (``farmers/listings.py``) refuses with a code; the app's
adapter (``farmers/marketplace.py``) answers the JSON field error and status
it always has, and the SMS adapter (``farmers/sms_commands.py``) the
catalogue reply it always has. One HTTP and one SMS test per refusal; a
refusal SMS can't reach (its parser never sends a negative number or an
existing Crop) has only its HTTP test. These were written against the code
before the module and pass on both, except the one marked as changed."""

from decimal import Decimal
from unittest import skipUnless

from django.utils import timezone

from businesses.test_orders_v3 import RUN_DATABASE_TESTS, OrderFlowTestBase
from farmers.models import Crop, CropType, Farm, ProduceCategory
from farmers.test_sms_listings import SmsListingTestBase, code_in
from shared.map_pins import FARM_HOLD
from shared.models import Address, SmsConfirmation
from shared.sms_catalogue import render
from shared.test_sms_inbound import FARMER_PHONE

LISTINGS = "/api/farmers/listings/"
NOT_NEGATIVE = "Ensure this value is greater than or equal to 0."
NOT_SOLD = "Farm to Home sells fresh fruits, vegetables, grains and legumes only."


def herbs():
    return ProduceCategory.objects.create(
        slug="herb", name="Herbs", retired_at=timezone.now()
    )


def proposed(name, farmer, status):
    return CropType.objects.create(
        crop_name=name,
        category="vegetable",
        proposal_status=status,
        proposed_by=farmer,
    )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class HttpListingRefusalTests(OrderFlowTestBase):
    """``POST listings/`` and ``PATCH listings/<id>/``: today's status and
    body for every refusal."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        CropType.objects.filter(pk=cls.crop.crop_type_id).update(category="vegetable")
        cls.farm = cls.crop.farm
        cls.other_farm = Farm.objects.create(
            user=cls.other_farmer,
            address=Address.objects.create(
                street_address="Other road", gps_coordinates="15.2, 120.6"
            ),
        )

    def post(self, **fields):
        body = {
            "farm_id": self.farm.pk,
            "crop_type_id": self.crop.crop_type_id,
            "title": "Tomatoes",
            "available_stock_kg": "20.00",
            "price_per_kg": "40.00",
            "is_active": True,
            **fields,
        }
        return self.farmer_api.post(LISTINGS, body, format="json")

    def post_on_crop(self, crop, **fields):
        body = {
            "crop_id": crop.pk,
            "title": "Tomatoes",
            "price_per_kg": "40.00",
            "is_active": True,
            **fields,
        }
        return self.farmer_api.post(LISTINGS, body, format="json")

    def patch(self, listing_id=None, **fields):
        return self.farmer_api.patch(
            f"{LISTINGS}{listing_id or self.listing.pk}/", fields, format="json"
        )

    def assertAnswer(self, response, status, body):
        self.assertEqual(response.status_code, status, response.data)
        self.assertEqual(response.json(), body)

    def unpin(self):
        Address.objects.filter(pk=self.farm_address.pk).update(gps_coordinates="")

    def test_price_negative(self):
        self.assertAnswer(
            self.post(price_per_kg="-1"), 400, {"price_per_kg": [NOT_NEGATIVE]}
        )
        self.assertAnswer(
            self.patch(price_per_kg="-0.01"), 400, {"price_per_kg": [NOT_NEGATIVE]}
        )

    def test_stock_negative(self):
        self.assertAnswer(
            self.post(available_stock_kg="-1"),
            400,
            {"available_stock_kg": [NOT_NEGATIVE]},
        )
        self.assertAnswer(
            self.patch(available_stock_kg="-5"),
            400,
            {"available_stock_kg": [NOT_NEGATIVE]},
        )

    def test_farm_not_found(self):
        self.assertAnswer(
            self.post(farm_id=self.other_farm.pk),
            404,
            {"detail": "No Farm matches the given query."},
        )

    def test_crop_type_not_found(self):
        theirs = proposed("Their kamote", self.other_farmer, CropType.Proposal.WAITING)
        self.assertAnswer(
            self.post(crop_type_id=theirs.pk),
            404,
            {"detail": "No CropType matches the given query."},
        )

    def test_crop_not_found(self):
        theirs = Crop.objects.create(
            farm=self.other_farm, crop_type=self.crop.crop_type
        )
        self.assertAnswer(
            self.post_on_crop(theirs),
            404,
            {"detail": "No Crop matches the given query."},
        )

    def test_listing_not_found(self):
        Farm.objects.filter(pk=self.farm.pk).update(user=self.other_farmer)
        self.assertAnswer(
            self.patch(title="Mine now"),
            404,
            {"detail": "No MarketplaceListing matches the given query."},
        )
        # Taking it down asks nothing else, but still only of one's own.
        self.assertAnswer(
            self.patch(is_active=False),
            404,
            {"detail": "No MarketplaceListing matches the given query."},
        )

    def test_crop_has_no_type(self):
        crop = Crop.objects.create(farm=self.farm, crop_type=None)
        self.assertAnswer(
            self.post_on_crop(crop),
            400,
            {"crop_id": "This crop has no crop type and cannot be listed."},
        )

    def test_crop_type_waiting(self):
        mine = proposed("Kamote Tops", self.farmer, CropType.Proposal.WAITING)
        self.assertAnswer(
            self.post(crop_type_id=mine.pk),
            400,
            {"crop_type_id": ["Kamote Tops can't be listed until Staff approve it."]},
        )

    def test_crop_type_rejected(self):
        mine = proposed("Kamote Tops", self.farmer, CropType.Proposal.REJECTED)
        crop = Crop.objects.create(farm=self.farm, crop_type=mine)
        self.assertAnswer(
            self.post_on_crop(crop),
            400,
            {
                "crop_id": [
                    "Kamote Tops can't be listed: Staff did not approve it. Change "
                    "the Crop's crop type to list it."
                ]
            },
        )

    def test_crop_type_not_supported(self):
        shiitake = CropType.objects.create(crop_name="Shiitake")
        self.assertAnswer(
            self.post(crop_type_id=shiitake.pk),
            400,
            {"crop_type_id": [f"Shiitake can't be listed: {NOT_SOLD}"]},
        )

    def test_category_retired(self):
        basil = CropType.objects.create(crop_name="Basil", category=herbs())
        crop = Crop.objects.create(farm=self.farm, crop_type=basil)
        self.assertAnswer(
            self.post_on_crop(crop),
            400,
            {"crop_id": ["Basil can't be listed: Herbs takes no new Listings."]},
        )

    def test_farm_no_pin(self):
        self.unpin()
        self.assertAnswer(self.post(), 400, {"farm_id": [FARM_HOLD]})
        self.assertAnswer(self.post_on_crop(self.crop), 400, {"crop_id": [FARM_HOLD]})
        hidden = self.post(is_active=False)
        self.assertEqual(hidden.status_code, 201, hidden.data)
        self.assertAnswer(
            self.patch(hidden.data["listing_id"], is_active=True),
            400,
            {"is_active": [FARM_HOLD]},
        )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class SmsListingRefusalTests(SmsListingTestBase):
    """``LIST``, ``STOCK``, ``PRICE`` and their ``YES``: today's reply for
    every refusal they can reach."""

    def assertReply(self, text, message_id, **values):
        self.assertEqual(text, render(message_id, "en", **values))

    def assertNoCode(self):
        self.assertFalse(SmsConfirmation.objects.exists())

    def not_done(self, text, detail):
        self.assertReply(text, "reply.not_done", detail=detail)

    def asked(self, body):
        text = self.reply(FARMER_PHONE, body)
        self.assertIn("Reply YES", text)
        return code_in(text)

    def yes(self, code):
        return self.reply(FARMER_PHONE, f"YES {code}")

    def test_farm_no_pin(self):
        Address.objects.filter(pk=self.farm_address.pk).update(gps_coordinates="")
        text = self.reply(FARMER_PHONE, "LIST v3 tomato 50 45")
        self.assertReply(text, "reply.farm_no_pin", farm=f"F{self.crop.farm_id}")
        self.assertNoCode()

    def test_farm_no_pin_after_the_code(self):
        # Changed with the module (ticket 05): before, a pin lost between
        # LIST and YES read "Not done: Add a map pin to this Farm before
        # listing it."; now it is the same reply as before the code.
        code = self.asked("LIST v3 tomato 50 45")
        Address.objects.filter(pk=self.farm_address.pk).update(gps_coordinates="")
        self.assertReply(
            self.yes(code), "reply.farm_no_pin", farm=f"F{self.crop.farm_id}"
        )

    def test_crop_type_not_supported(self):
        CropType.objects.create(crop_name="Shiitake")
        text = self.reply(FARMER_PHONE, "LIST shiitake 5 300")
        self.not_done(text, f"Shiitake can't be listed: {NOT_SOLD}")
        self.assertNoCode()

    def test_category_retired(self):
        CropType.objects.create(crop_name="Basil", category=herbs())
        text = self.reply(FARMER_PHONE, "LIST basil 5 120")
        self.not_done(text, "Basil can't be listed: Herbs takes no new Listings.")
        self.assertNoCode()

    def test_category_retired_after_the_code(self):
        code = self.asked("LIST v3 tomato 50 45")
        ProduceCategory.objects.filter(slug="vegetable").update(
            retired_at=timezone.now()
        )
        self.not_done(
            self.yes(code),
            "V3 tomato can't be listed: Vegetable takes no new Listings.",
        )

    def test_crop_type_waiting(self):
        proposed("Kamote Tops", self.farmer, CropType.Proposal.WAITING)
        text = self.reply(FARMER_PHONE, "LIST kamote tops 5 40")
        self.not_done(text, "Kamote Tops can't be listed until Staff approve it.")
        self.assertNoCode()

    def test_crop_type_rejected(self):
        proposed("Kamote Tops", self.farmer, CropType.Proposal.REJECTED)
        text = self.reply(FARMER_PHONE, "LIST kamote tops 5 40")
        self.not_done(
            text,
            "Kamote Tops can't be listed: Staff did not approve it. Change the "
            "Crop's crop type to list it.",
        )
        self.assertNoCode()

    def test_farm_not_found_after_the_code(self):
        code = self.asked("LIST v3 tomato 50 45")
        Farm.objects.filter(user=self.farmer).update(deleted_at=timezone.now())
        self.assertReply(self.yes(code), "reply.no_farm")

    def test_crop_type_not_found_after_the_code(self):
        code = self.asked("LIST v3 tomato 50 45")
        CropType.objects.filter(pk=self.crop.crop_type_id).update(
            proposal_status=CropType.Proposal.WAITING,
            proposed_by=self.other_farmer,
        )
        self.assertReply(self.yes(code), "reply.no_farm")

    def test_listing_not_found(self):
        Farm.objects.filter(user=self.farmer).update(user=self.other_farmer)
        for body in (f"STOCK {self.listing.pk} 5", f"PRICE {self.listing.pk} 5"):
            with self.subTest(body=body):
                self.assertReply(
                    self.reply(FARMER_PHONE, body),
                    "reply.listing_unknown",
                    listing=self.listing.pk,
                )
        self.assertNoCode()

    def test_listing_not_found_after_the_code(self):
        for body in (f"STOCK {self.listing.pk} 5", f"PRICE {self.listing.pk} 5"):
            with self.subTest(body=body):
                code = self.asked(body)
                self.crop.deleted_at = timezone.now()
                self.crop.save(update_fields=["deleted_at"])
                self.assertReply(
                    self.yes(code), "reply.listing_unknown", listing=self.listing.pk
                )
                self.crop.deleted_at = None
                self.crop.save(update_fields=["deleted_at"])

    def test_a_price_or_stock_of_zero_is_taken(self):
        for body in (f"PRICE {self.listing.pk} 0", f"STOCK {self.listing.pk} 0"):
            with self.subTest(body=body):
                self.assertIn(f"Listing {self.listing.pk}", self.yes(self.asked(body)))
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.listing_price_per_kg, Decimal("0"))
