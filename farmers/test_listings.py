"""The Listing module (architecture ticket 05; GLOSSARY: Listing, Crop,
Crop Type, Preorder, New Commitment): one test per rule and refusal code,
calling ``farmers.listings`` directly, never the API client or a Text.

How each adapter renders a refusal is in ``test_listing_refusals.py``."""

import uuid
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.utils import timezone

from businesses import order_flow
from businesses.new_commitments import RATINGS_DUE, NewCommitmentRefused
from businesses.test_orders_v3 import RUN_DATABASE_TESTS, OrderFlowTestBase
from farmers import listings
from farmers.listings import (
    ExistingCrop,
    ListingChange,
    ListingRefused,
    NewCrop,
    NewListing,
)
from farmers.models import (
    Crop,
    CropCalendar,
    CropType,
    Farm,
    MarketplaceListing,
    ProduceCategory,
)
from shared.map_pins import FARM_HOLD
from shared.models import Address

NOW = datetime(2026, 12, 22, 2, 0, tzinfo=dt_timezone.utc)
NOT_NEGATIVE = "Ensure this value is greater than or equal to 0."


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ListingModuleTestBase(OrderFlowTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        CropType.objects.filter(pk=cls.crop.crop_type_id).update(category="vegetable")
        cls.crop.crop_type.refresh_from_db()
        cls.farm = cls.crop.farm
        cls.other_farm = Farm.objects.create(
            user=cls.other_farmer,
            address=Address.objects.create(
                street_address="Other road", gps_coordinates="15.2, 120.6"
            ),
        )

    def new_listing(self, crop=None, **fields):
        return NewListing(
            crop=crop
            or NewCrop(
                farm_id=self.farm.pk,
                crop_type_id=self.crop.crop_type_id,
                available_stock_kg=Decimal("20.00"),
            ),
            title=fields.pop("title", "Tomatoes"),
            price_per_kg=fields.pop("price_per_kg", Decimal("40.00")),
            is_active=fields.pop("is_active", True),
            **fields,
        )

    def on(self, crop, **fields):
        return self.new_listing(ExistingCrop(crop_id=crop.pk), **fields)

    def new_crop_of(self, crop_type, **fields):
        return self.new_listing(
            NewCrop(
                farm_id=fields.pop("farm_id", self.farm.pk),
                crop_type_id=crop_type.pk,
                available_stock_kg=fields.pop("available_stock_kg", Decimal("20")),
            ),
            **fields,
        )

    def assertRefused(self, code, field, message, operation, *args):
        listings_before = MarketplaceListing.objects.count()
        crops_before = Crop.objects.count()
        with self.assertRaises(ListingRefused) as caught:
            operation(*args)
        refused = caught.exception
        self.assertEqual(
            (refused.code, refused.field, refused.message), (code, field, message)
        )
        self.assertEqual(MarketplaceListing.objects.count(), listings_before)
        self.assertEqual(Crop.objects.count(), crops_before)
        return refused

    def unpin(self):
        Address.objects.filter(pk=self.farm_address.pk).update(gps_coordinates="")


class PostingTests(ListingModuleTestBase):
    def test_a_new_crop_is_listed_at_the_stated_time(self):
        listing = listings.post(self.farmer, self.new_listing(), NOW)

        listing.refresh_from_db()
        self.assertEqual(listing.created_at, NOW)
        self.assertEqual(listing.listing_price_per_kg, Decimal("40.00"))
        self.assertTrue(listing.is_active)
        crop = listing.crop
        self.assertEqual(crop.available_stock_kg, Decimal("20.00"))
        self.assertEqual(crop.harvested_at, NOW)  # stock entered starts it
        self.assertEqual(listing.calendar.crop_id, crop.pk)

    def test_an_existing_crop_gets_a_copy_of_its_latest_calendar(self):
        listing = listings.post(self.farmer, self.on(self.crop), NOW)

        self.assertEqual(listing.crop_id, self.crop.pk)
        self.assertNotEqual(listing.calendar_id, self.calendar.pk)
        self.assertEqual(listing.calendar.crop_id, self.crop.pk)

    def test_a_check_runs_every_rule_and_writes_nothing(self):
        before = MarketplaceListing.objects.count()
        listings.check_post(self.farmer, self.new_listing(), NOW)
        self.assertEqual(MarketplaceListing.objects.count(), before)

        self.unpin()
        self.assertRefused(
            listings.FARM_NO_PIN,
            "farm_id",
            FARM_HOLD,
            listings.check_post,
            self.farmer,
            self.new_listing(),
            NOW,
        )

    def test_price_negative(self):
        self.assertRefused(
            listings.PRICE_NEGATIVE,
            "price_per_kg",
            NOT_NEGATIVE,
            listings.post,
            self.farmer,
            self.new_listing(price_per_kg=Decimal("-0.01")),
            NOW,
        )

    def test_a_price_of_zero_is_taken(self):
        listing = listings.post(
            self.farmer, self.new_listing(price_per_kg=Decimal("0")), NOW
        )
        self.assertEqual(listing.listing_price_per_kg, Decimal("0"))

    def test_stock_negative(self):
        self.assertRefused(
            listings.STOCK_NEGATIVE,
            "available_stock_kg",
            NOT_NEGATIVE,
            listings.post,
            self.farmer,
            self.new_crop_of(self.crop.crop_type, available_stock_kg=Decimal("-1")),
            NOW,
        )

    def test_farm_not_found(self):
        self.assertRefused(
            listings.FARM_NOT_FOUND,
            "farm_id",
            "You have no such Farm.",
            listings.post,
            self.farmer,
            self.new_crop_of(self.crop.crop_type, farm_id=self.other_farm.pk),
            NOW,
        )

    def test_crop_type_not_found(self):
        theirs = CropType.objects.create(
            crop_name="Their kamote",
            category="vegetable",
            proposal_status=CropType.Proposal.WAITING,
            proposed_by=self.other_farmer,
        )
        self.assertRefused(
            listings.CROP_TYPE_NOT_FOUND,
            "crop_type_id",
            "There is no such crop type.",
            listings.post,
            self.farmer,
            self.new_crop_of(theirs),
            NOW,
        )

    def test_crop_not_found(self):
        theirs = Crop.objects.create(
            farm=self.other_farm, crop_type=self.crop.crop_type
        )
        self.assertRefused(
            listings.CROP_NOT_FOUND,
            "crop_id",
            "You have no such Crop.",
            listings.post,
            self.farmer,
            self.on(theirs),
            NOW,
        )

    def test_crop_has_no_type(self):
        crop = Crop.objects.create(farm=self.farm, crop_type=None)
        self.assertRefused(
            listings.CROP_HAS_NO_TYPE,
            "crop_id",
            "This crop has no crop type and cannot be listed.",
            listings.post,
            self.farmer,
            self.on(crop),
            NOW,
        )


class ListableCropTypeTests(ListingModuleTestBase):
    """A new Listing only of an approved crop type in an active Produce
    Category; the refusal names the field the crop type came from."""

    def proposal(self, status):
        return CropType.objects.create(
            crop_name="Kamote Tops",
            category="vegetable",
            proposal_status=status,
            proposed_by=self.farmer,
        )

    def test_crop_type_waiting(self):
        self.assertRefused(
            listings.CROP_TYPE_WAITING,
            "crop_type_id",
            "Kamote Tops can't be listed until Staff approve it.",
            listings.post,
            self.farmer,
            self.new_crop_of(self.proposal(CropType.Proposal.WAITING)),
            NOW,
        )

    def test_crop_type_rejected(self):
        crop = Crop.objects.create(
            farm=self.farm, crop_type=self.proposal(CropType.Proposal.REJECTED)
        )
        self.assertRefused(
            listings.CROP_TYPE_REJECTED,
            "crop_id",
            "Kamote Tops can't be listed: Staff did not approve it. Change the "
            "Crop's crop type to list it.",
            listings.post,
            self.farmer,
            self.on(crop),
            NOW,
        )

    def test_crop_type_not_supported(self):
        shiitake = CropType.objects.create(crop_name="Shiitake")
        self.assertRefused(
            listings.CROP_TYPE_NOT_SUPPORTED,
            "crop_type_id",
            "Shiitake can't be listed: Farm to Home sells fresh fruits, "
            "vegetables, grains and legumes only.",
            listings.post,
            self.farmer,
            self.new_crop_of(shiitake),
            NOW,
        )

    def test_category_retired(self):
        herbs = ProduceCategory.objects.create(
            slug="herb", name="Herbs", retired_at=timezone.now()
        )
        basil = CropType.objects.create(crop_name="Basil", category=herbs)
        self.assertRefused(
            listings.CATEGORY_RETIRED,
            "crop_type_id",
            "Basil can't be listed: Herbs takes no new Listings.",
            listings.refuse_unlistable,
            basil,
            "crop_type_id",
        )

    def test_listings_already_up_stay_changeable_when_the_category_retires(self):
        ProduceCategory.objects.filter(slug="vegetable").update(
            retired_at=timezone.now()
        )
        listing = listings.change(
            self.farmer, self.listing.pk, ListingChange(price_per_kg=Decimal("41")), NOW
        )
        self.assertEqual(listing.listing_price_per_kg, Decimal("41"))


class MapPinTests(ListingModuleTestBase):
    """One rule: a visible Listing needs a pinned Farm; a hidden one may
    wait (capstone ticket 48, Q30)."""

    def setUp(self):
        super().setUp()
        self.unpin()

    def test_farm_no_pin_for_a_new_crop(self):
        refused = self.assertRefused(
            listings.FARM_NO_PIN,
            "farm_id",
            FARM_HOLD,
            listings.post,
            self.farmer,
            self.new_listing(),
            NOW,
        )
        self.assertEqual(refused.farm.pk, self.farm.pk)  # for the SMS reply

    def test_farm_no_pin_for_an_existing_crop(self):
        self.assertRefused(
            listings.FARM_NO_PIN,
            "crop_id",
            FARM_HOLD,
            listings.post,
            self.farmer,
            self.on(self.crop),
            NOW,
        )

    def test_a_hidden_listing_may_wait_but_not_be_put_up(self):
        hidden = listings.post(self.farmer, self.new_listing(is_active=False), NOW)
        self.assertFalse(hidden.is_active)

        self.assertRefused(
            listings.FARM_NO_PIN,
            "is_active",
            FARM_HOLD,
            listings.change,
            self.farmer,
            hidden.pk,
            ListingChange(is_active=True),
            NOW,
        )

    def test_a_listing_already_up_keeps_changing(self):
        listing = listings.change(
            self.farmer,
            self.listing.pk,
            ListingChange(is_active=True, price_per_kg=Decimal("42")),
            NOW,
        )
        self.assertEqual(listing.listing_price_per_kg, Decimal("42"))


class ChangingTests(ListingModuleTestBase):
    def test_price_and_stock_change_together(self):
        listing = listings.change(
            self.farmer,
            self.listing.pk,
            ListingChange(
                price_per_kg=Decimal("45.50"),
                available_stock_kg=Decimal("80"),
                title="Big tomatoes",
                batch_number="",
                farmer_delivers=True,
            ),
            NOW,
        )
        listing.refresh_from_db()
        self.assertEqual(listing.listing_price_per_kg, Decimal("45.50"))
        self.assertEqual(listing.crop.price_per_kg, Decimal("45.50"))
        self.assertEqual(listing.crop.available_stock_kg, Decimal("80"))
        self.assertEqual(listing.listing_title, "Big tomatoes")
        self.assertTrue(listing.farmer_delivers)

    def test_a_check_writes_nothing(self):
        listings.check_change(
            self.farmer, self.listing.pk, ListingChange(price_per_kg=Decimal("1")), NOW
        )
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.listing_price_per_kg, Decimal("40.00"))

    def test_price_negative(self):
        self.assertRefused(
            listings.PRICE_NEGATIVE,
            "price_per_kg",
            NOT_NEGATIVE,
            listings.change,
            self.farmer,
            self.listing.pk,
            ListingChange(price_per_kg=Decimal("-1")),
            NOW,
        )

    def test_stock_negative(self):
        self.assertRefused(
            listings.STOCK_NEGATIVE,
            "available_stock_kg",
            NOT_NEGATIVE,
            listings.change,
            self.farmer,
            self.listing.pk,
            ListingChange(available_stock_kg=Decimal("-1")),
            NOW,
        )

    def test_listing_not_found(self):
        for change in (ListingChange(title="Mine"), listings.TAKE_DOWN):
            with self.subTest(change=change):
                self.assertRefused(
                    listings.LISTING_NOT_FOUND,
                    "listing_id",
                    "You have no such Listing.",
                    listings.change,
                    self.other_farmer,
                    self.listing.pk,
                    change,
                    NOW,
                )

    def test_take_down(self):
        listing = listings.take_down(self.farmer, self.listing.pk, NOW)
        self.assertFalse(listing.is_active)
        self.assertTrue(listings.TAKE_DOWN.takes_down_only())
        self.assertFalse(ListingChange(is_active=False, title="x").takes_down_only())


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class NewCommitmentTests(ListingModuleTestBase):
    """Posting and changing are New Commitments; taking down never asks."""

    def setUp(self):
        super().setUp()
        due = patch("businesses.new_commitments.due", return_value=[{"order_id": 1}])
        self.due = due.start()
        self.addCleanup(due.stop)

    def assertWaits(self, operation, *args):
        with self.assertRaises(NewCommitmentRefused) as caught:
            operation(*args)
        self.assertEqual(caught.exception.code, RATINGS_DUE)

    def test_posting_and_changing_wait(self):
        self.assertWaits(listings.post, self.farmer, self.new_listing(), NOW)
        self.assertWaits(listings.check_post, self.farmer, self.new_listing(), NOW)
        for change in (
            ListingChange(price_per_kg=Decimal("45")),
            ListingChange(available_stock_kg=Decimal("80")),
            ListingChange(is_active=True),
            ListingChange(is_active=False, title="Renamed"),
        ):
            with self.subTest(change=change):
                self.assertWaits(
                    listings.change, self.farmer, self.listing.pk, change, NOW
                )
        self.due.assert_called_with(self.farmer, NOW)  # asked at the stated time

    def test_taking_down_never_asks(self):
        listing = listings.change(
            self.farmer, self.listing.pk, ListingChange(is_active=False), NOW
        )
        self.assertFalse(listing.is_active)
        self.due.assert_not_called()

    def test_deleting_never_asks(self):
        listings.delete(self.farmer, self.listing.pk, NOW)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.deleted_at, NOW)
        self.due.assert_not_called()


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DeletingTests(ListingModuleTestBase):
    """Deleting a Listing (mobile-app asks ticket 01): taken down and marked
    deleted (a soft delete), so nothing chooses it again; its Orders carry on."""

    def test_delete_takes_it_down_and_marks_it_deleted(self):
        self.assertTrue(
            order_flow.orderable_listings(NOW).filter(pk=self.listing.pk).exists()
        )

        listing = listings.delete(self.farmer, self.listing.pk, NOW)

        self.assertEqual(listing.pk, self.listing.pk)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.is_active, 0)
        self.assertEqual(self.listing.deleted_at, NOW)
        self.assertFalse(
            listings.owned_listings(self.farmer).filter(pk=self.listing.pk).exists()
        )
        self.assertFalse(
            order_flow.orderable_listings(NOW).filter(pk=self.listing.pk).exists()
        )
        # The row stays: its Orders and their history still name it.
        self.assertTrue(MarketplaceListing.objects.filter(pk=self.listing.pk).exists())

    def test_a_deleted_listing_is_not_found_again(self):
        listings.delete(self.farmer, self.listing.pk, NOW)
        for operation, args in (
            (listings.delete, ()),
            (listings.take_down, ()),
            (listings.change, (ListingChange(is_active=True),)),
            (listings.change, (ListingChange(title="Back again"),)),
            (listings.check_change, (ListingChange(price_per_kg=Decimal("1")),)),
        ):
            with self.subTest(operation=operation.__name__, args=args):
                self.assertRefused(
                    listings.LISTING_NOT_FOUND,
                    "listing_id",
                    "You have no such Listing.",
                    operation,
                    self.farmer,
                    self.listing.pk,
                    *args,
                    NOW,
                )
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.is_active, 0)

    def test_another_farmers_listing_is_not_found(self):
        self.assertRefused(
            listings.LISTING_NOT_FOUND,
            "listing_id",
            "You have no such Listing.",
            listings.delete,
            self.other_farmer,
            self.listing.pk,
            NOW,
        )
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.is_active, 1)
        self.assertIsNone(self.listing.deleted_at)

    def test_a_deleted_listing_is_never_active(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            MarketplaceListing.objects.filter(pk=self.listing.pk).update(deleted_at=NOW)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class StockEntryTests(OrderFlowTestBase):
    """Adding stock goes through the Order lifecycle (``order_flow
    .enter_stock``), so accepted Preorders take their share first (Q31)."""

    def setUp(self):
        super().setUp()
        today = timezone.localdate()
        self.harvest_day = today + timedelta(days=30)
        self.future_crop = Crop.objects.create(
            farm=self.crop.farm, crop_type=self.crop.crop_type
        )
        calendar = CropCalendar.objects.create(
            crop=self.future_crop,
            pickup_address=self.farm_address,
            expected_quantity_kg=Decimal("100"),
            harvesting_start=self.harvest_day,
            harvesting_end=today + timedelta(days=40),
        )
        self.preorder_listing = MarketplaceListing.objects.create(
            crop=self.future_crop,
            calendar=calendar,
            listing_title="Next month's tomatoes",
            listing_price_per_kg=Decimal("30.00"),
            is_active=1,
        )

    def accepted_preorder(self, quantity):
        # Set-up only: the Buyer proposes and the Farmer accepts as usual.
        proposed = self.buyer_api.post(
            "/api/businesses/v3/orders/",
            {
                "listing_id": self.preorder_listing.pk,
                "quantity_kg": quantity,
                "agreed_price_per_kg": "30.00",
                "idempotency_key": str(uuid.uuid4()),
            },
            format="json",
        )
        self.assertEqual(proposed.status_code, 201, proposed.data)
        accepted = self.accept(proposed.data["order_id"], days=30)
        self.assertEqual(accepted.status_code, 200, accepted.data)

    def test_preorders_take_their_share_of_new_stock_first(self):
        self.accepted_preorder("50.00")
        self.accepted_preorder("30.00")

        with self.captureOnCommitCallbacks(execute=True):
            listing = listings.change(
                self.farmer,
                self.preorder_listing.pk,
                ListingChange(available_stock_kg=Decimal("100")),
                NOW,
            )

        self.assertEqual(listing.crop.available_stock_kg, Decimal("20.00"))
        self.future_crop.refresh_from_db()
        self.assertEqual(self.future_crop.available_stock_kg, Decimal("20.00"))
        self.assertEqual(self.future_crop.harvested_at, NOW)

    def test_the_lifecycle_is_imported_openly(self):
        self.assertIs(listings.enter_stock, order_flow.enter_stock)
