"""Show code and Download letter (capstone ticket 45, ADR 0011): Staff who
issue codes can see an issued Verification Code again, and download its
printable letter, while the code works. Both are POSTs, each is audited, and
the code itself is never written to the audit log."""

import base64
import re
from datetime import timedelta

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from farmers.models import FarmerCodeRequest
from farmers.verification import VALID, verify_farmer_code
from farmers.workflows import (
    issue_farmer_code,
    mark_farmer_code_mailed,
    review_farmer_code_request,
)
from shared.code_workflows import issue_account_code, review_account_code_request
from shared.models import (
    AccountCodeRequest,
    Address,
    AuditLog,
    PhoneNumber,
    SmsSetting,
    User,
)
from shared.registration import resolve_enum_order_id
from shared.test_code_letter import pdf_text

KEY = Fernet.generate_key().decode()
PHONE = "+639171110047"
QUEUE = "dashboard_verification_requests"
MASK = "\u2022\u2022\u2022\u2022-\u2022\u2022\u2022\u2022"
ISSUE_WORK = (
    "view_farmer_code_requests",
    "review_farmer_code_requests",
    "issue_farmer_codes",
    "view_farmer_applications",
)


def staff_with(username, codenames):
    staff = get_user_model().objects.create_user(
        username=username, password="unused", is_staff=True
    )
    group = Group.objects.create(name=f"{username}_work")
    group.permissions.add(
        *Permission.objects.filter(
            content_type__app_label="farmers", codename__in=codenames
        )
    )
    staff.groups.add(group)
    return staff


def dashed(code):
    return f"{code[:4]}-{code[4:]}"


@override_settings(
    CODE_ENCRYPTION_KEY=KEY,
    CODE_LETTER_CONTACT_PHONE="0917 555 0142",
    CODE_LETTER_CONTACT_EMAIL="",
    CODE_LETTER_CONTACT_ADDRESS="",
)
class ShowCodeAndLetterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.issuer = staff_with("code_issuer", ISSUE_WORK)
        cls.viewer = staff_with(
            "code_viewer",
            ("view_farmer_code_requests", "review_farmer_code_requests"),
        )

    def setUp(self):
        self.client.force_login(self.issuer)
        home = Address.objects.create(
            street_address="12 Mabini Street",
            barangay="San Jose",
            municipality_city="Baler",
            province="Aurora",
            postal_code="3200",
        )
        self.farmer = User.objects.create(
            username="reveal_farmer",
            first_name="Rosario",
            last_name="Bautista",
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=0,
            personal_address=home,
        )
        PhoneNumber.objects.create(user=self.farmer, mobile_number=PHONE)
        self.code_request = FarmerCodeRequest.objects.create(
            user=self.farmer, purpose=FarmerCodeRequest.Purpose.VERIFICATION
        )
        review_farmer_code_request(self.code_request.pk, self.issuer, "approve")
        _, self.code, _ = issue_farmer_code(self.code_request.pk, self.issuer)
        self.reveal_url = reverse(
            "dashboard_code_reveal", args=["farmers", self.code_request.pk]
        )
        self.letter_url = reverse(
            "dashboard_code_letter", args=["farmers", self.code_request.pk]
        )

    def audits(self, action):
        return AuditLog.objects.filter(
            action_type=action,
            target_table="FARMER_CODE_REQUESTS",
            target_id=self.code_request.pk,
        )

    def assert_never_logged(self):
        for entry in AuditLog.objects.all():
            for value in (entry.old_values or "", entry.new_values or ""):
                self.assertNotIn(self.code, value)
                self.assertNotIn(dashed(self.code), value)

    def test_the_queue_hides_the_code_behind_show_and_download(self):
        page = self.client.get(reverse(QUEUE), {"status": "code_issued"})
        self.assertContains(page, MASK)
        self.assertContains(page, f'action="{self.reveal_url}"')
        self.assertContains(page, f'action="{self.letter_url}"')
        self.assertContains(page, "Show code")
        self.assertContains(page, "Download letter (PDF)")
        self.assertNotContains(page, self.code)
        detail = self.client.get(
            reverse("dashboard_code_request_detail", args=[self.code_request.pk])
        )
        self.assertContains(detail, f'action="{self.reveal_url}"')
        self.assertNotContains(detail, self.code)

    def test_show_code_reveals_it_and_is_audited(self):
        response = self.client.post(self.reveal_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, dashed(self.code))
        self.assertContains(response, "Rosario Bautista")
        self.assertContains(response, f'action="{self.letter_url}"')
        self.assertIn("no-store", response["Cache-Control"])
        entry = self.audits("CODE_REVEALED").get()
        self.assertEqual(entry.staff_user, self.issuer)
        self.assertEqual(entry.user, self.farmer)
        self.client.post(self.reveal_url)
        self.assertEqual(self.audits("CODE_REVEALED").count(), 2)
        self.assert_never_logged()

    def test_the_letter_downloads_again_while_the_code_works(self):
        for _ in range(2):
            response = self.client.post(self.letter_url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "application/pdf")
            self.assertIn("attachment;", response["Content-Disposition"])
            self.assertNotIn(self.code, response["Content-Disposition"])
            self.assertIn("no-store", response["Cache-Control"])
            text = pdf_text(response.content)
            self.assertIn(dashed(self.code), text)
            self.assertIn("Rosario Bautista", text)
            self.assertIn("12 Mabini Street", text)
            self.assertIn("San Jose, Baler", text)
            self.assertIn("Aurora 3200", text)
            self.assertIn("Phone 0917 555 0142", text)
            self.assertIn("Trouble signing in?", text)
        self.assertEqual(self.audits("CODE_LETTER_DOWNLOADED").count(), 2)
        self.assert_never_logged()

    def test_an_sms_only_farmers_letter_says_to_text_verify(self):
        SmsSetting.objects.create(user=self.farmer, enabled=True, sms_only=True)
        text = pdf_text(self.client.post(self.letter_url).content)
        self.assertIn(f"VERIFY {dashed(self.code)}", text)

    def test_only_issuers_may_show_or_download(self):
        self.client.force_login(self.viewer)
        page = self.client.get(reverse(QUEUE), {"status": "code_issued"})
        self.assertNotContains(page, "Show code")
        self.assertNotContains(page, "Download letter")
        self.assertNotContains(page, MASK)
        for url in (self.reveal_url, self.letter_url):
            with self.subTest(url=url):
                response = self.client.post(url)
                self.assertEqual(response.status_code, 403)
                self.assertNotContains(response, self.code, status_code=403)
        self.assertFalse(AuditLog.objects.filter(action_type="CODE_REVEALED"))

    def test_show_and_download_must_be_posted_with_csrf(self):
        for url in (self.reveal_url, self.letter_url):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 405)
                strict = Client(enforce_csrf_checks=True)
                strict.force_login(self.issuer)
                self.assertEqual(strict.post(url).status_code, 403)

    def assert_refused(self, *, code=None):
        code = code or self.code
        for url in (self.reveal_url, self.letter_url):
            with self.subTest(url=url):
                response = self.client.post(url, follow=True)
                self.assertNotEqual(response.get("Content-Type"), "application/pdf")
                self.assertNotContains(response, code)
                self.assertContains(response, "can no longer be shown")
        self.assertFalse(
            AuditLog.objects.filter(
                action_type__in=("CODE_REVEALED", "CODE_LETTER_DOWNLOADED")
            )
        )

    def test_a_redeemed_code_is_refused(self):
        mark_farmer_code_mailed(self.code_request.pk, self.issuer)
        outcome, _ = verify_farmer_code(PHONE, self.code)
        self.assertEqual(outcome, VALID)
        self.assert_refused()

    def test_an_expired_code_is_refused(self):
        past = timezone.now() - timedelta(minutes=1)
        User.objects.filter(pk=self.farmer.pk).update(verification_code_expires_at=past)
        FarmerCodeRequest.objects.filter(pk=self.code_request.pk).update(
            code_expires_at=past
        )
        self.assert_refused()
        page = self.client.get(reverse(QUEUE), {"status": "code_issued"})
        self.assertNotContains(page, "Show code")

    def test_a_reissued_code_shows_only_the_new_code(self):
        old = self.code
        response = self.client.post(
            reverse("dashboard_code_request_detail", args=[self.code_request.pk]),
            {"action": "reissue_code"},
        )
        new = response.context["issued_code"]["code"]
        self.assertNotEqual(new, old)
        response = self.client.post(self.reveal_url)
        self.assertContains(response, dashed(new))
        self.assertNotContains(response, dashed(old))

    def test_a_code_issued_before_this_change_says_to_reissue(self):
        User.objects.filter(pk=self.farmer.pk).update(verification_code_copy=None)
        page = self.client.get(reverse(QUEUE), {"status": "code_issued"})
        self.assertContains(
            page, "Issued before codes could be shown again; reissue to see it"
        )
        self.assertNotContains(page, "Show code")
        self.assert_refused()

    def test_an_unknown_kind_or_request_is_not_found(self):
        self.assertEqual(
            self.client.post(
                reverse("dashboard_code_reveal", args=["staff", self.code_request.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("dashboard_code_letter", args=["farmers", 999999])
            ).status_code,
            404,
        )

    def test_issuing_shows_the_code_now_with_its_letter(self):
        second = FarmerCodeRequest.objects.create(
            user=User.objects.create(
                username="second_farmer",
                first_name="Second",
                last_name="Farmer",
                role=resolve_enum_order_id("role", "Farmer"),
                is_verified=0,
            ),
            purpose=FarmerCodeRequest.Purpose.VERIFICATION,
        )
        review_farmer_code_request(second.pk, self.issuer, "approve")
        response = self.client.post(
            reverse("dashboard_code_requests"),
            {"request_id": second.pk, "action": "issue"},
            follow=True,
        )
        code = response.context["issued_codes"][0]["code"]
        self.assertContains(response, code)
        letter_url = reverse("dashboard_code_letter", args=["farmers", second.pk])
        self.assertContains(response, f'action="{letter_url}"')
        self.assertNotContains(response, "data:application/pdf")

    def test_an_account_code_can_be_shown_and_downloaded(self):
        buyer = User.objects.create(
            username="reveal_buyer",
            first_name="Maria",
            last_name="Santos",
            role=resolve_enum_order_id("role", "Bulk_Buyer"),
            is_verified=0,
        )
        code_request = AccountCodeRequest.objects.create(user=buyer, kind="businesses")
        review_account_code_request(code_request.pk, self.issuer, "approve")
        _, code, _ = issue_account_code(code_request.pk, self.issuer)
        reveal = reverse("dashboard_code_reveal", args=["businesses", code_request.pk])
        letter = reverse("dashboard_code_letter", args=["businesses", code_request.pk])
        detail = self.client.get(
            reverse(
                "dashboard_account_code_request_detail",
                args=["businesses", code_request.pk],
            )
        )
        self.assertContains(detail, f'action="{reveal}"')
        self.assertContains(self.client.post(reveal), dashed(code))
        text = pdf_text(self.client.post(letter).content)
        self.assertIn(dashed(code), text)
        self.assertIn("verify your Buyer Account", text)
        self.assertEqual(
            AuditLog.objects.filter(
                target_table="ACCOUNT_CODE_REQUESTS",
                target_id=code_request.pk,
                action_type__in=("CODE_REVEALED", "CODE_LETTER_DOWNLOADED"),
            ).count(),
            2,
        )
        # The kind in the address must be the request's own.
        wrong = reverse("dashboard_code_reveal", args=["movers", code_request.pk])
        self.assertEqual(self.client.post(wrong).status_code, 404)


@override_settings(CODE_ENCRYPTION_KEY="")
class WithoutAKeyTests(TestCase):
    """No CODE_ENCRYPTION_KEY: as before, the code is shown once, just after
    it is issued, with its letter in the same page; nothing is kept."""

    def setUp(self):
        self.issuer = staff_with("once_issuer", ISSUE_WORK)
        self.client.force_login(self.issuer)
        self.farmer = User.objects.create(
            username="once_farmer",
            first_name="Juan",
            last_name="Dela Cruz",
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=0,
        )
        self.code_request = FarmerCodeRequest.objects.create(
            user=self.farmer, purpose=FarmerCodeRequest.Purpose.VERIFICATION
        )
        review_farmer_code_request(self.code_request.pk, self.issuer, "approve")

    def test_the_code_and_its_letter_are_shown_once_and_nothing_is_kept(self):
        response = self.client.post(
            reverse("dashboard_code_requests"),
            {"request_id": self.code_request.pk, "action": "issue"},
            follow=True,
        )
        code = response.context["issued_codes"][0]["code"]
        self.assertContains(response, "CODE_ENCRYPTION_KEY")
        match = re.search(
            r'href="data:application/pdf;base64,([^"]+)"', response.content.decode()
        )
        self.assertIsNotNone(match)
        self.assertIn(dashed(code), pdf_text(base64.b64decode(match.group(1))))
        self.assertIsNone(
            User.objects.values_list("verification_code_copy", flat=True).get(
                pk=self.farmer.pk
            )
        )
        again = self.client.get(reverse(QUEUE), {"status": "code_issued"})
        self.assertNotContains(again, code)
        self.assertNotContains(again, "data:application/pdf")
        self.assertNotContains(again, "Show code")
        self.assertContains(again, "shown only once")
        reveal = reverse(
            "dashboard_code_reveal", args=["farmers", self.code_request.pk]
        )
        self.assertNotContains(self.client.post(reveal, follow=True), code)


@override_settings(CODE_ENCRYPTION_KEY=KEY)
class LetterWithoutStreetTests(TestCase):
    def test_a_letter_with_no_house_number_or_street_reads_cleanly(self):
        issuer = staff_with("street_issuer", ISSUE_WORK)
        self.client.force_login(issuer)
        home = Address.objects.create(
            street_address=None,
            barangay="San Jose",
            municipality_city="Baler",
            province="Aurora",
            postal_code="3200",
        )
        farmer = User.objects.create(
            username="streetless_farmer",
            first_name="Ana",
            last_name="Reyes",
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=0,
            personal_address=home,
        )
        code_request = FarmerCodeRequest.objects.create(
            user=farmer, purpose=FarmerCodeRequest.Purpose.VERIFICATION
        )
        review_farmer_code_request(code_request.pk, issuer, "approve")
        issue_farmer_code(code_request.pk, issuer)
        response = self.client.post(
            reverse("dashboard_code_letter", args=["farmers", code_request.pk])
        )
        text = pdf_text(response.content)
        self.assertIn("Ana Reyes San Jose, Baler Aurora 3200", text)
        self.assertNotIn("None", text)
        self.assertNotIn(" , ", text)
        page = self.client.post(
            reverse("dashboard_code_reveal", args=["farmers", code_request.pk])
        )
        self.assertNotContains(page, "None")
