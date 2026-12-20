"""The Staff regional crop calendar (capstone ticket 08): seasons per crop
type, opened from the Crop types page. Every change is audited."""

import os
from unittest import skipUnless

from django.test import TestCase

from dashboard.test_needs_attention import staff_user
from dashboard.test_produce_pages import CROP_TYPES, audit, signed_in
from farmers.models import CropType, RegionalSeason

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RegionalCalendarPageTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        self.staff = staff_user("calendar_clerk", "farmers.manage_crop_types")
        self.page = signed_in(self.staff)
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.url = f"/dashboard/crop-types/{self.tomato.pk}/calendar/"

    def add(self, **changes):
        post = {
            "area": "Pampanga",
            "planting_from_month": "10",
            "planting_to_month": "11",
            "harvest_from_month": "1",
            "harvest_to_month": "4",
            "available_from_month": "",
            "available_to_month": "",
            "note": "Dry season",
            "source": "DA Region III",
        }
        return self.page.post(self.url, {**post, **changes}, follow=True)

    def test_the_crop_types_page_links_to_each_calendar(self):
        self.assertContains(self.page.get(CROP_TYPES), f'href="{self.url}"')

    def test_staff_add_a_season_and_it_is_audited(self):
        page = self.add()
        self.assertContains(page, "Season saved.")
        season = RegionalSeason.objects.get()
        self.assertEqual(
            (season.harvest_from_month, season.harvest_to_month, season.area),
            (1, 4, "Pampanga"),
        )
        self.assertIsNone(season.available_from_month)
        _, new = audit("REGIONAL_SEASON_CREATED")
        self.assertEqual(new["crop_type_id"], self.tomato.pk)
        self.assertContains(
            page,
            "Tomato is usually planted in Pampanga from October to November and "
            "harvested from January to April.",
        )

    def test_staff_edit_and_delete_a_season(self):
        self.add()
        season = RegionalSeason.objects.get()
        edit = self.page.get(self.url, {"edit": season.pk})
        # An edit Staff can undo is saved at once (capstone ticket 47).
        self.assertNotContains(edit, 'data-confirm="Save the Pampanga season?"')
        self.add(season_id=season.pk, harvest_to_month="5")
        season.refresh_from_db()
        self.assertEqual(season.harvest_to_month, 5)
        old, new = audit("REGIONAL_SEASON_UPDATED")
        self.assertEqual((old["harvest_to_month"], new["harvest_to_month"]), (4, 5))
        self.page.post(self.url, {"delete": season.pk})
        self.assertFalse(RegionalSeason.objects.exists())
        old, _ = audit("REGIONAL_SEASON_DELETED")
        self.assertEqual(old["area"], "Pampanga")

    def test_wrong_seasons_are_refused(self):
        for changes, error in (
            ({"area": " "}, "Enter the area"),
            ({"harvest_from_month": ""}, "Choose the harvest months"),
            ({"planting_to_month": ""}, "Choose both planting months, or neither"),
            ({"harvest_to_month": "13"}, "Choose the harvest months"),
            ({"source": ""}, "Enter the source"),
        ):
            with self.subTest(changes=changes):
                self.assertContains(self.add(**changes), error)
        self.assertFalse(RegionalSeason.objects.exists())

    def test_staff_without_the_permission_cannot_open_it(self):
        other = signed_in(staff_user("orders_clerk", "businesses.manage_orders"))
        self.assertEqual(other.get(self.url).status_code, 403)

    def test_an_unknown_crop_type_is_not_found(self):
        self.assertEqual(
            self.page.get("/dashboard/crop-types/999999/calendar/").status_code, 404
        )
