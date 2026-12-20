"""The Region III Crop Types seeded by farmers.0026 (capstone ticket 44):
what a fresh database gets, and what running it on a database that already
has Crop Types leaves alone."""

import importlib
import os
import re
from pathlib import Path
from types import SimpleNamespace
from unittest import skipUnless

from django.apps import apps as django_apps
from django.conf import settings
from django.db import connection
from django.test import TestCase

from farmers.models import CropAlias, CropType, ProduceCategory
from farmers.test_crop_types import farmer_client, without_seeded_crop_types

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
REVIEW_SEED = (
    Path(settings.BASE_DIR)
    / "database_migrations"
    / "region_iii_crop_types_review_seed.sql"
)


def run_the_migration():
    migration = importlib.import_module("farmers.migrations.0026_region_iii_crop_types")
    migration.seed_region_iii_crop_types(
        django_apps, SimpleNamespace(connection=connection)
    )


def review_seed_rows():
    """(name, category, shelf life) from the SQL review file's insert."""
    rows = re.findall(
        r"\('([^']+)', '(\w+)', (NULL|\d+)\)",
        REVIEW_SEED.read_text(encoding="utf-8"),
    )
    return {
        name: (category, None if days == "NULL" else int(days))
        for name, category, days in rows
    }


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FreshDatabaseTests(TestCase):
    """The test database is migrated from empty, as after a wipe."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def test_the_nuts_category_is_seeded_and_active(self):
        nuts = ProduceCategory.objects.get(slug="nut")
        self.assertEqual((nuts.name, nuts.retired_at), ("Nuts", None))

    def test_every_region_iii_crop_type_is_added_once(self):
        names = list(CropType.objects.values_list("crop_name", flat=True))
        self.assertEqual(len(names), 128)
        self.assertEqual(len({name.lower() for name in names}), 128)

    def test_the_owners_decisions_are_applied(self):
        seeded = {
            crop.crop_name: (crop.category_id, crop.base_shelf_life_days)
            for crop in CropType.objects.filter(
                crop_name__in=[
                    "Pechay",
                    "Tomato",
                    "Garlic",
                    "Banana",
                    "Mature Coconut",
                    "Cashew",
                    "Pili Nut",
                    "Green Papaya",
                    "Papaya",
                ]
            )
        }
        self.assertEqual(
            seeded,
            {
                "Pechay": ("vegetable", 2),
                "Tomato": ("vegetable", 7),
                "Garlic": ("vegetable", 45),
                # Weak sources: left for Staff.
                "Banana": ("fruit", None),
                "Mature Coconut": ("fruit", None),
                "Cashew": ("nut", None),
                "Pili Nut": ("nut", None),
                # Plant parts stay separate Crop Types.
                "Green Papaya": ("vegetable", None),
                "Papaya": ("fruit", None),
            },
        )
        self.assertEqual(
            CropType.objects.exclude(base_shelf_life_days=None).count(), 31
        )

    def test_the_sql_review_file_lists_the_same_crop_types(self):
        seeded = {
            crop.crop_name: (crop.category_id, crop.base_shelf_life_days)
            for crop in CropType.objects.all()
        }
        self.assertEqual(seeded, review_seed_rows())

    def test_local_names_are_crop_aliases_farmers_may_text(self):
        aliases = {
            alias.alias: alias.crop_type.crop_name
            for alias in CropAlias.objects.select_related("crop_type")
        }
        for name, crop in (
            ("kamatis", "Tomato"),
            ("saging", "Banana"),
            ("kasoy", "Cashew"),
            ("talbos ng kamote", "Sweet Potato Tops"),
            ("papayang hilaw", "Green Papaya"),
            ("pechay baguio", "Chinese Cabbage"),
        ):
            self.assertEqual(aliases.get(name), crop, name)

    def test_no_alias_is_a_crop_types_name_or_repeats_another(self):
        names = {
            name.lower()
            for name in CropType.objects.values_list("crop_name", flat=True)
        }
        aliases = list(CropAlias.objects.values_list("alias", flat=True))
        self.assertTrue(aliases)
        self.assertEqual([alias for alias in aliases if alias != alias.lower()], [])
        self.assertEqual(len(aliases), len(set(aliases)))
        self.assertEqual([alias for alias in aliases if alias in names], [])

    def test_the_farmer_api_lists_them_with_their_categories(self):
        api, _farm = farmer_client("region_iii_farmer")
        listed = api.get("/api/farmers/crop-types/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 128)
        by_name = {item["crop_name"]: item for item in listed.data}
        self.assertEqual(
            (by_name["Cashew"]["category"], by_name["Cashew"]["category_name"]),
            ("nut", "Nuts"),
        )
        self.assertEqual(
            (by_name["Sorghum"]["category"], by_name["Sorghum"]["category_name"]),
            ("grain", "Grain"),
        )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ExistingCropTypesTests(TestCase):
    """On a database Staff already use, the migration only adds."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        without_seeded_crop_types()
        self.tomato = CropType.objects.create(
            crop_name="Tomato", category="vegetable", base_shelf_life_days=9
        )
        CropAlias.objects.create(alias="kamatis", crop_type=self.tomato)
        # Another case, a category Staff chose, and no shelf life yet.
        self.mango = CropType.objects.create(crop_name=" mango ", category="vegetable")
        # A Staff alias that the seed would give Banana stays on Mango.
        CropAlias.objects.create(alias="saging", crop_type=self.mango)
        # A Crop Type named like a seed alias (Sweet Potato's "kamote").
        self.kamote = CropType.objects.create(crop_name="Kamote", category="vegetable")

    def test_what_staff_set_is_unchanged(self):
        run_the_migration()

        self.tomato.refresh_from_db()
        self.mango.refresh_from_db()
        self.assertEqual(
            (self.tomato.crop_name, self.tomato.category_id),
            ("Tomato", "vegetable"),
        )
        self.assertEqual(self.tomato.base_shelf_life_days, 9)
        self.assertEqual(
            (self.mango.crop_name, self.mango.category_id), (" mango ", "vegetable")
        )
        # An empty shelf life is filled in.
        self.assertEqual(self.mango.base_shelf_life_days, 4)

    def test_no_crop_type_or_alias_is_added_twice(self):
        run_the_migration()
        run_the_migration()

        self.assertEqual(CropType.objects.filter(crop_name__iexact="tomato").count(), 1)
        self.assertEqual(
            CropType.objects.filter(crop_name__icontains="mango").count(), 1
        )
        # 128 seeded, Tomato and Mango already there, and Staff's Kamote.
        self.assertEqual(CropType.objects.count(), 129)
        self.assertEqual(
            list(
                CropAlias.objects.filter(alias="kamatis").values_list(
                    "crop_type", flat=True
                )
            ),
            [self.tomato.pk],
        )

    def test_names_go_to_the_existing_crop_type_and_never_across_crops(self):
        run_the_migration()

        aliases = dict(CropAlias.objects.values_list("alias", "crop_type"))
        self.assertEqual(aliases["mangga"], self.mango.pk)
        self.assertEqual(aliases["saging"], self.mango.pk)
        self.assertEqual(aliases["saba"], CropType.objects.get(crop_name="Banana").pk)
        self.assertNotIn("kamote", aliases)

    def test_a_category_already_named_nuts_is_used(self):
        ProduceCategory.objects.filter(slug="nut").delete()
        ProduceCategory.objects.create(slug="nuts-and-seeds", name="nuts")

        run_the_migration()

        self.assertFalse(ProduceCategory.objects.filter(slug="nut").exists())
        self.assertEqual(
            CropType.objects.get(crop_name="Cashew").category_id, "nuts-and-seeds"
        )
