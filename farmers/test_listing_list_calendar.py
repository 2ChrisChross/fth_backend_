"""Each item of ``GET /api/farmers/listings/`` carries its ``calendar``
(mobile-app asks ticket 02): exactly the body ``listings/{id}/calendar/``
answers, so the app need not call that route once per Listing, and the
Listings list asks the database the same number of times however many
Listings there are."""

from datetime import date
from decimal import Decimal
from unittest import skipUnless

from django.db import connection
from django.test.utils import CaptureQueriesContext

from businesses.test_orders_v3 import RUN_DATABASE_TESTS, OrderFlowTestBase
from farmers.crop_stages import stage_orderings
from farmers.models import Crop, CropCalendar, MarketplaceListing

LISTINGS = "/api/farmers/listings/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ListingsCarryTheirCalendarTests(OrderFlowTestBase):
    def add_listing(self, number, calendar=True):
        planned = None
        if calendar:
            planned = CropCalendar.objects.create(
                crop=self.crop,
                pickup_address=self.farm_address,
                land_preparation_start=date(2027, 1, number),
                land_preparation_end=date(2027, 1, number + 1),
                planting_start=date(2027, 2, number),
                planting_end=date(2027, 2, number + 2),
                harvesting_start=date(2027, 4, number),
                harvesting_end=date(2027, 4, number + 3),
                packing_duration_days=number,
                expected_quantity_kg=Decimal(f"{number}00.50"),
                preorder_lead_time_days=7,
                calendar_status=stage_orderings().get("growing", 2),
            )
        return MarketplaceListing.objects.create(
            crop=self.crop,
            calendar=planned,
            listing_title=f"Batch {number}",
            listing_price_per_kg=Decimal("40.00"),
            is_active=1,
        )

    def items(self, **params):
        response = self.farmer_api.get(LISTINGS, params)
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        return data["results"] if isinstance(data, dict) else data

    def test_each_item_carries_the_per_listing_calendar(self):
        self.add_listing(3)
        self.add_listing(5)
        self.add_listing(7, calendar=False)  # every field null, as the route
        items = self.items()
        self.assertEqual(len(items), 4)
        for item in items:
            with self.subTest(listing=item["listing_id"]):
                route = self.farmer_api.get(f"{LISTINGS}{item['listing_id']}/calendar/")
                self.assertEqual(route.status_code, 200)
                self.assertEqual(item["calendar"], route.json())
        stocked = next(item for item in items if item["title"] == "Batch 5")
        self.assertEqual(stocked["calendar"]["planting_start"], "2027-02-05")
        self.assertEqual(stocked["calendar"]["expected_quantity_kg"], "500.50")
        self.assertEqual(stocked["calendar"]["crop_stage"], "growing")
        self.assertEqual(stocked["calendar_id"], stocked["calendar"]["calendar_id"])
        bare = next(item for item in items if item["title"] == "Batch 7")
        self.assertEqual(set(bare["calendar"].values()), {None})

    def test_the_list_keeps_every_field_it_had(self):
        (item,) = self.items()
        self.assertEqual(
            set(item) - {"calendar"},
            {
                "listing_id",
                "farm_id",
                "crop_id",
                "crop_type_id",
                "crop_name",
                "batch_number",
                "title",
                "available_stock_kg",
                "price_per_kg",
                "is_active",
                "farmer_delivers",
                "calendar_id",
                "image_url",
                "freshness",
            },
        )

    def test_paginated_items_carry_it_too(self):
        self.add_listing(3)
        items = self.items(limit=1, offset=1)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["calendar"]["planting_start"], "2027-02-03")

    def test_a_calendar_of_another_crop_is_null(self):
        # A data inconsistency: the per-Listing route answers 400 for it.
        other_crop = Crop.objects.create(farm=self.crop.farm)
        stray = CropCalendar.objects.create(crop=other_crop)
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(calendar=stray)
        route = self.farmer_api.get(f"{LISTINGS}{self.listing.pk}/calendar/")
        self.assertEqual(route.status_code, 400)
        (item,) = self.items()
        self.assertIsNone(item["calendar"])

    def test_the_number_of_queries_does_not_grow_with_the_listings(self):
        self.add_listing(1)
        with CaptureQueriesContext(connection) as few:
            self.assertEqual(len(self.items()), 2)
        for number in range(2, 8):
            self.add_listing(number, calendar=number % 3 != 0)
        with CaptureQueriesContext(connection) as many:
            self.assertEqual(len(self.items()), 8)
        self.assertEqual(len(many), len(few), [q["sql"] for q in many])
