from unittest.mock import patch

from django.contrib.staticfiles import finders
from django.test import SimpleTestCase
from django.urls import reverse

from logistics.registration_v2 import DOCUMENT_TYPES


@patch("logistics.web_views.enum_rows", return_value=[(1, "Other"), (2, "Flatbed")])
class LogisticsWebPortalTests(SimpleTestCase):
    def test_register_page_lists_every_document_and_body_type(self, rows):
        response = self.client.get(reverse("logistics_web_register"))
        self.assertEqual(response.status_code, 200)
        for name in DOCUMENT_TYPES:
            self.assertContains(response, f'data-doc-type="{name}"')
        self.assertContains(response, '<option value="Flatbed">Flatbed</option>')
        self.assertContains(response, 'name="company_barangay"')
        self.assertContains(response, "logistics/register.js")

    def test_login_page_configures_shared_portal_scripts(self, rows):
        response = self.client.get(reverse("logistics_web_login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-api="/api/logistics"')
        self.assertContains(response, 'data-storage="fth_logistics"')
        self.assertContains(response, "businesses/login.js")
        self.assertEqual(
            response.content.decode().count('data-doc-type="'), len(DOCUMENT_TYPES)
        )

    def test_dashboard_embeds_body_type_labels_and_messages(self, rows):
        response = self.client.get(reverse("logistics_web_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<option value="2">Flatbed</option>')
        self.assertContains(response, 'id="body-types"')
        self.assertContains(response, 'data-api="/api/logistics"')

    def test_static_files_are_discoverable(self, rows):
        for name in ("register.js", "dashboard.js", "logistics.css"):
            self.assertIsNotNone(finders.find(f"logistics/{name}"), name)
