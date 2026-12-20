import json
import re
from types import SimpleNamespace

from django.test import Client, SimpleTestCase
from django.urls import reverse
from rest_framework.test import APIRequestFactory

from dashboard.test_region3 import BALER


class FarmerRegistrationWebTests(SimpleTestCase):
    def test_public_login_and_verification_ignore_staff_session(self):
        from farmers.views import login_user, verify_user_code

        factory = APIRequestFactory(enforce_csrf_checks=True)
        for view in (login_user, verify_user_code):
            with self.subTest(view=view.__name__):
                request = factory.post("/", {}, format="json")
                request.user = SimpleNamespace(is_active=True, is_authenticated=True)
                response = view(request)
                self.assertEqual(response.status_code, 400, response.data)

    def post_check(self, payload, client=None):
        return (client or self.client).post(
            reverse("farmer_web_address_check"),
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_page_renders_pickers_without_a_database(self):
        response = self.client.get(reverse("farmer_registration_preview"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="personal_barangay"')
        self.assertContains(response, 'name="farm_barangay"')
        self.assertContains(response, "Farm ownership")
        self.assertContains(response, "csrfmiddlewaretoken")
        response = self.client.post(reverse("farmer_registration_preview"))
        self.assertEqual(response.status_code, 405)

    def test_headline_reads_as_one_sentence_at_every_width(self):
        # On a phone the line break is hidden, so the words around it must
        # still be separated by a space ("farmto" was the bug).
        html = self.client.get(reverse("farmer_registration_preview")).content.decode()
        headline = re.search(r"<h1>(.*?)</h1>", html, re.S).group(1)
        text = " ".join(re.sub(r"<[^>]+>", "", headline).split())

        self.assertEqual(text, "From your farm to more homes.")

    def test_address_check_normalizes_valid_addresses(self):
        from dashboard.region3 import postal_code_for

        postal = postal_code_for("Aurora", "Baler")
        baler = {**BALER, "postal_code": postal}
        padded = {**baler, "street_address": "  Test Street  "}
        response = self.post_check({"personal_address": padded, "farm_address": baler})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["personal_address"], baler)

    def test_address_check_needs_no_street(self):
        # Capstone ticket 46: what the registration page sends when the
        # house number and street are left empty.
        from dashboard.region3 import postal_code_for

        baler = {**BALER, "postal_code": postal_code_for("Aurora", "Baler")}
        blank = {**baler, "street_address": ""}
        response = self.post_check({"personal_address": blank, "farm_address": blank})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["personal_address"]["street_address"], "")

    def test_add_farm_form_marks_the_house_number_and_street_optional(self):
        # Capstone ticket 46, as in registration.
        html = self.client.get(reverse("farmer_web_dashboard")).content.decode()
        for name in ("farm_house_number", "farm_street_address"):
            with self.subTest(name=name):
                field = re.search(
                    rf'<label class="fth-field"><span>([^<]*)<span[^>]*>\(optional\)'
                    rf'</span></span><input name="{name}"([^>]*)>',
                    html,
                )
                self.assertIsNotNone(field)
                self.assertNotIn("required", field.group(2))

    def test_address_check_rejects_mismatched_barangay(self):
        from dashboard.region3 import postal_code_for

        baler = {**BALER, "postal_code": postal_code_for("Aurora", "Baler")}
        bad = {**baler, "barangay": "Barangay II"}
        response = self.post_check({"personal_address": baler, "farm_address": bad})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(list(response.json()), ["farm_address"])

    def test_login_and_dashboard_pages_render_without_a_database(self):
        login = self.client.get(reverse("farmer_web_login"))
        self.assertContains(login, 'id="verify-form"')
        self.assertContains(login, "/api/farmers/login/")
        dashboard = self.client.get(reverse("farmer_web_dashboard"))
        self.assertContains(dashboard, 'id="view-farms"')
        self.assertContains(dashboard, reverse("farmer_web_login"))
        self.assertContains(dashboard, 'data-payout-number data-api="/api/farmers"')
        # Home's "Your sales" (capstone ticket 04).
        self.assertContains(dashboard, 'id="analytics-form"')
        self.assertContains(dashboard, "farmers/analytics_web.js")
        # Ticket 26: the card says which day each figure counts on.
        self.assertContains(
            dashboard,
            "Revenue and kilograms sold count on the day each Order was completed;"
            " Order counts and estimated amounts on the day it was proposed.",
        )
        self.assertNotContains(dashboard, "Orders count on the day they were proposed")

    def test_address_check_explains_unconfirmed_pin(self):
        unpinned = {**BALER, "gps_coordinates": ""}
        response = self.post_check(
            {"personal_address": unpinned, "farm_address": BALER}
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Confirm pin", response.json()["personal_address"][0])

    def test_address_check_enforces_known_postal_code(self):
        from dashboard.region3 import postal_code_for

        expected = postal_code_for("Aurora", "Baler")
        wrong = {**BALER, "postal_code": "9999"}
        response = self.post_check({"personal_address": wrong, "farm_address": BALER})
        self.assertEqual(response.status_code, 400)
        self.assertIn("postal code", response.json()["personal_address"][0])
        right = {**BALER, "postal_code": expected}
        response = self.post_check({"personal_address": right, "farm_address": right})
        self.assertEqual(response.status_code, 200, response.content)

    def test_address_check_rejects_missing_or_malformed_input(self):
        self.assertEqual(self.post_check({"personal_address": BALER}).status_code, 400)
        response = self.client.post(
            reverse("farmer_web_address_check"),
            data="[]",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_posts_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(self.post_check({}, client).status_code, 403)
        response = client.post(
            reverse("farmer_web_map_lookup"),
            data="{}",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_map_fonts_are_public(self):
        response = self.client.get(
            reverse("farmer_web_map_glyph", args=["Open Sans Regular", "0-255.pbf"])
        )
        self.assertEqual(response.status_code, 200)
