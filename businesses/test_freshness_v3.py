"""Freshness where Buyers and Movers see the produce (capstone tickets 01 and
23): on
v3 Listings, on the Buyer's and the Farmer's v3 Orders and on the Mover's
Deliveries. An Order keeps the Freshness of the harvest its stock came from."""

import os
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.utils import timezone

from farmers.freshness import expires_at_for
from farmers.models import Crop, CropCalendar, CropType, MarketplaceListing
from movers.test_trips_v3 import TripsV3TestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FreshnessOnV3Tests(TripsV3TestBase):
    def setUp(self):
        super().setUp()
        CropType.objects.filter(pk=self.crop.crop_type_id).update(
            base_shelf_life_days=7
        )
        self.harvest(days_ago=1)

    def harvest(self, days_ago):
        """The Crop's current harvest, `days_ago` days ago."""
        harvested = timezone.now() - timedelta(days=days_ago)
        Crop.objects.filter(pk=self.crop.pk).update(
            harvested_at=harvested,
            expires_at=expires_at_for(harvested, 7),
            stock_entered_at=harvested,
        )

    def good_until(self, days_on):
        return (timezone.localdate() + timedelta(days=days_on)).isoformat()

    def feed(self):
        listed = self.buyer_api.get("/api/businesses/v3/listings/").json()
        return {item["listing_id"]: item for item in listed}

    def test_v3_listings_show_the_freshness_of_the_harvest(self):
        freshness = self.feed()[self.listing.pk]["freshness"]
        self.assertEqual((freshness["level"], freshness["days_left"]), ("fresh", 6))
        # Harvested yesterday with a 7-day shelf life: good until 5 days on.
        self.assertEqual(
            freshness["good_until"],
            (timezone.localdate() + timedelta(days=5)).isoformat(),
        )
        self.assertEqual(
            freshness["best_before"],
            (timezone.localdate() + timedelta(days=6)).isoformat(),
        )

    def test_a_harvest_past_its_last_good_day_is_not_offered(self):
        self.harvest(days_ago=7)
        self.assertNotIn(self.listing.pk, self.feed())
        self.assertNotEqual(self.propose().status_code, 201)

    def test_a_listing_with_no_harvest_time_has_no_freshness(self):
        Crop.objects.filter(pk=self.crop.pk).update(harvested_at=None, expires_at=None)
        self.assertIsNone(self.feed()[self.listing.pk]["freshness"])

    def test_orders_keep_the_freshness_of_the_harvest_they_were_accepted_from(self):
        order_id = self.accepted_order()
        url = f"v3/orders/{order_id}/"
        for api, base in (
            (self.buyer_api, "/api/businesses/"),
            (self.farmer_api, "/api/farmers/"),
        ):
            with self.subTest(base=base):
                freshness = api.get(base + url).json()["freshness"]
                self.assertEqual(freshness["days_left"], 6)
                self.assertEqual(freshness["good_until"], self.good_until(5))
        # A later harvest of the same Crop is not this Order's produce.
        self.harvest(days_ago=0)
        freshness = self.buyer_api.get("/api/businesses/" + url).json()["freshness"]
        self.assertEqual(freshness["days_left"], 6)

    def test_movers_see_the_freshness_on_open_and_chosen_deliveries(self):
        order_id = self.accepted_order()
        open_deliveries = self.haul_api.get("/api/movers/open-deliveries/").json()
        found = next(item for item in open_deliveries if item["order_id"] == order_id)
        self.assertEqual(found["freshness"]["level"], "fresh")
        self.assertEqual(found["freshness"]["good_until"], self.good_until(5))
        chose = self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(chose.status_code, 201, chose.data)
        chosen = self.haul_api.get("/api/movers/v3/deliveries/").json()
        found = next(item for item in chosen if item["order_id"] == order_id)
        self.assertEqual(found["freshness"]["days_left"], 6)
        self.assertEqual(found["freshness"]["good_until"], self.good_until(5))

    def test_a_preorder_takes_the_freshness_of_the_harvest_that_fills_it(self):
        today = timezone.localdate()
        crop = Crop.objects.create(farm=self.crop.farm, crop_type=self.crop.crop_type)
        calendar = CropCalendar.objects.create(
            crop=crop,
            pickup_address=self.farm_address,
            expected_quantity_kg=Decimal("100"),
            harvesting_start=today + timedelta(days=2),
            harvesting_end=today + timedelta(days=9),
        )
        listing = MarketplaceListing.objects.create(
            crop=crop,
            calendar=calendar,
            listing_title="Next week's tomatoes",
            listing_price_per_kg=Decimal("30.00"),
            is_active=1,
        )
        proposed = self.buyer_api.post(
            "/api/businesses/v3/orders/",
            {
                "listing_id": listing.pk,
                "quantity_kg": "10.00",
                "agreed_price_per_kg": "30.00",
                "idempotency_key": str(uuid.uuid4()),
            },
            format="json",
        )
        self.assertEqual(proposed.status_code, 201, proposed.data)
        order_id = proposed.data["order_id"]
        accepted = self.farmer_api.post(
            f"/api/farmers/v3/orders/{order_id}/accept/",
            {"pickup_date": (today + timedelta(days=3)).isoformat()},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200, accepted.data)
        url = f"/api/businesses/v3/orders/{order_id}/"
        self.assertIsNone(self.buyer_api.get(url).json()["freshness"])
        entered = self.farmer_api.patch(
            f"/api/farmers/listings/{listing.pk}/",
            {"available_stock_kg": "50"},
            format="json",
        )
        self.assertEqual(entered.status_code, 200, entered.data)
        self.assertEqual(self.buyer_api.get(url).json()["freshness"]["days_left"], 7)
