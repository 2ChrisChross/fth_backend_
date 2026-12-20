"""The Staff Produce pages (capstone tickets 05, 01, 03, 08 and 25): Crop
types with their Produce Category and shelf life, the Produce Categories
themselves, Reference Prices, and each crop type's
regional crop calendar. Every change is audited; only Staff with the page's
permission may open it."""

import json
import os
from unittest import skipUnless

from django.test import Client, TestCase

from dashboard.test_needs_attention import staff_user
from farmers.models import CropAlias, CropType, ProduceCategory
from farmers.test_crop_types import without_seeded_crop_types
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
        # The page lists every Crop Type; leave out the seeded ones (ticket 44).
        without_seeded_crop_types()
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
        # An edit Staff can undo is saved at once (capstone ticket 47).
        self.assertNotContains(page, 'data-confirm="Save Ginger?"')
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
        self.assertEqual(self.ginger.category_id, "vegetable")
        self.assertEqual(self.ginger.unmapped_category, "")
        old, new = audit("CROP_TYPE_UPDATED")
        self.assertEqual(old["category"], None)
        self.assertEqual(new["category"], "vegetable")

    def test_adding_a_crop_type_is_audited(self):
        self.page.post(CROP_TYPES, {"crop_name": " Mung  Bean ", "category": "legume"})
        mung = CropType.objects.get(crop_name="Mung Bean")
        self.assertEqual(mung.category_id, "legume")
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
            ({"crop_name": "Pork", "category": "livestock"}, "Choose a Produce"),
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


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ProduceCategoriesPageTests(TestCase):
    """Staff add, rename and retire Produce Categories on the Crop types page
    (capstone ticket 25); one in use is never deleted. Every change is
    audited."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        self.staff = staff_user("category_clerk", "farmers.manage_crop_types")
        self.page = signed_in(self.staff)
        self.herbs = ProduceCategory.objects.create(slug="herb", name="Herbs")
        self.basil = CropType.objects.create(crop_name="Basil", category=self.herbs)

    def act(self, **post):
        return self.page.post(CROP_TYPES, post, follow=True)

    def test_staff_see_each_category_with_how_many_crop_types_use_it(self):
        page = self.page.get(CROP_TYPES)
        self.assertContains(page, "Produce Categories")
        self.assertContains(page, 'data-category="herb"')
        self.assertContains(page, "1 crop type")

    def test_adding_a_category_is_audited_and_offers_it_for_crop_types(self):
        page = self.act(category_action="add", name="  Root   crops ")
        self.assertContains(page, "Root crops added.")
        added = ProduceCategory.objects.get(slug="root-crops")
        self.assertEqual((added.name, added.retired_at), ("Root crops", None))
        _, new = audit("PRODUCE_CATEGORY_ADDED")
        self.assertEqual(
            new, {"slug": "root-crops", "name": "Root crops", "retired": False}
        )
        self.assertContains(
            page, '<option value="root-crops">Root crops</option>', html=True
        )

    def test_a_blank_or_repeated_name_is_refused(self):
        for name, error in (
            ("  ", "Enter the Produce Category"),
            ("herbs", "There is already a Produce Category called herbs"),
            ("!!!", "Use letters or numbers"),
            ("x" * 61, "The name is too long"),
        ):
            with self.subTest(name=name):
                self.assertContains(self.act(category_action="add", name=name), error)
        self.assertEqual(ProduceCategory.objects.filter(slug="herb").count(), 1)
        self.assertFalse(
            AuditLog.objects.filter(action_type="PRODUCE_CATEGORY_ADDED").exists()
        )

    def test_a_name_whose_key_is_taken_is_refused(self):
        self.act(category_action="rename", category="herb", name="Leafy herbs")
        page = self.act(category_action="add", name="Herb")
        self.assertContains(page, "That name&#x27;s key, herb, is already used")

    def test_renaming_keeps_the_key_and_is_audited(self):
        page = self.act(
            category_action="rename", category="vegetable", name="Vegetables"
        )
        self.assertContains(page, "Renamed Vegetable to Vegetables.")
        renamed = ProduceCategory.objects.get(slug="vegetable")
        self.assertEqual(renamed.name, "Vegetables")
        old, new = audit("PRODUCE_CATEGORY_RENAMED")
        self.assertEqual((old["name"], new["name"]), ("Vegetable", "Vegetables"))
        self.assertEqual(new["slug"], "vegetable")
        self.assertContains(
            self.act(category_action="rename", category="vegetable", name="fruit"),
            "There is already a Produce Category called fruit",
        )

    def test_retiring_stops_new_listings_and_is_audited(self):
        page = self.act(category_action="retire", category="herb")
        self.assertContains(page, "Herbs retired: it takes no new Listings.")
        self.herbs.refresh_from_db()
        self.assertIsNotNone(self.herbs.retired_at)
        _, new = audit("PRODUCE_CATEGORY_RETIRED")
        self.assertEqual(new["retired"], True)
        # The crop type keeps it; new crop types are not offered it.
        self.basil.refresh_from_db()
        self.assertEqual(self.basil.category_id, "herb")
        self.assertNotContains(page, '<option value="herb">Herbs</option>', html=True)
        self.assertContains(page, "Retired")

    def test_a_retired_category_can_be_brought_back(self):
        self.act(category_action="retire", category="herb")
        page = self.act(category_action="restore", category="herb")
        self.assertContains(page, "Herbs takes new Listings again.")
        self.herbs.refresh_from_db()
        self.assertIsNone(self.herbs.retired_at)
        _, new = audit("PRODUCE_CATEGORY_RESTORED")
        self.assertEqual(new["retired"], False)

    def test_a_category_in_use_is_never_deleted(self):
        page = self.act(category_action="delete", category="herb")
        self.assertContains(page, "Herbs can&#x27;t be deleted: 1 crop type uses it.")
        self.assertTrue(ProduceCategory.objects.filter(slug="herb").exists())

    def test_an_unused_category_can_be_deleted_and_is_audited(self):
        ProduceCategory.objects.create(slug="spice", name="Spices")
        page = self.act(category_action="delete", category="spice")
        self.assertContains(page, "Spices deleted.")
        self.assertFalse(ProduceCategory.objects.filter(slug="spice").exists())
        old, new = audit("PRODUCE_CATEGORY_DELETED")
        self.assertEqual((old["slug"], new), ("spice", None))

    def test_a_crop_type_is_given_only_an_active_category(self):
        tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.act(category_action="retire", category="herb")
        page = self.act(
            crop_type_id=str(tomato.pk), crop_name="Tomato", category="herb"
        )
        self.assertContains(
            page, "Herbs is retired: choose an active Produce Category."
        )
        tomato.refresh_from_db()
        self.assertEqual(tomato.category_id, "vegetable")
        # A crop type already in it keeps it when saved.
        page = self.act(
            crop_type_id=str(self.basil.pk),
            crop_name="Sweet basil",
            category="herb",
        )
        self.assertContains(page, "Crop type saved.")
        self.basil.refresh_from_db()
        self.assertEqual(
            (self.basil.crop_name, self.basil.category_id), ("Sweet basil", "herb")
        )

    def test_staff_without_the_permission_cannot_change_categories(self):
        other = signed_in(staff_user("orders_clerk2", "businesses.manage_orders"))
        refused = other.post(
            CROP_TYPES, {"category_action": "retire", "category": "herb"}
        )
        self.assertEqual(refused.status_code, 403)
        self.herbs.refresh_from_db()
        self.assertIsNone(self.herbs.retired_at)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ShelfLifeSuggestionPageTests(TestCase):
    """Beside each crop type's shelf life Staff see a suggestion from
    published trials, with its source (capstone ticket 24); it is never
    filled in for them."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        without_seeded_crop_types()
        self.page = signed_in(staff_user("shelf_clerk", "farmers.manage_crop_types"))

    def row(self, name):
        """The page's table row for crop type ``name``."""
        html = self.page.get(CROP_TYPES).content.decode()
        start = html.index(f"<strong>{name}</strong>")
        return html[start : html.index("</tr>", start)]

    def test_a_matched_crop_shows_its_room_temperature_range_and_source(self):
        CropType.objects.create(crop_name="Mango", category="fruit")
        row = self.row("Mango")
        self.assertIn("Suggested: 5–10 days at room temperature", row)
        self.assertIn("The low end, 5 days, is the safer choice.", row)
        self.assertIn("<strong>10.3 days</strong> at 29.1 °C, 78% RH", row)
        self.assertIn("Acedo, A.L. Jr. (1997)", row)
        self.assertIn('href="https://transactions.nast.ph/', row)
        self.assertIn("checked Dec 20, 2026", row)
        self.assertIn("Not set: no Freshness", row)

    def test_a_crop_type_is_matched_by_its_crop_alias(self):
        eggplant = CropType.objects.create(crop_name="Purple eggplant")
        CropAlias.objects.create(alias="talong", crop_type=eggplant)
        self.assertIn(
            "Suggested: 5 days at room temperature", self.row("Purple eggplant")
        )

    def test_a_cold_storage_only_crop_is_labelled_and_suggests_no_number(self):
        CropType.objects.create(crop_name="Calamansi", category="fruit")
        row = self.row("Calamansi")
        self.assertIn("No room-temperature figure found", row)
        self.assertIn(
            "In cold storage (9–10 °C, 90% RH): 2 weeks. Expect shorter without"
            " cooling.",
            row,
        )
        self.assertNotIn("Suggested:", row)

    def test_an_unknown_crop_has_no_suggestion(self):
        CropType.objects.create(crop_name="Dragon fruit", category="fruit")
        row = self.row("Dragon fruit")
        self.assertIn("No published figure in Farm to Home", row)
        self.assertNotIn("Suggested:", row)

    def test_the_shelf_life_field_is_never_filled_in(self):
        pechay = CropType.objects.create(crop_name="Pechay", category="vegetable")
        page = self.page.get(CROP_TYPES, {"edit": pechay.pk})
        self.assertContains(page, "Suggested: 2 days at room temperature", count=2)
        self.assertContains(page, 'name="base_shelf_life_days"', count=2)
        self.assertContains(
            page,
            'name="base_shelf_life_days" type="text" data-number data-min="1"'
            ' data-max="365" data-places="0" inputmode="numeric" value=""',
            count=2,
        )
