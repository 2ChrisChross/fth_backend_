"""The Farmer's Farms page on the shared look (UI refresh ticket 10)."""

import re
from pathlib import Path

from django.test import SimpleTestCase

FARMER_DASHBOARD = "/users/frontend_access/farmers/dashboard/"
STATIC = Path(__file__).resolve().parent / "static" / "farmers"


class FarmsPageTests(SimpleTestCase):
    def page(self):
        response = self.client.get(FARMER_DASHBOARD)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def dialog(self, html, dialog_id):
        found = re.search(rf'<dialog id="{dialog_id}".*?</dialog>', html, re.S)
        self.assertIsNotNone(found, dialog_id)
        return found.group(0)

    def test_the_dashboard_no_longer_needs_the_old_farmer_stylesheet(self):
        self.assertNotIn("farmer_portal.css", self.page())

    def test_the_farms_page_is_a_normal_page_with_a_title_and_one_line(self):
        html = self.page()
        farms = re.search(r'<section id="view-farms".*?</section>', html, re.S).group(0)
        self.assertIn('class="fth-page-head', farms)
        self.assertEqual(len(re.findall(r'class="fth-lead"', farms)), 1)
        self.assertNotIn("farm-stack", farms)

    def test_every_farms_dialog_is_on_the_shared_look(self):
        html = self.page()
        for dialog_id in (
            "farm-dialog",
            "farm-edit-dialog",
            "crop-dialog",
            "calendar-dialog",
            "expenses-dialog",
            "photos-dialog",
        ):
            dialog = self.dialog(html, dialog_id)
            self.assertRegex(dialog, r'^<dialog id="[^"]+" class="fth-dialog')
            self.assertNotRegex(dialog, r'class="(primary|secondary)[" ]')

    def test_add_crop_asks_for_the_stock_price_and_listed(self):
        dialog = self.dialog(self.page(), "crop-dialog")
        for name in ("available_stock_kg", "price_per_kg", "is_active"):
            self.assertIn(f'name="{name}"', dialog)

    def test_the_crop_calendar_uses_the_glossary_and_asks_no_delivery_date(self):
        dialog = self.dialog(self.page(), "calendar-dialog")
        self.assertNotIn("Delivery date", dialog)
        self.assertNotIn("delivery_date", dialog)
        self.assertIn("Crop Stage", dialog)

    def test_the_farms_page_never_asks_with_the_browser_confirm(self):
        for name in ("farms_web.js", "dashboard_web.js", "mock_buyers.js"):
            source = (STATIC / name).read_text(encoding="utf8")
            self.assertNotRegex(source, r"window\.confirm\(|(?<![.\w])confirm\(", name)
