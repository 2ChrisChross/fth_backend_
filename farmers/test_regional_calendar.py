"""The regional crop calendar (capstone ticket 08): Staff keep typical
planting, harvest and availability months per crop type for Central Luzon;
Farmers read them when planning, and Buyers see the season on Preorder
Listings. Informational only, never a guarantee of yield."""

import os
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.test import TestCase
from django.utils import timezone

from businesses.test_orders_v3 import OrderFlowTestBase
from farmers.models import (
    Crop,
    CropCalendar,
    CropType,
    MarketplaceListing,
    RegionalSeason,
)
from farmers.test_crop_types import farmer_client

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
DISCLAIMER = (
    "Typical seasons in Central Luzon, for planning only: not a guarantee of yield."
)


def season(crop_type, area, harvest, **months):
    return RegionalSeason.objects.create(
        crop_type=crop_type,
        area=area,
        harvest_from_month=harvest[0],
        harvest_to_month=harvest[1],
        source=months.pop("source", "DA Region III"),
        **months,
    )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class CropTypeCalendarTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        self.api, _ = farmer_client("calendar_farmer")
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")

    def calendar(self, crop_type_id):
        return self.api.get(f"/api/farmers/crop-types/{crop_type_id}/calendar/")

    def test_a_crop_types_seasons_with_their_months_and_a_sentence_each(self):
        dry = season(
            self.tomato,
            "Pampanga",
            (1, 4),
            planting_from_month=10,
            planting_to_month=11,
            available_from_month=1,
            available_to_month=5,
            note="Lowland, dry season",
        )
        wet = season(self.tomato, "Nueva Ecija", (7, 7))
        found = self.calendar(self.tomato.pk)
        self.assertEqual(found.status_code, 200)
        data = found.json()
        self.assertEqual(data["crop_type_id"], self.tomato.pk)
        self.assertEqual(data["disclaimer"], DISCLAIMER)
        self.assertEqual(
            data["seasons"][0],
            {
                "season_id": dry.pk,
                "area": "Pampanga",
                "planting": {"from_month": 10, "to_month": 11},
                "harvest": {"from_month": 1, "to_month": 4},
                "available": {"from_month": 1, "to_month": 5},
                "note": "Lowland, dry season",
                "source": "DA Region III",
                "summary": "Tomato is usually planted in Pampanga from October to "
                "November and harvested from January to April.",
                "availability": "Usually available from January to May (Pampanga).",
            },
        )
        second = data["seasons"][1]
        self.assertEqual(second["season_id"], wet.pk)
        self.assertIsNone(second["planting"])
        self.assertEqual(second["available"], {"from_month": 7, "to_month": 7})
        self.assertEqual(
            second["summary"], "Tomato is usually harvested in Nueva Ecija in July."
        )

    def test_a_crop_type_with_no_seasons_has_an_empty_calendar(self):
        self.assertEqual(self.calendar(self.tomato.pk).json()["seasons"], [])

    def test_an_unknown_crop_type_is_not_found(self):
        self.assertEqual(self.calendar(999999).status_code, 404)

    def test_a_season_across_the_new_year_reads_in_order(self):
        season(self.tomato, "Tarlac", (11, 2))
        self.assertEqual(
            self.calendar(self.tomato.pk).json()["seasons"][0]["summary"],
            "Tomato is usually harvested in Tarlac from November to February.",
        )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class PreorderSeasonTests(OrderFlowTestBase):
    """Buyers see the season on Preorder Listings, the one whose harvest
    months include the Listing's harvest."""

    def setUp(self):
        super().setUp()
        start = timezone.localdate() + timedelta(days=30)
        self.crop_type = self.crop.crop_type
        crop = Crop.objects.create(farm=self.crop.farm, crop_type=self.crop_type)
        calendar = CropCalendar.objects.create(
            crop=crop,
            pickup_address=self.farm_address,
            expected_quantity_kg=Decimal("100"),
            harvesting_start=start,
            harvesting_end=start + timedelta(days=10),
        )
        self.preorder = MarketplaceListing.objects.create(
            crop=crop,
            calendar=calendar,
            listing_title="Next month's tomatoes",
            listing_price_per_kg=Decimal("30.00"),
            is_active=1,
        )
        self.month = start.month

    def feed(self):
        listed = self.buyer_api.get("/api/businesses/v3/listings/").json()
        return {item["listing_id"]: item for item in listed}

    def test_a_preorder_listing_shows_the_season_of_its_harvest(self):
        other = self.month % 12 + 1
        season(self.crop_type, "Bulacan", (other, other))
        season(self.crop_type, "Pampanga", (self.month, self.month))
        found = self.feed()
        regional = found[self.preorder.pk]["regional_season"]
        self.assertEqual(regional["area"], "Pampanga")
        self.assertIn("Usually available", regional["availability"])
        self.assertIsNone(found[self.listing.pk]["regional_season"])

    def test_a_preorder_with_no_season_of_its_crop_type_has_none(self):
        self.assertIsNone(self.feed()[self.preorder.pk]["regional_season"])
