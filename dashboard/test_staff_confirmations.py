"""Fewer, stronger Staff confirmations (capstone ticket 47, item 8): an
ordinary edit Staff can undo is saved at once, with no dialog; destructive
or irreversible actions keep one, and deleting an Account makes Staff type
its name, which the server checks too."""

import os
import re
from datetime import date
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from dashboard.test_accounts_pages import account, text
from farmers.models import (
    CropAlias,
    CropType,
    ProduceCategory,
    ReferencePrice,
    RegionalSeason,
)
from farmers.test_crop_types import without_seeded_crop_types
from movers.models import WeightThreshold
from shared.models import AuditLog, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


def buttons(page):
    """{the button's words: its start tag} for every button on the page."""
    found = {}
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", page.content.decode(), flags=re.S)
    for start, inside in re.findall(r"(<button\b[^>]*>)(.*?)</button>", html, re.S):
        words = " ".join(re.sub(r"<[^>]+>", " ", inside).split())
        found.setdefault(words, start)
    return found


class StaffTestCase(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_superuser(
            username="confirm_staff", password="LocalStaff!482"
        )
        self.client.force_login(self.staff)

    def assert_saved_at_once(self, page, *labels):
        found = buttons(page)
        for label in labels:
            with self.subTest(button=label):
                self.assertIn(label, found)
                self.assertNotIn("data-confirm", found[label])

    def assert_confirmed(self, page, *labels):
        found = buttons(page)
        for label in labels:
            with self.subTest(button=label):
                self.assertIn(label, found)
                self.assertIn("data-confirm=", found[label])


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class UndoableEditsTests(StaffTestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        super().setUp()
        without_seeded_crop_types()
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")
        ProduceCategory.objects.create(slug="test-spices", name="Test spices")

    def test_crop_types_and_categories_are_saved_without_a_dialog(self):
        page = self.client.get("/dashboard/crop-types/", {"edit": self.tomato.pk})
        self.assert_saved_at_once(
            page, "Save crop type", "Add crop type", "Rename", "Retire", "Add category"
        )
        self.assert_confirmed(page, "Delete")

    def test_a_retired_category_comes_back_without_a_dialog(self):
        ProduceCategory.objects.filter(slug="test-spices").update(
            retired_at=timezone.now()
        )
        page = self.client.get("/dashboard/crop-types/")
        self.assert_saved_at_once(page, "Bring back")

    def test_crop_names_are_added_and_removed_without_a_dialog(self):
        CropAlias.objects.create(alias="kamatis", crop_type=self.tomato)
        page = self.client.get("/dashboard/crop-names/")
        self.assert_saved_at_once(page, "kamatis Remove", "Add name")

    def test_reference_prices_are_saved_without_a_dialog_and_retired_with_one(self):
        price = ReferencePrice.objects.create(
            crop_type=self.tomato,
            low_price_per_kg="40",
            high_price_per_kg="55",
            market="Balintawak",
            observed_on=date(2026, 12, 1),
            source="DA",
        )
        page = self.client.get("/dashboard/reference-prices/", {"edit": price.pk})
        self.assert_saved_at_once(page, "Save price", "Add price")
        self.assert_confirmed(page, "Retire")

    def test_calendar_seasons_are_saved_without_a_dialog_and_deleted_with_one(self):
        season = RegionalSeason.objects.create(
            crop_type=self.tomato,
            area="Pampanga",
            harvest_from_month=1,
            harvest_to_month=4,
            source="DA",
        )
        url = f"/dashboard/crop-types/{self.tomato.pk}/calendar/"
        page = self.client.get(url, {"edit": season.pk})
        self.assert_saved_at_once(page, "Save season", "Add season")
        self.assert_confirmed(page, "Delete")

    def test_weight_thresholds_are_saved_without_a_dialog(self):
        self.client.get("/dashboard/weight-thresholds/")
        default = WeightThreshold.objects.get(province="")
        page = self.client.get("/dashboard/weight-thresholds/", {"edit": default.pk})
        self.assert_saved_at_once(page, "Save threshold", "Set threshold")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DeleteAccountTests(StaffTestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        super().setUp()
        self.ana = account("Ana", "Dela Cruz", "Farmer", username="ana_farms")
        self.page = f"/dashboard/farmers/{self.ana.pk}/"
        self.delete = f"/dashboard/farmers/delete/{self.ana.pk}/"

    def danger_zone(self):
        html = self.client.get(self.page).content.decode()
        return html.split('class="staff-danger-zone"')[1].split("</section>")[0]

    def test_staff_type_the_username_to_delete(self):
        zone = self.danger_zone()
        field = re.search(r"<input\b[^>]*name=\"confirm_name\"[^>]*>", zone).group(0)
        self.assertIn('type="text"', field)
        self.assertIn("required", field)
        self.assertIn('autocomplete="off"', field)
        field_id = re.search(r'id="([^"]+)"', field).group(1)
        label = re.search(
            rf'<label[^>]*for="{field_id}"[^>]*>(.*?)</label>', zone, re.S
        )
        self.assertIsNotNone(label, "the field has a label")
        self.assertIn("ana_farms", label.group(1))
        button = re.search(r"<button\b[^>]*>", zone).group(0)
        self.assertIn('type="submit"', button)
        self.assertIn("is-danger", button)
        # The typed name is the one confirmation: no dialog on top of it.
        self.assertNotIn("data-confirm", button)

    def test_the_server_refuses_a_delete_without_the_typed_name(self):
        for typed in (None, "", "ana", "Ana Dela Cruz"):
            with self.subTest(typed=typed):
                data = {} if typed is None else {"confirm_name": typed}
                response = self.client.post(self.delete, data, follow=True)
                self.assertRedirects(response, self.page)
                self.assertIn(
                    "Type the username, ana_farms, to delete this Account.",
                    text(response),
                )
                self.assertIsNone(User.objects.get(pk=self.ana.pk).deleted_at)
        self.assertFalse(AuditLog.objects.filter(action_type="DELETE").exists())

    def test_the_typed_username_deletes_the_account(self):
        response = self.client.post(self.delete, {"confirm_name": "  ANA_farms "})
        self.assertRedirects(
            response, "/dashboard/farmers/", fetch_redirect_response=False
        )
        # A soft delete (soft deletes ticket 01): the Account is kept, marked.
        self.assertIsNotNone(User.objects.get(pk=self.ana.pk).deleted_at)
        self.assertTrue(AuditLog.objects.filter(action_type="DELETE").exists())

    def test_a_farmer_with_no_username_is_deleted_by_typing_the_name(self):
        ben = account("Ben", "Santos", "Farmer")
        zone_html = self.client.get(f"/dashboard/farmers/{ben.pk}/").content.decode()
        self.assertIn("Ben Santos", zone_html.split("staff-danger-zone")[1])
        url = f"/dashboard/farmers/delete/{ben.pk}/"
        self.client.post(url, {"confirm_name": "ben"})
        self.assertIsNone(User.objects.get(pk=ben.pk).deleted_at)
        self.client.post(url, {"confirm_name": "ben  santos"})
        self.assertIsNotNone(User.objects.get(pk=ben.pk).deleted_at)
