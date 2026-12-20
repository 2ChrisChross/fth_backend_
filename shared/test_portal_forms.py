"""Portal forms after the UI/UX research (capstone ticket 47): the
Verification Code field, hints instead of placeholders, no number inputs,
date of birth in three fields, the error summary and help on every page.

These read the rendered pages (HTTP) or, for templates no page renders
without a signed-in user, the template files themselves.
"""

import re
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from shared.verification_codes import CODE_INPUT_MAX_LENGTH

ROOT = Path(settings.BASE_DIR)
SIGN_IN = ("farmer_web_login", "buyer_web_login", "mover_web_login")
REGISTER = ("farmer_registration_preview", "buyer_web_register", "mover_web_register")
SUMMARY = r"(<div[^>]*data-error-summary[^>]*>)(.*?)</div>"
BIRTH_DATE = r"<fieldset[^>]*data-date-of-birth[^>]*>(.*?)</fieldset>"
DATE_PARTS = (("day", "Day"), ("month", "Month"), ("year", "Year"))
PORTAL_TEMPLATES = ("farmers", "businesses", "movers", "shared", "dashboard")
# Developer tools, never shown to Farmers, Buyers, Movers or Staff at work.
DEVELOPER_PAGES = {"simulator.html", "region3_picker.html"}


def tag(html, pattern):
    """The first start tag matching `pattern` (a regex inside the tag)."""
    found = re.search(rf"<(?:input|select|textarea)\b[^>]*{pattern}[^>]*>", html)
    return found.group(0) if found else None


def attr(start_tag, name):
    found = re.search(rf'\s{name}="([^"]*)"', start_tag)
    return found.group(1) if found else None


def portal_templates():
    for app in PORTAL_TEMPLATES:
        for path in sorted((ROOT / app / "templates").rglob("*.html")):
            if path.name not in DEVELOPER_PAGES:
                yield path


@patch("movers.web_views.enum_rows", return_value=[(1, "Other"), (2, "Flatbed")])
class VerificationCodeFieldTests(SimpleTestCase):
    def test_the_code_field_takes_a_pasted_code_with_spaces_or_dashes(self, rows):
        for name in SIGN_IN:
            with self.subTest(page=name):
                html = self.client.get(reverse(name)).content.decode()
                field = tag(html, r'name="verification_code"')
                self.assertIsNotNone(field)
                self.assertEqual(attr(field, "type"), "text")
                self.assertEqual(attr(field, "maxlength"), str(CODE_INPUT_MAX_LENGTH))
                self.assertEqual(attr(field, "autocomplete"), "one-time-code")
                self.assertEqual(attr(field, "autocapitalize"), "characters")
                self.assertEqual(attr(field, "spellcheck"), "false")
                self.assertEqual(html.count('name="verification_code"'), 1)

    def test_the_code_field_says_what_the_code_looks_like(self, rows):
        for name in SIGN_IN:
            with self.subTest(page=name):
                html = self.client.get(reverse(name)).content.decode()
                field = tag(html, r'name="verification_code"')
                hint_id = attr(field, "aria-describedby")
                self.assertTrue(hint_id)
                hint = re.search(rf'id="{hint_id}"[^>]*>(.*?)<', html).group(1)
                self.assertIn("8 letters and numbers", hint)
                self.assertIn("ABCD-EFGH", hint)
                self.assertIn("spaces and dashes are fine", hint.lower())


class PortalTemplateTests(SimpleTestCase):
    def test_no_number_inputs_are_left_in_the_portal_templates(self):
        for path in portal_templates():
            with self.subTest(template=str(path.relative_to(ROOT))):
                self.assertFalse('type="number"' in path.read_text(encoding="utf-8"))

    def test_examples_are_in_hints_not_placeholders(self):
        example = re.compile(r'placeholder="(e\.g\.|for example|0917|09XX)', re.I)
        for path in portal_templates():
            with self.subTest(template=str(path.relative_to(ROOT))):
                self.assertIsNone(example.search(path.read_text(encoding="utf-8")))


@patch("movers.web_views.enum_rows", return_value=[(1, "Other"), (2, "Flatbed")])
class RegistrationErrorTests(SimpleTestCase):
    def page(self, name):
        response = self.client.get(reverse(name))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_each_registration_has_an_error_summary_at_the_top(self, rows):
        for name in REGISTER:
            with self.subTest(page=name):
                html = self.page(name)
                box = re.search(SUMMARY, html, re.S)
                self.assertIsNotNone(box)
                start, inside = box.groups()
                self.assertIn('role="alert"', start)
                self.assertIn('tabindex="-1"', start)
                self.assertIn(" hidden", start)
                self.assertIn("There is a problem", inside)
                self.assertIn("data-error-summary-list", inside)
                self.assertLess(html.index("data-error-summary"), html.index("<form"))

    def test_only_the_four_steps_are_marked_as_steps(self, rows):
        # registration.js finds its steps by data-step; a field must not
        # carry it (number fields use data-places).
        for name in REGISTER:
            with self.subTest(page=name):
                self.assertEqual(self.page(name).count("data-step="), 4)


@patch("movers.web_views.enum_rows", return_value=[(1, "Other"), (2, "Flatbed")])
class DateOfBirthTests(SimpleTestCase):
    def test_date_of_birth_is_asked_as_day_month_and_year(self, rows):
        for name in ("buyer_web_register", "mover_web_register"):
            with self.subTest(page=name):
                html = self.client.get(reverse(name)).content.decode()
                group = re.search(BIRTH_DATE, html, re.S)
                self.assertIsNotNone(group)
                inside = group.group(1)
                self.assertIn("<legend>Date of birth</legend>", inside)
                for part, label in DATE_PARTS:
                    field = tag(inside, rf'autocomplete="bday-{part}"')
                    self.assertIsNotNone(field, part)
                    self.assertEqual(attr(field, "type"), "text")
                    self.assertEqual(attr(field, "inputmode"), "numeric")
                    self.assertIn(f">{label}<", inside)
                self.assertIsNotNone(tag(inside, r'type="hidden" name="date_of_birth"'))
                self.assertNotIn('type="date" name="date_of_birth"', html)
                self.assertIn('data-error-for="date_of_birth"', inside)

    def test_the_farmer_registration_asks_no_date_of_birth(self, rows):
        html = self.client.get(reverse("farmer_registration_preview")).content.decode()
        self.assertNotIn("data-date-of-birth", html)


CONTACT = '<section class="fth-contact"'


@patch("movers.web_views.enum_rows", return_value=[(1, "Other"), (2, "Flatbed")])
class HelpOnEveryPageTests(SimpleTestCase):
    """WCAG 3.2.6 Consistent Help: "Contact Farm to Home" in the same place."""

    def test_every_signed_in_portal_page_ends_with_contact_farm_to_home(self, rows):
        for name in (
            "farmer_web_dashboard",
            "buyer_web_dashboard",
            "mover_web_dashboard",
        ):
            with self.subTest(page=name):
                html = self.client.get(reverse(name)).content.decode()
                self.assertEqual(html.count(CONTACT), 1)
                main = html[html.index('<main class="fth-main') : html.index("</main>")]
                after = main[main.index(CONTACT) :]
                self.assertIn("Contact Farm to Home", after)
                self.assertRegex(after, r"</section>\s*</footer>\s*$")

    def test_registration_pages_end_with_it_too(self, rows):
        for name in REGISTER:
            with self.subTest(page=name):
                html = self.client.get(reverse(name)).content.decode()
                self.assertEqual(html.count(CONTACT), 1)
                main = html[
                    html.index('<main class="fth-reg-main') : html.index("</main>")
                ]
                self.assertRegex(main[main.index(CONTACT) :], r"</section>\s*$")

    def test_sign_in_pages_keep_it_under_trouble_signing_in(self, rows):
        for name in SIGN_IN:
            with self.subTest(page=name):
                html = self.client.get(reverse(name)).content.decode()
                self.assertEqual(html.count(CONTACT), 1)

    @override_settings(
        CONTACT_PHONE="+63 900 000 0000", CONTACT_EMAIL="help@example.org"
    )
    def test_the_frame_uses_the_contact_settings(self, rows):
        html = self.client.get(reverse("buyer_web_dashboard")).content.decode()
        self.assertIn('href="tel:+639000000000"', html)
        self.assertIn('href="mailto:help@example.org"', html)


class StaffPagesHaveNoContactTests(TestCase):
    def test_staff_pages_do_not_tell_staff_to_contact_farm_to_home(self):
        staff = get_user_model().objects.create_superuser(
            username="help_staff", password="LocalStaff!482"
        )
        self.client.force_login(staff)
        page = self.client.get("/dashboard/")
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, CONTACT)
