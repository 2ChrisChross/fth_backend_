import os
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from dashboard.test_region3 import BALER
from movers.models import Mover, MoverDocumentUpload, Vehicle
from movers.registration_v2 import (
    DOCUMENT_TYPES,
    MOVER_DOCUMENTS,
    MoverRegistrationV2Serializer,
)
from shared.code_workflows import request_new_account_code
from shared.models import AccountCodeRequest, ElectronicDocument, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "uncommon-password-83915"
PREFIX = MOVER_DOCUMENTS.prefix


def address():
    return {
        "street_address": "Street",
        "barangay": "Barangay",
        "municipality_city": "City",
        "province": "Province",
        "postal_code": "1234",
        "gps_coordinates": "15.1, 120.6",
    }


def payload(username="fleet_v2", phone="09171234567"):
    return {
        "username": username,
        "password": PASSWORD,
        "password_confirm": PASSWORD,
        "first_name": "A",
        "last_name": "B",
        "date_of_birth": "1990-01-01",
        "phone_number": phone,
        "company_name": "Fleet",
        "company_phone": "09170000000",
        "company_email": "fleet@example.com",
        "role": "Mover_Manager",
        "personal_address": address(),
        "company_address": address(),
        "vehicle": {
            "model": "Truck",
            "plate_number": "ABC 123",
            "max_weight_capacity_kg": "1000.00",
            "max_volume_capacity_m3": "10.00",
            "body_type": "Other",
            "is_refrigerated": False,
        },
        "uploads": list(DOCUMENT_TYPES),
    }


def fake_token(name):
    return {
        "key": "pending/" + name,
        "doc_type": PREFIX + name,
        "content_type": "image/png",
        "size": 20,
    }


class MoverRegistrationV2SerializerTests(SimpleTestCase):
    def setUp(self):
        super().setUp()
        # These tests run without a database; registration's phone-in-use
        # check (ticket 03) is covered by shared.test_account_rules.
        phone_check = patch(
            "movers.serializers.phone_number_in_use", return_value=False
        )
        phone_check.start()
        self.addCleanup(phone_check.stop)

    @patch("movers.registration_v2.check_address", return_value=None)
    @patch("farmers.r2.read_upload_token", side_effect=fake_token)
    def test_requires_seven_distinct_document_tokens(self, read, check):
        data = payload()
        serializer = MoverRegistrationV2Serializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(len(serializer.validated_data["upload_payloads"]), 7)
        data["uploads"][6] = data["uploads"][0]
        serializer = MoverRegistrationV2Serializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("uploads", serializer.errors)

    @patch("movers.registration_v2.check_address", return_value=None)
    @patch("farmers.r2.read_upload_token", side_effect=fake_token)
    def test_passwords_must_match(self, read, check):
        data = payload()
        data["password_confirm"] = "something-else-91827"
        serializer = MoverRegistrationV2Serializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("password_confirm", serializer.errors)

    @patch("farmers.r2.read_upload_token", side_effect=fake_token)
    def test_addresses_need_no_street(self, read):
        # Capstone ticket 46, with the real Region III check.
        without = {k: v for k, v in BALER.items() if k != "street_address"}
        for street in (None, "", "   "):
            with self.subTest(street=street):
                address = (
                    without if street is None else {**BALER, "street_address": street}
                )
                data = {
                    **payload(),
                    "personal_address": address,
                    "company_address": address,
                }
                serializer = MoverRegistrationV2Serializer(data=data)
                self.assertTrue(serializer.is_valid(), serializer.errors)
                for name in ("personal_address", "company_address"):
                    stored = serializer.validated_data[name]
                    self.assertEqual(stored["street_address"], "")

    @patch("farmers.r2.read_upload_token")
    def test_barangay_town_province_and_pin_are_still_required(self, read):
        for field in ("barangay", "municipality_city", "province", "gps_coordinates"):
            with self.subTest(field=field):
                address = {**BALER, "street_address": ""}
                del address[field]
                data = {
                    **payload(),
                    "personal_address": BALER,
                    "company_address": address,
                }
                serializer = MoverRegistrationV2Serializer(data=data)
                self.assertFalse(serializer.is_valid())
                self.assertIn("company_address", serializer.errors)
        read.assert_not_called()

    @patch("farmers.r2.read_upload_token")
    @patch("movers.registration_v2.check_address", return_value="Confirm pin.")
    def test_address_must_pass_pin_validation(self, check, read):
        serializer = MoverRegistrationV2Serializer(data=payload())
        self.assertFalse(serializer.is_valid())
        self.assertIn("personal_address", serializer.errors)
        read.assert_not_called()


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@patch("movers.registration_v2.check_address", return_value=None)
@patch("farmers.r2.delete_object")
@patch("farmers.r2.copy_object")
@patch("farmers.r2.verify_upload", return_value='"etag"')
@patch("farmers.r2.read_upload_token", side_effect=fake_token)
class MoverRegistrationV2FlowTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def register(self, username="fleet_v2", phone="09171234567"):
        return APIClient().post(
            "/api/movers/v2/register/", payload(username, phone), format="json"
        )

    def reject_and_purge(self, user):
        AccountCodeRequest.objects.filter(user=user).update(
            status=AccountCodeRequest.Status.REJECTED,
            reviewed_at=timezone.now() - timedelta(days=91),
        )
        ElectronicDocument.objects.filter(user=user).update(
            date_time_uploaded=timezone.now() - timedelta(days=120)
        )
        call_command("purge_rejected_account_documents", kind="movers", verbosity=0)

    def test_register_stores_private_documents_and_links_vehicle_photo(self, *mocks):
        response = self.register()
        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(pk=response.data["user_id"])
        documents = ElectronicDocument.objects.filter(user=user)
        self.assertEqual(documents.count(), 7)
        for document in documents:
            # R2 keeps the original folder, so purging finds older uploads too.
            self.assertTrue(
                document.storage_key.startswith(f"logistics/{user.pk}/documents/")
            )
        vehicle = Vehicle.objects.get(user=user)
        self.assertEqual(documents.get(doc_title="vehicle_photo").vehicle, vehicle)
        self.assertEqual(MoverDocumentUpload.objects.count(), 7)
        self.assertTrue(
            AccountCodeRequest.objects.filter(user=user, kind="movers").exists()
        )

    def test_addresses_without_a_street_are_stored_blank(self, *mocks):
        # Capstone ticket 46: a blank street, never NULL.
        data = payload()
        del data["personal_address"]["street_address"]
        data["company_address"]["street_address"] = "  "
        response = APIClient().post("/api/movers/v2/register/", data, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(pk=response.data["user_id"])
        self.assertEqual(user.personal_address.street_address, "")
        mover = Mover.objects.get(user=user)
        self.assertEqual(mover.address.street_address, "")
        self.assertEqual(mover.address.barangay, "Barangay")

    def test_upload_tokens_cannot_be_reused(self, *mocks):
        self.assertEqual(self.register().status_code, 201)
        # A different phone number, so only the reused upload tokens are at fault.
        response = self.register("fleet_v2_other", phone="09171234568")
        self.assertEqual(response.status_code, 409)
        self.assertFalse(User.objects.filter(username="fleet_v2_other").exists())

    def test_purge_then_reapply_reopens_review(self, read, verify, copy, delete, check):
        user = User.objects.get(pk=self.register().data["user_id"])
        delete.reset_mock()  # registration removes the pending uploads
        MoverDocumentUpload.objects.all().delete()  # fresh tokens below
        self.reject_and_purge(user)
        self.assertEqual(delete.call_count, 7)
        self.assertFalse(
            ElectronicDocument.objects.filter(
                user=user, storage_key__isnull=False
            ).exists()
        )

        # A plain code request cannot reopen review until documents are replaced.
        request_new_account_code(user.username, PASSWORD, "movers")
        self.assertFalse(
            AccountCodeRequest.objects.filter(
                user=user, status=AccountCodeRequest.Status.PENDING_REVIEW
            ).exists()
        )

        response = APIClient().post(
            "/api/movers/v2/reapply/",
            {
                "username": user.username,
                "password": "wrong-password-1",
                "uploads": list(DOCUMENT_TYPES),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 401)

        response = APIClient().post(
            "/api/movers/v2/reapply/",
            {
                "username": user.username,
                "password": PASSWORD,
                "uploads": list(DOCUMENT_TYPES),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        active = ElectronicDocument.objects.filter(
            user=user, date_time_deleted__isnull=True
        )
        self.assertEqual(active.count(), 7)
        self.assertEqual(
            active.get(doc_title="vehicle_photo").vehicle,
            Vehicle.objects.get(user=user),
        )
        latest = AccountCodeRequest.objects.filter(user=user).latest("request_id")
        self.assertEqual(latest.status, AccountCodeRequest.Status.PENDING_REVIEW)

    def test_reapply_refused_while_documents_are_present(self, *mocks):
        user = User.objects.get(pk=self.register().data["user_id"])
        AccountCodeRequest.objects.filter(user=user).update(
            status=AccountCodeRequest.Status.REJECTED, reviewed_at=timezone.now()
        )
        MoverDocumentUpload.objects.all().delete()
        response = APIClient().post(
            "/api/movers/v2/reapply/",
            {
                "username": user.username,
                "password": PASSWORD,
                "uploads": list(DOCUMENT_TYPES),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 409)

    def test_buyer_purge_leaves_movers_documents(
        self, read, verify, copy, delete, check
    ):
        user = User.objects.get(pk=self.register().data["user_id"])
        delete.reset_mock()  # registration removes the pending uploads
        AccountCodeRequest.objects.filter(user=user).update(
            status=AccountCodeRequest.Status.REJECTED,
            reviewed_at=timezone.now() - timedelta(days=91),
        )
        call_command("purge_rejected_buyer_documents", verbosity=0)
        delete.assert_not_called()

    def test_unknown_numeric_body_type_is_rejected(self, *mocks):
        data = payload("fleet_bad_body")
        data["vehicle"]["body_type"] = "987654"
        response = APIClient().post("/api/movers/v2/register/", data, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("vehicle", response.data)
        self.assertFalse(User.objects.filter(username="fleet_bad_body").exists())
