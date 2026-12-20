"""A harvest starts a Crop's Freshness (capstone ticket 01): the Farmer enters
harvested stock, or reports the Crop Stage harvesting or ready for delivery.
Seen through the Farmer's Listings over HTTP."""

import os
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.test import TestCase
from django.utils import timezone

from farmers.models import Crop, CropCalendar, CropType, MarketplaceListing
from farmers.test_crop_types import farmer_client

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class HarvestEntryTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        self.api, self.farm = farmer_client("harvest_farmer")
        self.tomato = CropType.objects.create(
            crop_name="Tomato", category="vegetable", base_shelf_life_days=7
        )
        self.crop = Crop.objects.create(
            farm=self.farm, crop_type=self.tomato, available_stock_kg=Decimal("0")
        )
        calendar = CropCalendar.objects.create(
            crop=self.crop, pickup_address=self.farm.address
        )
        self.listing = MarketplaceListing.objects.create(
            crop=self.crop,
            calendar=calendar,
            listing_title="Tomatoes",
            listing_price_per_kg=Decimal("40"),
            is_active=1,
        )

    def enter_stock(self, kg):
        response = self.api.patch(
            f"/api/farmers/listings/{self.listing.pk}/",
            {"available_stock_kg": kg},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        return response.json()

    def report_stage(self, stage):
        response = self.api.patch(
            f"/api/farmers/listings/{self.listing.pk}/calendar/",
            {"crop_stage": stage},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)

    def freshness(self):
        listed = self.api.get("/api/farmers/listings/").json()
        return next(item for item in listed if item["listing_id"] == self.listing.pk)[
            "freshness"
        ]

    def test_entering_harvested_stock_starts_the_freshness(self):
        before = timezone.now()
        entered = self.enter_stock("50")
        today = timezone.localdate()
        self.assertEqual(entered["freshness"]["level"], "fresh")
        self.assertEqual(entered["freshness"]["days_left"], 7)
        # A 7-day shelf life: on sale today and the 6 days after.
        self.assertEqual(
            self.freshness()["good_until"], (today + timedelta(days=6)).isoformat()
        )
        self.crop.refresh_from_db()
        self.assertGreaterEqual(self.crop.harvested_at, before)

    def harvested_days_ago(self, days):
        """Move the current harvest back in time, as if entered `days` ago."""
        self.crop.refresh_from_db()
        moved = {}
        for field in ("harvested_at", "expires_at", "stock_entered_at"):
            value = getattr(self.crop, field)
            moved[field] = value - timedelta(days=days) if value else None
        Crop.objects.filter(pk=self.crop.pk).update(**moved)

    def test_topping_up_or_selling_part_of_the_stock_keeps_the_harvest(self):
        self.enter_stock("50")
        self.harvested_days_ago(5)
        self.enter_stock("80")
        self.enter_stock("20")
        self.assertEqual(self.freshness()["level"], "use_soon")
        self.assertEqual(self.freshness()["days_left"], 2)

    def test_stock_entered_after_the_last_ran_out_starts_a_new_harvest(self):
        self.enter_stock("50")
        self.harvested_days_ago(5)
        self.enter_stock("0")
        self.assertEqual(self.freshness()["days_left"], 2)
        self.enter_stock("40")
        self.assertEqual(self.freshness()["level"], "fresh")
        self.assertEqual(self.freshness()["days_left"], 7)

    def test_reporting_the_harvest_starts_it_and_the_stock_entered_after_keeps_it(self):
        for stage in ("harvesting", "ready_for_delivery"):
            with self.subTest(stage=stage):
                Crop.objects.filter(pk=self.crop.pk).update(
                    harvested_at=None, expires_at=None, stock_entered_at=None
                )
                self.assertIsNone(self.freshness())
                self.report_stage(stage)
                self.harvested_days_ago(2)
                self.enter_stock("60")
                self.assertEqual(self.freshness()["days_left"], 5)

    def test_reporting_an_earlier_crop_stage_is_not_a_harvest(self):
        self.report_stage("growing")
        self.assertIsNone(self.freshness())

    def test_a_crop_type_with_no_shelf_life_gives_no_freshness(self):
        CropType.objects.filter(pk=self.tomato.pk).update(base_shelf_life_days=None)
        self.assertIsNone(self.enter_stock("50")["freshness"])
        self.crop.refresh_from_db()
        self.assertIsNotNone(self.crop.harvested_at)

    def test_a_new_crop_listed_with_stock_is_harvested_now(self):
        created = self.api.post(
            "/api/farmers/listings/",
            {
                "farm_id": self.farm.pk,
                "crop_type_id": self.tomato.pk,
                "title": "More tomatoes",
                "available_stock_kg": "30",
                "price_per_kg": "40",
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.json()["freshness"]["days_left"], 7)
