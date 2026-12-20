"""Reference Prices in the Farmer's pricing (capstone ticket 03): the latest
one Staff recorded for the Crop's type, beside the cost-based suggestion,
flagged when it is old. A reference, not a set price."""

import os
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.test import TestCase, override_settings
from django.utils import timezone

from farmers.models import (
    Crop,
    CropCalendar,
    CropType,
    MarketplaceListing,
    ReferencePrice,
)
from farmers.test_crop_types import farmer_client

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ReferencePriceInPricingTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        self.api, farm = farmer_client("pricing_farmer")
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.mango = CropType.objects.create(crop_name="Mango", category="fruit")
        crop = Crop.objects.create(farm=farm, crop_type=self.tomato)
        calendar = CropCalendar.objects.create(crop=crop, pickup_address=farm.address)
        self.listing = MarketplaceListing.objects.create(
            crop=crop, calendar=calendar, listing_title="Tomatoes", is_active=1
        )

    def record(self, crop_type, days_ago, low, high, **fields):
        return ReferencePrice.objects.create(
            crop_type=crop_type,
            low_price_per_kg=Decimal(low),
            high_price_per_kg=Decimal(high),
            market=fields.pop("market", "Balintawak Market, Quezon City"),
            observed_on=timezone.localdate() - timedelta(days=days_ago),
            source=fields.pop("source", "DA Bantay Presyo"),
            **fields,
        )

    def reference(self):
        response = self.api.get(f"/api/farmers/listings/{self.listing.pk}/pricing/")
        self.assertEqual(response.status_code, 200, response.data)
        return response.json()["reference_price"]

    def test_the_latest_reference_price_for_the_crop_type_is_shown(self):
        self.record(self.tomato, 9, "30.00", "45.00", market="Old market")
        self.record(self.tomato, 2, "40.00", "55.00")
        self.record(self.mango, 0, "90.00", "120.00")
        self.assertEqual(
            self.reference(),
            {
                "low": "40.00",
                "high": "55.00",
                "market": "Balintawak Market, Quezon City",
                "observed_on": (timezone.localdate() - timedelta(days=2)).isoformat(),
                "source": "DA Bantay Presyo",
                "is_old": False,
            },
        )

    def test_a_retired_reference_price_is_not_shown(self):
        self.record(self.tomato, 5, "30.00", "45.00")
        self.record(self.tomato, 1, "60.00", "70.00", retired_at=timezone.now())
        self.assertEqual(self.reference()["low"], "30.00")

    def test_a_reference_price_older_than_14_days_is_marked_old(self):
        self.record(self.tomato, 14, "30.00", "45.00")
        self.assertFalse(self.reference()["is_old"])
        ReferencePrice.objects.update(
            observed_on=timezone.localdate() - timedelta(days=15)
        )
        self.assertTrue(self.reference()["is_old"])

    @override_settings(REFERENCE_PRICE_OLD_AFTER_DAYS=3)
    def test_the_age_at_which_it_is_old_is_a_setting(self):
        self.record(self.tomato, 4, "30.00", "45.00")
        self.assertTrue(self.reference()["is_old"])

    def test_with_none_recorded_there_is_no_reference_price(self):
        self.record(self.mango, 1, "90.00", "120.00")
        self.assertIsNone(self.reference())

    def test_setting_the_markup_answers_with_the_reference_price_too(self):
        self.record(self.tomato, 1, "40.00", "55.00")
        response = self.api.patch(
            f"/api/farmers/listings/{self.listing.pk}/pricing/",
            {"markup_per_kg": "5.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.json()["reference_price"]["high"], "55.00")
