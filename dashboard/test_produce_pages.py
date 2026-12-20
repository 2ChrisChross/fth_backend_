"""The Staff Produce pages (capstone tickets 05, 01, 03 and 08): Crop types
with their category and shelf life, Reference Prices, and each crop type's
regional crop calendar. Every change is audited; only Staff with the page's
permission may open it."""

import json
import os
from unittest import skipUnless

from django.test import Client, TestCase

from dashboard.test_needs_attention import staff_user
from farmers.models import CropType
from shared.models import AuditLog

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
CROP_TYPES = "/dashboard/crop-types/"


def signed_in(user):
    client = Client()
    client.force_login(user)
    return client


def audit(action):
    """The newest audit entry of this action: (old values, new values)."""
    entry = AuditLog.objects.filter(action_type=action).order_by("-log_id").first()
    assert entry is not None, f"no {action} audit entry"
    load = lambda text: json.loads(text) if text else None  # noqa: E731
    return load(entry.old_values), load(entry.new_values)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class CropTypesPageTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        self.staff = staff_user("produce_clerk", "farmers.manage_crop_types")
        self.page = signed_in(self.staff)
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.ginger = CropType.objects.create(
            crop_name="Ginger", category=None, unmapped_category="Spice"
        )

    def test_staff_see_each_crop_type_and_which_ones_need_a_category(self):
        page = self.page.get(CROP_TYPES)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Tomato")
        self.assertContains(page, "Vegetable")
        self.assertContains(page, "1 crop type needs a category")
        self.assertContains(page, "Ginger")
        self.assertContains(page, "was “Spice”")

    def test_staff_without_the_permission_cannot_open_it(self):
        other = signed_in(staff_user("orders_clerk", "businesses.manage_orders"))
        self.assertEqual(other.get(CROP_TYPES).status_code, 403)
        self.assertEqual(
            other.post(CROP_TYPES, {"crop_type_id": self.ginger.pk}).status_code, 403
        )

    def test_choosing_a_category_lets_farmers_list_it_and_is_audited(self):
        page = self.page.get(CROP_TYPES, {"edit": self.ginger.pk})
        self.assertContains(page, 'data-confirm="Save Ginger?"')
        saved = self.page.post(
            CROP_TYPES,
            {
                "crop_type_id": self.ginger.pk,
                "crop_name": "Ginger",
                "category": "vegetable",
            },
            follow=True,
        )
        self.assertContains(saved, "Crop type saved.")
        self.assertNotContains(saved, "needs a category")
        self.ginger.refresh_from_db()
        self.assertEqual(self.ginger.category, "vegetable")
        self.assertEqual(self.ginger.unmapped_category, "")
        old, new = audit("CROP_TYPE_UPDATED")
        self.assertEqual(old["category"], None)
        self.assertEqual(new["category"], "vegetable")

    def test_adding_a_crop_type_is_audited(self):
        self.page.post(CROP_TYPES, {"crop_name": " Mung  Bean ", "category": "legume"})
        mung = CropType.objects.get(crop_name="Mung Bean")
        self.assertEqual(mung.category, "legume")
        _, new = audit("CROP_TYPE_CREATED")
        self.assertEqual(
            new,
            {
                "crop_name": "Mung Bean",
                "category": "legume",
                "base_shelf_life_days": None,
            },
        )

    def test_a_blank_name_a_duplicate_or_an_unsupported_category_is_refused(self):
        for post, error in (
            ({"crop_name": "  ", "category": "fruit"}, "Enter the crop type"),
            ({"crop_name": "tomato", "category": "fruit"}, "already a crop type"),
            ({"crop_name": "Pork", "category": "livestock"}, "Choose fruit"),
        ):
            with self.subTest(post=post):
                page = self.page.post(CROP_TYPES, post, follow=True)
                self.assertContains(page, error)
        self.assertEqual(CropType.objects.count(), 2)

    def test_staff_set_a_shelf_life_or_leave_it_blank_for_no_freshness(self):
        self.page.post(
            CROP_TYPES,
            {
                "crop_type_id": self.tomato.pk,
                "crop_name": "Tomato",
                "category": "vegetable",
                "base_shelf_life_days": "7",
            },
        )
        self.tomato.refresh_from_db()
        self.assertEqual(self.tomato.base_shelf_life_days, 7)
        old, new = audit("CROP_TYPE_UPDATED")
        self.assertEqual(
            (old["base_shelf_life_days"], new["base_shelf_life_days"]), (None, 7)
        )
        page = self.page.get(CROP_TYPES)
        self.assertContains(page, "7 days")
        # Ticket 23: the page explains Freshness by the last good day.
        self.assertContains(page, "7 days on sale")
        self.assertNotContains(page, "best-before")
        self.page.post(
            CROP_TYPES,
            {
                "crop_type_id": self.tomato.pk,
                "crop_name": "Tomato",
                "category": "vegetable",
            },
        )
        self.tomato.refresh_from_db()
        self.assertIsNone(self.tomato.base_shelf_life_days)

    def test_a_shelf_life_must_be_a_whole_number_of_days_from_1_to_365(self):
        for value in ("0", "-3", "2.5", "366", "soon"):
            with self.subTest(value=value):
                page = self.page.post(
                    CROP_TYPES,
                    {
                        "crop_type_id": self.tomato.pk,
                        "crop_name": "Tomato",
                        "category": "vegetable",
                        "base_shelf_life_days": value,
                    },
                    follow=True,
                )
                self.assertContains(page, "Shelf life is a whole number of days")
        self.tomato.refresh_from_db()
        self.assertIsNone(self.tomato.base_shelf_life_days)
