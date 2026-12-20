"""Staff-assisted registration (capstone ticket 19): Staff register a Farmer
without a smartphone, with the scanned documents. The Account is SMS-only,
SMS is on, no password is shown, and review and the mailed Verification Code
work as for any Farmer."""

import json
import os
import re
from unittest import mock, skipUnless

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from dashboard.test_needs_attention import staff_user
from farmers import r2
from farmers.models import Farm, FarmerCodeRequest
from farmers.registration_v2 import DOCUMENT_TYPES
from shared.models import AuditLog, ElectronicDocument, PhoneNumber, SmsSetting, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
URL = "/dashboard/register-farmer/"
PERMISSION = "farmers.register_farmers"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
PDF = b"%PDF-1.4" + b"0" * 64
FIELDS = {
    "firstname": "Rosa",
    "lastname": "Dela Cruz",
    "phonenumber": "0917 333 0020",
    "region": "Region III",
    "province": "Aurora",
    "municipality": "Baler",
    "baranggay": "Barangay I",
    "house_number": "12",
    "street": "Rizal Street",
    "postal_code": "3200",
    "farm_size": "1.5",
    "farm_size_unit": "hectare",
    "farm_region": "Region III",
    "farm_province": "Aurora",
    "farm_municipality": "Baler",
    "farm_barangay": "Barangay I",
    "farm_street": "Farm Road",
    "farm_postal_code": "3200",
}


def documents():
    files = {}
    for index, doc_type in enumerate(DOCUMENT_TYPES, start=1):
        if doc_type == r2.PROFILE_PHOTO:
            files[f"file_{index}"] = SimpleUploadedFile("me.png", PNG, "image/png")
        else:
            files[f"file_{index}"] = SimpleUploadedFile(
                f"doc{index}.pdf", PDF, "application/pdf"
            )
    return files


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class AssistedRegistrationTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        self.staff = staff_user(
            "registering_staff", PERMISSION, "farmers.view_farmer_applications"
        )
        self.client.force_login(self.staff)
        self.storage = mock.MagicMock()
        for patcher in (
            mock.patch.object(r2, "get_client", return_value=self.storage),
            mock.patch.object(r2, "bucket_name", return_value="bucket"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def register(self, **changes):
        return self.client.post(URL, {**FIELDS, **documents(), **changes})

    def test_only_staff_with_the_permission_open_it(self):
        self.client.force_login(staff_user("no_registering"))
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(URL).status_code, 302)

    def test_the_form_asks_for_every_document(self):
        page = self.client.get(URL)
        self.assertEqual(page.status_code, 200)
        for index in range(1, len(DOCUMENT_TYPES) + 1):
            self.assertContains(page, f'name="file_{index}"')
        self.assertContains(page, 'enctype="multipart/form-data"')

    def test_staff_register_an_sms_only_farmer(self):
        response = self.register()
        user = User.objects.get(phone_numbers__mobile_number="+639173330020")
        self.assertRedirects(
            response, f"/dashboard/farmers/{user.pk}/", fetch_redirect_response=False
        )
        self.assertEqual((user.first_name, user.last_name), ("Rosa", "Dela Cruz"))
        self.assertEqual(user.is_verified, 0)
        self.assertEqual(PhoneNumber.objects.get(user=user).is_verified, 0)
        self.assertTrue(Farm.objects.filter(user=user).exists())
        setting = SmsSetting.objects.get(user=user)
        self.assertTrue(setting.enabled)
        self.assertTrue(setting.sms_only)
        self.assertEqual(setting.language, "en")
        # Review and the mailed code work as today.
        self.assertTrue(
            FarmerCodeRequest.objects.filter(
                user=user,
                purpose=FarmerCodeRequest.Purpose.VERIFICATION,
                status=FarmerCodeRequest.Status.PENDING_REVIEW,
            ).exists()
        )
        stored = ElectronicDocument.objects.filter(user=user)
        self.assertEqual(stored.count(), len(DOCUMENT_TYPES))
        self.assertEqual(self.storage.put_object.call_count, len(DOCUMENT_TYPES))
        for document in stored:
            self.assertTrue(document.storage_key.startswith(f"farmers/{user.pk}/"))

    def test_the_house_numbers_and_streets_are_optional(self):
        # Capstone ticket 46: the form marks them optional, not required.
        page = self.client.get(URL).content.decode()
        for name in ("house_number", "street", "farm_house_number", "farm_street"):
            with self.subTest(name=name):
                field = re.search(
                    rf'<label[^>]*>([^<]*)<input name="{name}"[^>]*>', page
                )
                self.assertIn("(optional)", field.group(1))
                self.assertNotIn(" required", field.group(0))
        for name in ("baranggay", "municipality", "province", "farm_barangay"):
            with self.subTest(name=name):
                self.assertRegex(page, rf'<input name="{name}"[^>]* required')

    def test_staff_register_a_farmer_with_no_house_number_or_street(self):
        blanks = {"house_number": "", "street": " ", "farm_street": ""}
        response = self.register(**blanks)
        user = User.objects.get(phone_numbers__mobile_number="+639173330020")
        self.assertRedirects(
            response, f"/dashboard/farmers/{user.pk}/", fetch_redirect_response=False
        )
        self.assertEqual(user.personal_address.street_address, "")
        self.assertEqual(Farm.objects.get(user=user).address.street_address, "")
        # The Farmer's page shows both addresses without a stray comma.
        for view, label in (("information", "Home address"), ("farms", "Address")):
            with self.subTest(view=view):
                page = self.client.get(f"/dashboard/farmers/{user.pk}/?view={view}")
                line = re.search(
                    rf"<dt>{label}</dt><dd>(.*?)(?:<span|</dd>)",
                    page.content.decode(),
                ).group(1)
                self.assertEqual(
                    " ".join(line.split()), "Barangay I, Baler, Aurora 3200"
                )

    def test_a_missing_barangay_is_still_refused(self):
        page = self.register(baranggay="", farm_barangay="")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'role="alert"')
        self.assertFalse(User.objects.filter(first_name="Rosa").exists())

    def test_staff_register_a_farmer_from_a_neighbouring_area(self):
        """Ticket 22: a Farmer outside the Region III catalogue cannot register
        alone; Staff-assisted registration is their way in (Delimitation 1
        also covers neighbouring areas)."""
        outside = {"region": "Region IV-A", "province": "Rizal"}
        outside |= {"municipality": "Tanay", "baranggay": "Plaza Aldea"}
        outside |= {"postal_code": "1980", "farm_region": "Region IV-A"}
        outside |= {"farm_province": "Rizal", "farm_municipality": "Tanay"}
        outside |= {"farm_barangay": "Plaza Aldea", "farm_postal_code": "1980"}
        response = self.register(**outside)
        user = User.objects.get(phone_numbers__mobile_number="+639173330020")
        self.assertRedirects(
            response, f"/dashboard/farmers/{user.pk}/", fetch_redirect_response=False
        )
        self.assertTrue(Farm.objects.filter(user=user).exists())

    def test_who_registered_the_farmer_is_in_the_audit_log(self):
        self.register()
        user = User.objects.get(phone_numbers__mobile_number="+639173330020")
        entry = AuditLog.objects.get(
            action_type="CREATE", target_table="USERS", target_id=user.pk
        )
        self.assertEqual(entry.staff_user, self.staff)
        values = json.loads(entry.new_values)
        self.assertEqual(values["registered_by"], "Staff")
        self.assertTrue(values["sms_only"])

    def test_no_password_is_shown_and_none_can_sign_in(self):
        response = self.register(username="")
        self.assertNotContains(response, "password", status_code=302)
        user = User.objects.get(phone_numbers__mobile_number="+639173330020")
        self.assertTrue(user.username)
        login = self.client.post(
            "/api/farmers/login/",
            {"username": user.username, "password": ""},
            content_type="application/json",
        )
        self.assertNotEqual(login.status_code, 200)

    def test_a_missing_or_wrong_document_is_refused(self):
        wrong = SimpleUploadedFile("id.pdf", b"not a pdf", "application/pdf")
        for changes in ({"file_2": wrong}, {"file_3": ""}):
            with self.subTest(changes=list(changes)):
                page = self.register(**changes)
                self.assertEqual(page.status_code, 200)
                self.assertContains(page, 'role="alert"')
        self.assertFalse(User.objects.filter(first_name="Rosa").exists())
        self.storage.put_object.assert_not_called()

    def test_a_phone_in_use_is_refused(self):
        self.register()
        page = self.register()
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'role="alert"')
        self.assertEqual(User.objects.filter(first_name="Rosa").count(), 1)
