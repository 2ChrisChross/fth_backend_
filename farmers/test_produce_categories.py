"""Produce Categories that Staff keep (capstone ticket 25): the four seeded,
onion, garlic, ginger and mushrooms moved to vegetable, and a retired
category taking no new Listings over the Farmer API."""

import importlib
import os
from types import SimpleNamespace
from unittest import skipUnless

from django.apps import apps as django_apps
from django.db import connection
from django.test import TestCase
from django.utils import timezone

from farmers.models import Crop, CropType, ProduceCategory
from farmers.test_crop_types import farmer_client, without_seeded_crop_types

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class SeededCategoryTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def test_fruit_vegetable_grain_and_legume_are_seeded_and_active(self):
        seeded = ProduceCategory.objects.filter(
            slug__in=["fruit", "vegetable", "grain", "legume"]
        )
        self.assertEqual(
            sorted(seeded.values_list("slug", "name", "retired_at")),
            [
                ("fruit", "Fruit", None),
                ("grain", "Grain", None),
                ("legume", "Legume", None),
                ("vegetable", "Vegetable", None),
            ],
        )

    def test_a_crop_type_names_its_category_by_key(self):
        okra = CropType.objects.create(crop_name="Okra", category="vegetable")
        okra.refresh_from_db()
        self.assertEqual(okra.category_id, "vegetable")
        self.assertEqual(okra.category.name, "Vegetable")

    def test_onion_garlic_ginger_and_mushrooms_become_vegetables(self):
        migration = importlib.import_module(
            "farmers.migrations.0024_produce_categories"
        )
        # The migration ran before any Crop Type was seeded (ticket 44).
        without_seeded_crop_types()
        for name, unmapped in (
            ("Red Onion", ""),
            ("garlic", ""),
            ("Ginger", "Spice"),
            ("Oyster Mushroom", "Mushroom"),
            ("Paddy Straw Mushrooms", "Mushroom"),
            ("Calamansi", ""),
        ):
            CropType.objects.create(crop_name=name, unmapped_category=unmapped)
        CropType.objects.create(crop_name="Mango", category="fruit")

        migration.vegetables_by_name(
            django_apps, SimpleNamespace(connection=connection)
        )

        self.assertEqual(
            {
                crop.crop_name: (crop.category_id, crop.unmapped_category)
                for crop in CropType.objects.filter(
                    crop_name__in=[
                        "Red Onion",
                        "garlic",
                        "Ginger",
                        "Oyster Mushroom",
                        "Paddy Straw Mushrooms",
                        "Calamansi",
                        "Mango",
                    ]
                )
            },
            {
                "Red Onion": ("vegetable", ""),
                "garlic": ("vegetable", ""),
                "Ginger": ("vegetable", ""),
                "Oyster Mushroom": ("vegetable", ""),
                "Paddy Straw Mushrooms": ("vegetable", ""),
                # Not named: left for Staff.
                "Calamansi": (None, ""),
                "Mango": ("fruit", ""),
            },
        )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RetiredCategoryTests(TestCase):
    """A retired Produce Category takes no new Listings; those up stay."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        # The list is every Crop Type; leave out the seeded ones (ticket 44).
        without_seeded_crop_types()
        self.api, self.farm = farmer_client("retired_category_farmer")
        self.herbs = ProduceCategory.objects.create(slug="herb", name="Herbs")
        self.basil = CropType.objects.create(crop_name="Basil", category=self.herbs)
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")

    def retire(self, category):
        category.retired_at = timezone.now()
        category.save()

    def new_listing(self, crop_type):
        return self.api.post(
            "/api/farmers/listings/",
            {
                "farm_id": self.farm.pk,
                "crop_type_id": crop_type.pk,
                "title": crop_type.crop_name,
                "available_stock_kg": "20.00",
                "price_per_kg": "40.00",
                "is_active": True,
            },
            format="json",
        )

    def test_crop_types_give_the_category_key_and_name(self):
        listed = self.api.get("/api/farmers/crop-types/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(
            [item for item in listed.data if item["crop_name"] in ("Basil", "Tomato")],
            [
                {
                    "crop_type_id": self.basil.pk,
                    "crop_name": "Basil",
                    "category": "herb",
                    "proposal_status": "approved",
                    "category_name": "Herbs",
                    "reference_price": None,
                },
                {
                    "crop_type_id": self.tomato.pk,
                    "crop_name": "Tomato",
                    "category": "vegetable",
                    "proposal_status": "approved",
                    "category_name": "Vegetable",
                    "reference_price": None,
                },
            ],
        )

    def test_a_staff_added_category_can_be_listed(self):
        created = self.new_listing(self.basil)
        self.assertEqual(created.status_code, 201, created.data)

    def test_crop_types_leave_out_a_retired_category(self):
        self.retire(self.herbs)
        listed = self.api.get("/api/farmers/crop-types/")
        names = [item["crop_name"] for item in listed.data]
        self.assertNotIn("Basil", names)
        self.assertIn("Tomato", names)

    def test_a_new_listing_in_a_retired_category_is_refused(self):
        self.retire(self.herbs)
        refused = self.new_listing(self.basil)
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(
            str(refused.data["crop_type_id"][0]),
            "Basil can't be listed: Herbs takes no new Listings.",
        )
        self.assertFalse(Crop.objects.filter(crop_type=self.basil).exists())

    def test_a_listing_already_up_stays_when_its_category_is_retired(self):
        created = self.new_listing(self.basil)
        self.assertEqual(created.status_code, 201, created.data)
        self.retire(self.herbs)
        listing_id = created.data["listing_id"]
        mine = self.api.get("/api/farmers/listings/")
        self.assertIn(listing_id, [item["listing_id"] for item in mine.data])
        changed = self.api.patch(
            f"/api/farmers/listings/{listing_id}/",
            {"price_per_kg": "45.00"},
            format="json",
        )
        self.assertEqual(changed.status_code, 200, changed.data)
