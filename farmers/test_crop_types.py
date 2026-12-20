"""Crop Types over the Farmer API (capstone tickets 05 and 08): their
category, which ones a Farmer may list, and their regional crop calendar."""

import importlib
import io
import os
from contextlib import redirect_stdout
from decimal import Decimal
from types import SimpleNamespace
from unittest import skipUnless

from django.contrib.auth.hashers import make_password
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.test import TestCase
from rest_framework.test import APIClient

from farmers.models import Crop, CropType, Farm
from shared.models import Address, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "TestPassword!482"


def without_seeded_crop_types():
    """Start from no Crop Types, as before farmers.0026 seeded the Region III
    list (ticket 44), for a test whose expectation needs a Crop Type table of
    its own: removes every Crop Type no Crop uses, with its aliases. A
    TestCase rolls it back."""
    CropType.objects.filter(crops=None).delete()


def farmer_client(username):
    """A verified Farmer with one Farm, and an API client signed in as them."""
    farmer = User.objects.create(
        username=username,
        password_hash=make_password(PASSWORD),
        role=resolve_enum_order_id("role", "Farmer"),
        is_verified=1,
    )
    address = Address.objects.create(
        street_address="Sitio Malinis",
        country="Philippines",
        address_type="farm",
        # Listing needs the Farm's map pin (capstone ticket 48).
        gps_coordinates="15.7599900, 121.5608700",
    )
    farm = Farm.objects.create(
        user=farmer, address=address, farm_size_hectares=Decimal("2")
    )
    client = APIClient()
    signed_in = client.post(
        "/api/farmers/login/",
        {"username": username, "password": PASSWORD},
        format="json",
    )
    assert signed_in.status_code == 200, signed_in.data
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {signed_in.data['access']}")
    return client, farm


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class SupportedCategoryTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        # The list is every Crop Type; leave out the seeded ones (ticket 44).
        without_seeded_crop_types()
        self.api, self.farm = farmer_client("category_farmer")
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.mango = CropType.objects.create(crop_name="Mango", category="fruit")
        self.mushroom = CropType.objects.create(
            crop_name="Oyster Mushroom", category=None
        )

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

    def test_crop_types_give_their_category_and_leave_out_unsupported_ones(self):
        listed = self.api.get("/api/farmers/crop-types/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(
            listed.data,
            [
                {
                    "crop_type_id": self.mango.pk,
                    "crop_name": "Mango",
                    "category": "fruit",
                    "proposal_status": "approved",
                    "category_name": "Fruit",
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

    def test_a_listing_of_a_supported_crop_type_is_created(self):
        created = self.new_listing(self.tomato)
        self.assertEqual(created.status_code, 201, created.data)

    def test_a_listing_of_a_crop_type_with_no_supported_category_is_refused(self):
        refused = self.new_listing(self.mushroom)
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(
            str(refused.data["crop_type_id"][0]),
            "Oyster Mushroom can't be listed: Farm to Home sells fresh fruits, "
            "vegetables, grains and legumes only.",
        )
        self.assertFalse(Crop.objects.filter(crop_type=self.mushroom).exists())

    def test_a_new_listing_of_an_existing_crop_of_an_unsupported_type_is_refused(self):
        crop = Crop.objects.create(farm=self.farm, crop_type=self.mushroom)
        refused = self.api.post(
            "/api/farmers/listings/",
            {
                "crop_id": crop.pk,
                "title": "Mushrooms",
                "price_per_kg": "90.00",
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(refused.status_code, 400)
        self.assertIn("can't be listed", str(refused.data["crop_id"][0]))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class CategoryMigrationTests(TestCase):
    """farmers.0016 maps the old free-text categories; what it cannot map is
    kept for Staff and the crop type is left with no category."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def test_old_categories_are_mapped_and_the_rest_kept_for_staff(self):
        migration = importlib.import_module(
            "farmers.migrations.0016_crop_type_categories"
        )
        old = {
            "Mango": "Fruit",
            "Pechay": " vegetables ",
            "Cassava": "Root Crop",
            "Rice": "GRAIN",
            "Peanut": "Legume",
            "Ginger": "Spice",
            "Unknown": "",
        }
        # The column now holds a Produce Category's key (ticket 25); write the
        # old text as it stood before the migration (the table is altered
        # first: PostgreSQL refuses it with foreign key checks pending). The
        # foreign key is deferred, and the mapped keys all exist by the time
        # it is checked.
        with connection.cursor() as cursor:
            cursor.execute(
                'ALTER TABLE "CROP_TYPES" DROP CONSTRAINT IF EXISTS'
                " crop_type_category_supported"
            )
            cursor.execute(
                'ALTER TABLE "CROP_TYPES" ALTER COLUMN category TYPE varchar(255)'
            )
        # The migration ran before any Crop Type was seeded (ticket 44); after
        # the ALTERs, which PostgreSQL refuses with the deletes' checks pending.
        without_seeded_crop_types()
        for name in old:
            CropType.objects.create(crop_name=name)
        for name, text in old.items():
            CropType.objects.filter(crop_name=name).update(category=text)

        # The models as farmers.0016 left them: the category was text then
        # (ticket 25 made it a Produce Category).
        then = MigrationLoader(connection).project_state(
            ("farmers", "0016_crop_type_categories")
        )
        with redirect_stdout(io.StringIO()) as printed:
            migration.map_categories(then.apps, SimpleNamespace(connection=connection))

        mapped = {
            crop.crop_name: (crop.category_id, crop.unmapped_category)
            for crop in CropType.objects.all()
        }
        self.assertEqual(
            mapped,
            {
                "Mango": ("fruit", ""),
                "Pechay": ("vegetable", ""),
                "Cassava": ("vegetable", ""),
                "Rice": ("grain", ""),
                "Peanut": ("legume", ""),
                "Ginger": (None, "Spice"),
                "Unknown": (None, ""),
            },
        )
        self.assertIn("Ginger (Spice)", printed.getvalue())
