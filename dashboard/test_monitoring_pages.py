"""Capstone ticket 14: Staff monitor every Listing and the current
Consolidation Groups and Ready Loads, read-only, with a view permission the
Auditor group has."""

import os
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.contrib.auth.models import Group
from django.utils import timezone

from dashboard.test_needs_attention import staff_user
from dashboard.test_produce_pages import signed_in
from farmers import listings
from farmers.freshness import expires_at_for
from farmers.models import Crop, CropCalendar, CropType, MarketplaceListing
from movers.models import WeightThreshold
from movers.test_consolidation_groups import ConsolidationTestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PERMISSION = "farmers.view_marketplace_monitoring"
LISTINGS = "/dashboard/listings/"
CONSOLIDATION = "/dashboard/consolidation/"


class MonitoringTestBase(ConsolidationTestBase):
    """The v3 Order data (a Farm in Capas, Tarlac with one active Tomato
    Listing), and Staff with the view permission."""

    def setUp(self):
        super().setUp()
        self.staff_page = signed_in(staff_user("watcher", PERMISSION))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ListingsPageTests(MonitoringTestBase):
    def test_every_listing_shows_its_farm_crop_stock_price_freshness_and_state(self):
        now = timezone.now()
        Crop.objects.filter(pk=self.crop.pk).update(
            harvested_at=now, expires_at=now + timedelta(days=9)
        )
        page = self.staff_page.get(LISTINGS)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Tomatoes")
        self.assertContains(page, "V3 tomato")
        self.assertContains(page, "100 kg")
        self.assertContains(page, "₱40.00")
        self.assertContains(page, "(9 days left)")
        self.assertContains(page, '<span class="fth-badge tone-done">Active</span>')

    def test_the_freshness_names_the_last_good_day(self):
        # Ticket 23: harvested 7 days ago with 9 days' shelf life, so good
        # until tomorrow; harvested 3 days ago with 3, so good until yesterday.
        now = timezone.now()
        Crop.objects.filter(pk=self.crop.pk).update(
            harvested_at=now - timedelta(days=7),
            expires_at=expires_at_for(now - timedelta(days=7), 9),
        )
        page = self.staff_page.get(LISTINGS)
        self.assertContains(page, "Use soon · good until Tomorrow (2 days left)")
        Crop.objects.filter(pk=self.crop.pk).update(
            harvested_at=now - timedelta(days=3),
            expires_at=expires_at_for(now - timedelta(days=3), 3),
        )
        page = self.staff_page.get(LISTINGS)
        self.assertContains(page, "Past · was good until Yesterday")
        self.assertNotContains(page, "best-before")

    def test_a_preorder_listing_shows_its_room(self):
        crop = Crop.objects.create(
            farm=self.crop.farm, crop_type=self.crop.crop_type, available_stock_kg=0
        )
        today = timezone.localdate()
        calendar = CropCalendar.objects.create(
            crop=crop,
            expected_quantity_kg=Decimal("500"),
            harvesting_start=today + timedelta(days=30),
            harvesting_end=today + timedelta(days=40),
        )
        MarketplaceListing.objects.create(
            crop=crop,
            calendar=calendar,
            listing_title="Next harvest",
            listing_price_per_kg=Decimal("35.00"),
            is_active=1,
        )
        page = self.staff_page.get(LISTINGS)
        self.assertContains(page, "Next harvest")
        self.assertContains(page, "Preorder: 400 kg room")

    def test_filters_by_state_crop_type_province_and_search(self):
        okra = CropType.objects.create(crop_name="Okra", category="vegetable")
        crop = Crop.objects.create(
            farm=self.crop.farm, crop_type=okra, available_stock_kg=Decimal("5")
        )
        MarketplaceListing.objects.create(
            crop=crop,
            listing_title="Old okra",
            listing_price_per_kg=Decimal("20.00"),
            is_active=0,
        )
        for params, shown, hidden in (
            ({"status": "inactive"}, "Old okra", "Tomatoes"),
            ({"status": "active"}, "Tomatoes", "Old okra"),
            ({"crop_type": okra.pk}, "Old okra", "Tomatoes"),
            ({"q": "okra"}, "Old okra", "Tomatoes"),
            ({"province": "Tarlac"}, "Tomatoes", "No Listings match"),
            ({"province": "Bataan"}, "No Listings match", "Tomatoes"),
        ):
            with self.subTest(params):
                page = self.staff_page.get(LISTINGS, params)
                self.assertContains(page, shown)
                self.assertNotContains(page, hidden)

    def test_a_deleted_listing_shows_as_deleted(self):
        # Mobile-app asks ticket 01: the Farmer deleted it; Staff still see it.
        listings.delete(self.farmer, self.listing.pk)
        for params in ({}, {"status": "inactive"}):
            with self.subTest(params):
                page = self.staff_page.get(LISTINGS, params)
                self.assertContains(page, "Tomatoes")
                self.assertContains(
                    page, '<span class="fth-badge tone-ended">Deleted</span>'
                )
                self.assertNotContains(page, "Not active</span>")
        page = self.staff_page.get(LISTINGS, {"status": "active"})
        self.assertContains(page, "No Listings match")

    def test_the_list_is_paginated(self):
        MarketplaceListing.objects.bulk_create(
            MarketplaceListing(
                crop=self.crop,
                listing_title=f"Batch {number}",
                listing_price_per_kg=Decimal("40.00"),
                is_active=1,
            )
            for number in range(55)
        )
        page = self.staff_page.get(LISTINGS)
        self.assertContains(page, "Page 1 of 2")
        self.assertContains(self.staff_page.get(LISTINGS, {"page": 2}), "Page 2 of 2")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ConsolidationPageTests(MonitoringTestBase):
    def test_staff_see_suggested_groups_ready_loads_and_groups_movers_chose(self):
        WeightThreshold.objects.create(province="Pampanga", threshold_kg="30.00")
        light = [self.order(kg="5.00", days=1), self.order(kg="5.00", days=2)]
        heavy = [self.order(kg="20.00", days=6), self.order(kg="20.00", days=7)]
        page = self.staff_page.get(CONSOLIDATION)
        self.assertEqual(page.status_code, 200)
        text = page.content.decode()
        for order_id in light + heavy:
            self.assertIn(f"#{order_id}", text)
        ready = '<span class="fth-badge tone-done">Ready Load</span>'
        self.assertContains(page, ready, count=1, html=False)
        self.assertContains(page, "Needs 20 kg more")
        self.assertContains(page, "San Fernando, Pampanga")
        self.assertContains(page, "No Mover chose it yet")
        self.assertEqual(self.choose_group(heavy).status_code, 201)
        page = self.staff_page.get(CONSOLIDATION)
        self.assertContains(page, "Chosen by Haul Co")
        self.assertContains(page, "No Mover chose it yet", count=1)

    def test_nothing_to_show_says_so(self):
        self.assertContains(
            self.staff_page.get(CONSOLIDATION), "No Consolidation Groups"
        )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class MonitoringAccessTests(MonitoringTestBase):
    def test_staff_without_the_permission_get_403_and_the_pages_are_read_only(self):
        other = signed_in(staff_user("rate_clerk", "businesses.manage_rate_card"))
        for url in (LISTINGS, CONSOLIDATION):
            with self.subTest(url):
                self.assertEqual(other.get(url).status_code, 403)
                self.assertEqual(self.staff_page.post(url, {}).status_code, 405)

    def test_the_auditor_group_has_the_view_permission(self):
        auditor = Group.objects.get(name="Auditor")
        codenames = auditor.permissions.values_list("codename", flat=True)
        self.assertIn("view_marketplace_monitoring", codenames)
