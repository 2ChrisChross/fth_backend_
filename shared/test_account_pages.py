"""Sign-in and step-by-step registration pages (UI refresh ticket 16).

What a person sees before they have an Account: each portal's sign-in page in
its colour with one "Trouble signing in?", and one four-step registration.
"""

import re
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from django.urls import reverse

PORTALS = {
    # portal: (login url name, register url name, step 3 title, document count)
    "farmer": ("farmer_web_login", "farmer_registration_preview", "Your farm", 5),
    "buyer": ("buyer_web_login", "buyer_web_register", "Your business", 4),
    "mover": ("mover_web_login", "mover_web_register", "Your company", 7),
}


PROGRESS_STEP = r"<li[^>]*data-progress-step[^>]*>(.*?)</li>"
HIDDEN_COORDINATES = (
    r"<details[^>]*>\s*<summary>Enter coordinates instead</summary>(.*?)</details>"
)
PASSWORD_RULES = r"<ul[^>]*data-password-rules[^>]*>(.*?)</ul>"
TOP_BAR = r'<header class="fth-reg-top">(.*?)</header>'
TROUBLE = (
    r'<details class="fth-trouble"[^>]*>(.*?)</details>'
    r'\s*(?=</main>|<p class="fth-auth-foot")'
)


def text(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


@patch("movers.web_views.enum_rows", return_value=[(1, "Other"), (2, "Flatbed")])
class RegistrationPageTests(SimpleTestCase):
    def page(self, portal):
        response = self.client.get(reverse(PORTALS[portal][1]))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_house_numbers_and_streets_are_optional(self, rows):
        # Capstone ticket 46: no "required", and the label says "(optional)".
        # The barangay, town, province and postal code stay required.
        for portal in PORTALS:
            with self.subTest(portal=portal):
                html = self.page(portal)
                street = re.findall(
                    r'<label class="fth-field[^"]*">((?:(?!</label>).)*?)'
                    r'<input name="(\w+_(?:house_number|street_address))"([^>]*)>',
                    html,
                    re.S,
                )
                self.assertTrue(street)
                for label, name, attributes in street:
                    self.assertIn("(optional)", text(label), name)
                    self.assertNotIn("required", attributes, name)
                for name in ("barangay", "municipality_city", "province"):
                    self.assertRegex(html, rf'<select name="personal_{name}" required')
                self.assertRegex(html, r'<input name="personal_postal_code" required')

    def test_each_registration_wears_its_portals_colour(self, rows):
        for portal in PORTALS:
            with self.subTest(portal=portal):
                self.assertRegex(
                    self.page(portal), rf'<body class="fth[^"]*" data-portal="{portal}"'
                )

    def test_registration_is_four_steps_with_a_progress_bar(self, rows):
        for portal, (_, _, business, _) in PORTALS.items():
            with self.subTest(portal=portal):
                html = self.page(portal)
                titles = re.findall(r'data-step="\d" data-step-title="([^"]+)"', html)
                self.assertEqual(
                    titles, ["Account", "Where you live", business, "Documents"]
                )
                progress = re.findall(PROGRESS_STEP, html, re.S)
                self.assertEqual(
                    [text(item) for item in progress],
                    ["1 Account", "2 Where you live", f"3 {business}", "4 Documents"],
                )
                self.assertIn("data-progress-bar", html)
                self.assertIn("Step 1 of 4: Account", html)

    def test_the_testing_note_and_preview_show_only_in_development(self, rows):
        for portal in PORTALS:
            with self.subTest(portal=portal):
                with override_settings(DEBUG=False):
                    html = self.page(portal)
                self.assertNotIn("Testing page", html)
                self.assertNotIn("PREVIEW", html)
                with override_settings(DEBUG=True):
                    html = self.page(portal)
                self.assertIn("Testing page", html)
                self.assertIn("PREVIEW", html)

    def test_coordinates_are_hidden_behind_enter_coordinates_instead(self, rows):
        for portal in PORTALS:
            with self.subTest(portal=portal):
                html = self.page(portal)
                pickers = html.count('class="region3-picker')
                self.assertEqual(pickers, 2)
                hidden = re.findall(HIDDEN_COORDINATES, html, re.S)
                self.assertEqual(len(hidden), pickers)
                for block in hidden:
                    self.assertIn("data-latitude", block)
                    self.assertIn("data-longitude", block)
                self.assertEqual(html.count("data-latitude"), pickers)

    def test_each_document_says_what_counts_and_why(self, rows):
        for portal, (_, _, _, count) in PORTALS.items():
            with self.subTest(portal=portal):
                html = self.page(portal)
                tiles = re.findall(r'<label class="fth-doc".*?</label>', html, re.S)
                self.assertEqual(len(tiles), count)
                for tile in tiles:
                    self.assertRegex(tile, r'class="fth-doc-counts">\s*\S')
                    self.assertRegex(tile, r'class="fth-doc-why">\s*\S')
                    self.assertIn("data-doc-type=", tile)

    def test_password_rules_are_shown(self, rows):
        for portal in PORTALS:
            with self.subTest(portal=portal):
                rules = re.search(PASSWORD_RULES, self.page(portal), re.S)
                self.assertIsNotNone(rules)
                self.assertIn("At least 8 characters", rules.group(1))
                self.assertIn("Not only numbers", rules.group(1))

    def test_a_phone_can_go_back_to_sign_in(self, rows):
        for portal, (login, _, _, _) in PORTALS.items():
            with self.subTest(portal=portal):
                bar = re.search(TOP_BAR, self.page(portal), re.S)
                self.assertIsNotNone(bar)
                self.assertIn(f'href="{reverse(login)}"', bar.group(1))
                self.assertIn("Sign in", text(bar.group(1)))

    def test_words_follow_the_glossary(self, rows):
        for portal in PORTALS:
            with self.subTest(portal=portal):
                words = text(self.page(portal)).lower()
                self.assertNotIn("bulk buyer", words)
                self.assertNotIn("mailed code", words)
                self.assertNotIn("approved", words)


@patch("movers.web_views.enum_rows", return_value=[(1, "Other"), (2, "Flatbed")])
class SignInPageTests(SimpleTestCase):
    def page(self, portal):
        response = self.client.get(reverse(PORTALS[portal][0]))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def trouble(self, html):
        block = re.search(TROUBLE, html, re.S)
        self.assertIsNotNone(block)
        return block.group(1)

    def test_each_sign_in_wears_its_portals_colour(self, rows):
        for portal in PORTALS:
            with self.subTest(portal=portal):
                self.assertRegex(
                    self.page(portal), rf'<body class="fth[^"]*" data-portal="{portal}"'
                )

    def test_the_page_offers_sign_in_register_and_one_trouble_link(self, rows):
        for portal, (_, register, _, _) in PORTALS.items():
            with self.subTest(portal=portal):
                html = self.page(portal)
                outside = html.replace(self.trouble(html), "")
                buttons = re.findall(r"(<button[^>]*>)(.*?)</button>", outside, re.S)
                labels = [
                    text(body) for tag, body in buttons if "fth-reveal" not in tag
                ]
                self.assertEqual(labels, ["Sign in"])
                self.assertIn(f'href="{reverse(register)}"', outside)
                self.assertEqual(html.count("Trouble signing in?"), 1)

    def test_recovery_options_are_inside_trouble_signing_in(self, rows):
        for portal in PORTALS:
            with self.subTest(portal=portal):
                block = self.trouble(self.page(portal))
                self.assertIn("I have a Verification Code", block)
                self.assertIn("Contact Farm to Home", block)
        for portal in ("buyer", "mover"):
            with self.subTest(portal=portal):
                block = self.trouble(self.page(portal))
                for form in ('id="verify"', 'id="request-code"', 'id="reapply"'):
                    self.assertIn(form, block)

    def test_recovery_is_worded_without_staff_jargon(self, rows):
        for portal in PORTALS:
            with self.subTest(portal=portal):
                words = text(self.page(portal)).lower()
                for jargon in ("purged", "mailed code", "if eligible", "bulk buyer"):
                    self.assertNotIn(jargon, words)

    def test_the_password_can_be_shown(self, rows):
        for portal in PORTALS:
            with self.subTest(portal=portal):
                html = self.page(portal)
                toggle = re.search(r"<button[^>]*data-fth-reveal[^>]*>", html)
                self.assertIsNotNone(toggle)
                self.assertIn('aria-label="Show password"', toggle.group(0))

    @override_settings(
        CONTACT_PHONE="+63 900 000 0000", CONTACT_EMAIL="help@example.org"
    )
    def test_contact_details_come_from_the_settings(self, rows):
        html = self.page("buyer")
        self.assertIn('href="tel:+639000000000"', html)
        self.assertIn('href="mailto:help@example.org"', html)
