"""Capstone ticket 06: a Buyer narrows and sorts the v3 Listings they browse."""

import os
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from businesses.test_orders_v3 import OrderFlowTestBase
from farmers.freshness import expires_at_for
from farmers.models import (
    Crop,
    CropCalendar,
    CropType,
    MarketplaceListing,
    ProduceCategory,
)
from farmers.test_crop_types import without_seeded_crop_types
from shared.models import Address

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
URL = "/api/businesses/v3/listings/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class BrowseFilterTests(OrderFlowTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # Each test lists its own Listings.
        MarketplaceListing.objects.filter(pk=cls.listing.pk).update(is_active=0)
        # Each test names its own Crop Types, not the seeded Region III ones
        # (ticket 44).
        without_seeded_crop_types()

    def crop_type(self, name, category):
        crop_type, _ = CropType.objects.get_or_create(
            crop_name=name, defaults={"category": category}
        )
        return crop_type

    def listed_crop(
        self,
        name="Okra",
        category="vegetable",
        price="40.00",
        stock="100",
        province="Pampanga",
        town="City of Angeles",
        harvest=None,
        expected="100",
    ):
        """An active Listing of ``name``. With ``harvest`` (start and end
        days from today) it is a Preorder Listing of ``expected`` kg."""
        address = Address.objects.create(
            street_address="Farm road",
            municipality_city=town,
            province=province,
            gps_coordinates="15.1450, 120.5887",
        )
        crop = Crop.objects.create(
            farm=self.crop.farm,
            crop_type=self.crop_type(name, category),
            available_stock_kg=None if harvest else Decimal(stock),
        )
        today = timezone.localdate()
        calendar = CropCalendar.objects.create(
            crop=crop,
            pickup_address=address,
            expected_quantity_kg=Decimal(expected) if harvest else None,
            harvesting_start=today + timedelta(days=harvest[0]) if harvest else None,
            harvesting_end=today + timedelta(days=harvest[1]) if harvest else None,
        )
        return MarketplaceListing.objects.create(
            crop=crop,
            calendar=calendar,
            listing_title=name,
            listing_price_per_kg=Decimal(price),
            is_active=1,
            created_at=timezone.now(),
        ).pk

    def listed(self, **params):
        response = self.buyer_api.get(URL, params)
        self.assertEqual(response.status_code, 200, response.data)
        return [item["listing_id"] for item in response.data]

    def refused(self, **params):
        response = self.buyer_api.get(URL, params)
        self.assertEqual(response.status_code, 400, response.data)
        return response.data

    def test_category_keeps_listings_of_that_produce_category(self):
        okra = self.listed_crop("Okra", "vegetable")
        mango = self.listed_crop("Mango", "fruit")
        rice = self.listed_crop("Rice", "grain")
        self.assertEqual(self.listed(category="fruit"), [mango])
        self.assertEqual(self.listed(category="vegetable"), [okra])
        self.assertEqual(self.listed(), [okra, mango, rice])
        self.assertIn("category", self.refused(category="meat"))

    def test_category_takes_any_active_produce_category_staff_added(self):
        herbs = ProduceCategory.objects.create(slug="herb", name="Herbs")
        basil = self.listed_crop("Basil", herbs)
        self.listed_crop("Okra", "vegetable")
        self.assertEqual(self.listed(category="herb"), [basil])
        herbs.retired_at = timezone.now()
        herbs.save()
        self.assertEqual(
            self.refused(category="herb"),
            {"category": ['"herb" is not a valid choice.']},
        )

    def test_produce_categories_lists_every_active_one_by_name(self):
        ProduceCategory.objects.create(slug="herb", name="Herbs")
        ProduceCategory.objects.create(
            slug="spice", name="Spices", retired_at=timezone.now()
        )
        listed = self.buyer_api.get("/api/businesses/v3/produce-categories/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(
            listed.data,
            [
                {"category": "fruit", "category_name": "Fruit"},
                {"category": "grain", "category_name": "Grain"},
                {"category": "herb", "category_name": "Herbs"},
                {"category": "legume", "category_name": "Legume"},
                # Seeded with the Region III Crop Types (ticket 44).
                {"category": "nut", "category_name": "Nuts"},
                {"category": "vegetable", "category_name": "Vegetable"},
            ],
        )

    def test_crop_type_id_keeps_listings_of_that_crop_type(self):
        okra = self.listed_crop("Okra")
        self.listed_crop("Mango", "fruit")
        okra_again = self.listed_crop("Okra", price="30.00")
        okra_type = CropType.objects.get(crop_name="Okra")
        self.assertEqual(self.listed(crop_type_id=okra_type.pk), [okra, okra_again])
        unknown = CropType.objects.order_by("-pk").first().pk + 1
        for value in (unknown, "okra"):
            with self.subTest(value):
                self.assertIn("crop_type_id", self.refused(crop_type_id=value))

    def test_a_proposed_crop_type_is_no_filter_choice(self):
        """Ticket 43: a Farmer's Proposed Crop Type, waiting or rejected, is
        unknown to Buyers."""
        for status in (CropType.Proposal.WAITING, CropType.Proposal.REJECTED):
            proposed = CropType.objects.create(
                crop_name=f"Kamote Tops {status}",
                category="vegetable",
                proposal_status=status,
            )
            with self.subTest(status):
                self.assertEqual(
                    [
                        str(error)
                        for error in self.refused(crop_type_id=proposed.pk)[
                            "crop_type_id"
                        ]
                    ],
                    ["No crop type has this id."],
                )

    def test_province_keeps_listings_collected_in_that_region_iii_province(self):
        angeles = self.listed_crop(province="Pampanga", town="City of Angeles")
        tarlac = self.listed_crop(province="Tarlac", town="City of Tarlac")
        # No pickup address on the calendar: the Farm's address counts, as
        # for farm_area.
        at_the_farm = self.listed_crop()
        CropCalendar.objects.filter(marketplace_listings=at_the_farm).update(
            pickup_address=None
        )
        Address.objects.filter(pk=self.farm_address.pk).update(
            province="Tarlac", municipality_city="Capas"
        )
        self.assertEqual(self.listed(province="Pampanga"), [angeles])
        self.assertEqual(self.listed(province="tarlac"), [tarlac, at_the_farm])
        self.assertIn("province", self.refused(province="Cebu"))

    def test_municipality_city_keeps_listings_collected_in_that_town(self):
        angeles = self.listed_crop(province="Pampanga", town="City of Angeles")
        self.listed_crop(province="Pampanga", town="Porac")
        # San Antonio is a town in Nueva Ecija and in Zambales.
        nueva_ecija = self.listed_crop(province="Nueva Ecija", town="San Antonio")
        zambales = self.listed_crop(province="Zambales", town="San Antonio")
        self.assertEqual(self.listed(municipality_city="City of Angeles"), [angeles])
        self.assertEqual(
            self.listed(municipality_city="San Antonio"), [nueva_ecija, zambales]
        )
        self.assertEqual(
            self.listed(municipality_city="San Antonio", province="Zambales"),
            [zambales],
        )
        self.assertIn("municipality_city", self.refused(municipality_city="Cebu City"))
        # A town in another province than the one asked for names nothing.
        refused = self.refused(municipality_city="Porac", province="Tarlac")
        self.assertIn("municipality_city", refused)

    def test_kind_keeps_listings_with_stock_or_preorder_listings(self):
        in_stock = self.listed_crop()
        preorder = self.listed_crop(harvest=(3, 10))
        self.assertEqual(self.listed(kind="available"), [in_stock])
        self.assertEqual(self.listed(kind="preorder"), [preorder])
        self.assertIn("kind", self.refused(kind="stock"))

    def test_min_kg_keeps_listings_with_that_much_stock_or_preorder_room(self):
        small = self.listed_crop(stock="20")
        large = self.listed_crop(stock="100")
        # 80% of the expected 100 kg takes Preorders; 30 kg are accepted.
        preorder = self.listed_crop(harvest=(1, 10), expected="100")
        proposed = self.propose(quantity="30.00", listing_id=preorder)
        self.assertEqual(proposed.status_code, 201, proposed.data)
        accepted = self.accept(proposed.data["order_id"], days=3)
        self.assertEqual(accepted.status_code, 200, accepted.data)
        self.assertEqual(self.listed(min_kg="20"), [small, large, preorder])
        self.assertEqual(self.listed(min_kg="50"), [large, preorder])
        self.assertEqual(self.listed(min_kg="50.01"), [large])
        for value in ("-1", "lots"):
            with self.subTest(value):
                self.assertIn("min_kg", self.refused(min_kg=value))

    def test_max_price_keeps_listings_priced_at_most_that_per_kg(self):
        cheap = self.listed_crop(price="25.00")
        middle = self.listed_crop(price="40.00")
        self.listed_crop(price="40.01")
        self.assertEqual(self.listed(max_price="40"), [cheap, middle])
        self.assertEqual(self.listed(max_price="24.99"), [])
        for value in ("-5", "cheap"):
            with self.subTest(value):
                self.assertIn("max_price", self.refused(max_price=value))

    def day(self, days):
        return (timezone.localdate() + timedelta(days=days)).isoformat()

    def test_harvest_from_and_to_keep_preorders_harvested_in_that_range(self):
        self.listed_crop()  # stock to order now: no harvest ahead
        soon = self.listed_crop(harvest=(1, 4))
        middle = self.listed_crop(harvest=(5, 9))
        late = self.listed_crop(harvest=(12, 20))
        # A harvest window that overlaps the range counts.
        self.assertEqual(self.listed(harvest_from=self.day(5)), [middle, late])
        self.assertEqual(self.listed(harvest_to=self.day(4)), [soon])
        self.assertEqual(
            self.listed(harvest_from=self.day(4), harvest_to=self.day(12)),
            [soon, middle, late],
        )
        self.assertEqual(
            self.listed(harvest_from=self.day(10), harvest_to=self.day(11)), []
        )
        refused = self.refused(harvest_from=self.day(9), harvest_to=self.day(5))
        self.assertIn("harvest_to", refused)
        self.assertIn("harvest_from", self.refused(harvest_from="next week"))
        # Listings with stock have no harvest ahead to filter by.
        refused = self.refused(kind="available", harvest_to=self.day(4))
        self.assertIn("harvest_to", refused)

    def harvested(self, listing_id, days_ago, shelf_life=9):
        moment = timezone.now() - timedelta(days=days_ago)
        Crop.objects.filter(marketplace_listings=listing_id).update(
            harvested_at=moment, expires_at=expires_at_for(moment, shelf_life)
        )

    def test_freshness_fresh_keeps_listings_whose_harvest_is_estimated_fresh(self):
        fresh = self.listed_crop()
        self.harvested(fresh, days_ago=1)  # 8 of 9 days left
        use_soon = self.listed_crop()
        self.harvested(use_soon, days_ago=7)  # 2 of 9 days left
        self.listed_crop()  # no harvest time, so no Freshness
        self.listed_crop(harvest=(2, 6))  # a Preorder: not harvested yet
        self.assertEqual(self.listed(freshness="fresh"), [fresh])
        for value in ("use_soon", "past", "FRESH"):
            with self.subTest(value):
                self.assertIn("freshness", self.refused(freshness=value))

    def test_sort_orders_by_price_newest_or_harvest(self):
        a = self.listed_crop(price="30.00")
        b = self.listed_crop(price="50.00", harvest=(8, 12))
        c = self.listed_crop(price="20.00")
        d = self.listed_crop(price="40.00", harvest=(2, 5))
        self.harvested(a, days_ago=3)
        self.harvested(c, days_ago=1)
        MarketplaceListing.objects.filter(pk=c).update(
            created_at=timezone.now() - timedelta(days=30)
        )
        for sort, expected in (
            (None, [a, b, c, d]),
            ("price", [c, a, d, b]),
            ("-price", [b, d, a, c]),
            # Newest Listing first.
            ("newest", [d, b, a, c]),
            # Ready soonest: stock now (the latest harvest first), then
            # Preorders by the start of their harvest.
            ("harvest", [c, a, d, b]),
        ):
            with self.subTest(sort):
                params = {"sort": sort} if sort else {}
                self.assertEqual(self.listed(**params), expected)
        self.assertIn("sort", self.refused(sort="cheapest"))

    def test_filters_combine_with_and(self):
        wanted = self.listed_crop("Mango", "fruit", price="60.00", province="Tarlac")
        self.listed_crop("Mango", "fruit", price="90.00", province="Tarlac")
        self.listed_crop("Mango", "fruit", price="60.00", province="Bataan")
        self.listed_crop("Okra", "vegetable", price="60.00", province="Tarlac")
        self.listed_crop("Mango", "fruit", price="60.00", harvest=(3, 6))
        self.assertEqual(
            self.listed(
                category="fruit", province="Tarlac", max_price="70", kind="available"
            ),
            [wanted],
        )

    def test_an_empty_value_counts_as_not_sent(self):
        okra = self.listed_crop()
        preorder = self.listed_crop(harvest=(3, 6))
        blank = dict.fromkeys(
            ("category", "crop_type_id", "province", "kind", "min_kg", "sort"), ""
        )
        self.assertEqual(self.listed(**blank), [okra, preorder])

    def test_pagination_counts_and_pages_the_filtered_listings(self):
        cheap = [self.listed_crop(price=str(20 + n)) for n in range(3)]
        self.listed_crop(price="99.00")
        response = self.buyer_api.get(
            URL, {"max_price": "50", "sort": "-price", "limit": 2}
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 3)
        first = [item["listing_id"] for item in response.data["results"]]
        self.assertEqual(first, [cheap[2], cheap[1]])
        # The next page keeps the filters and the sort.
        following = self.buyer_api.get(response.data["next"])
        self.assertEqual(
            [item["listing_id"] for item in following.data["results"]], [cheap[0]]
        )
        self.assertIsNone(following.data["next"])

    def test_each_listing_names_its_crop_type_and_category_to_filter_by(self):
        mango = self.listed_crop("Mango", "fruit")
        item = self.buyer_api.get(URL).data[0]
        self.assertEqual(item["listing_id"], mango)
        self.assertEqual(
            (item["crop_type_id"], item["category"], item["category_name"]),
            (CropType.objects.get(crop_name="Mango").pk, "fruit", "Fruit"),
        )


class BrowsePageTests(SimpleTestCase):
    def test_the_marketplace_offers_every_filter_with_region_iii_places(self):
        page = self.client.get(reverse("buyer_web_dashboard"))
        self.assertContains(page, 'id="market-filters"')
        for name in (
            "crop_type_id",
            "kind",
            "sort",
            "category",
            "province",
            "municipality_city",
            "min_kg",
            "max_price",
            "harvest_from",
            "harvest_to",
            "freshness",
        ):
            with self.subTest(name):
                self.assertContains(page, f'name="{name}"')
        # The Produce Categories are asked of v3/produce-categories/ (ticket 25).
        self.assertContains(page, '<option value="Nueva Ecija">Nueva Ecija</option>')
        self.assertContains(page, '<optgroup label="Tarlac">')
        self.assertContains(page, '<option value="City of Tarlac">')
        # Freshness is an estimate wherever it is offered (Delimitation 6).
        self.assertContains(page, "Fresh only")
        self.assertContains(page, "an estimate, not proof of quality")
