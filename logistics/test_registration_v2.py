import os
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import resolve
from django.utils import timezone
from rest_framework.test import APIClient

from logistics.models import LogisticsDocumentUpload, Vehicle
from logistics.registration_v2 import (
    DOCUMENT_TYPES,
    LOGISTICS_DOCUMENTS,
    LogisticsRegistrationV2Serializer,
)
from shared.code_workflows import request_new_account_code
from shared.models import AccountCodeRequest, ElectronicDocument, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "uncommon-password-83915"
PREFIX = LOGISTICS_DOCUMENTS.prefix


def address():
    return {
        "street_address": "Street",
        "barangay": "Barangay",
        "municipality_city": "City",
        "province": "Province",
        "postal_code": "1234",
        "gps_coordinates": "15.1, 120.6",
    }


def payload(username="fleet_v2"):
    return {
        "username": username,
        "password": PASSWORD,
        "password_confirm": PASSWORD,
        "first_name": "A",
        "last_name": "B",
        "date_of_birth": "1990-01-01",
        "phone_number": "09171234567",
        "company_name": "Fleet",
        "company_phone": "09170000000",
        "company_email": "fleet@example.com",
        "role": "Logistics_Manager",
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


class LogisticsRegistrationV2SerializerTests(SimpleTestCase):
    def test_routes(self):
        for path in (
            "/api/logistics/v2/register/upload-urls/",
            "/api/logistics/v2/register/",
            "/api/logistics/v2/reapply/",
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    resolve(path).func.__module__, "logistics.registration_v2"
                )

    @patch("logistics.registration_v2.check_address", return_value=None)
    @patch("farmers.r2.read_upload_token", side_effect=fake_token)
    def test_requires_seven_distinct_document_tokens(self, read, check):
        data = payload()
        serializer = LogisticsRegistrationV2Serializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(len(serializer.validated_data["upload_payloads"]), 7)
        data["uploads"][6] = data["uploads"][0]
        serializer = LogisticsRegistrationV2Serializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("uploads", serializer.errors)

    @patch("logistics.registration_v2.check_address", return_value=None)
    @patch("farmers.r2.read_upload_token", side_effect=fake_token)
    def test_passwords_must_match(self, read, check):
        data = payload()
        data["password_confirm"] = "something-else-91827"
        serializer = LogisticsRegistrationV2Serializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("password_confirm", serializer.errors)

    @patch("farmers.r2.read_upload_token")
    @patch("logistics.registration_v2.check_address", return_value="Confirm pin.")
    def test_address_must_pass_pin_validation(self, check, read):
        serializer = LogisticsRegistrationV2Serializer(data=payload())
        self.assertFalse(serializer.is_valid())
        self.assertIn("personal_address", serializer.errors)
        read.assert_not_called()


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@patch("logistics.registration_v2.check_address", return_value=None)
@patch("farmers.r2.delete_object")
@patch("farmers.r2.copy_object")
@patch("farmers.r2.verify_upload", return_value='"etag"')
@patch("farmers.r2.read_upload_token", side_effect=fake_token)
class LogisticsRegistrationV2FlowTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def register(self, username="fleet_v2"):
        return APIClient().post(
            "/api/logistics/v2/register/", payload(username), format="json"
        )

    def reject_and_purge(self, user):
        AccountCodeRequest.objects.filter(user=user).update(
            status=AccountCodeRequest.Status.REJECTED,
            reviewed_at=timezone.now() - timedelta(days=91),
        )
        ElectronicDocument.objects.filter(user=user).update(
            date_time_uploaded=timezone.now() - timedelta(days=120)
        )
        call_command("purge_rejected_account_documents", kind="logistics", verbosity=0)

    def test_register_stores_private_documents_and_links_vehicle_photo(self, *mocks):
        response = self.register()
        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(pk=response.data["user_id"])
        documents = ElectronicDocument.objects.filter(user=user)
        self.assertEqual(documents.count(), 7)
        for document in documents:
            self.assertTrue(
                document.storage_key.startswith(f"logistics/{user.pk}/documents/")
            )
        vehicle = Vehicle.objects.get(user=user)
        self.assertEqual(documents.get(doc_title="vehicle_photo").vehicle, vehicle)
        self.assertEqual(LogisticsDocumentUpload.objects.count(), 7)
        self.assertTrue(
            AccountCodeRequest.objects.filter(user=user, kind="logistics").exists()
        )

    def test_upload_tokens_cannot_be_reused(self, *mocks):
        self.assertEqual(self.register().status_code, 201)
        response = self.register("fleet_v2_other")
        self.assertEqual(response.status_code, 409)
        self.assertFalse(User.objects.filter(username="fleet_v2_other").exists())

    def test_purge_then_reapply_reopens_review(self, read, verify, copy, delete, check):
        user = User.objects.get(pk=self.register().data["user_id"])
        delete.reset_mock()  # registration removes the pending uploads
        LogisticsDocumentUpload.objects.all().delete()  # fresh tokens below
        self.reject_and_purge(user)
        self.assertEqual(delete.call_count, 7)
        self.assertFalse(
            ElectronicDocument.objects.filter(
                user=user, storage_key__isnull=False
            ).exists()
        )

        # A plain code request cannot reopen review until documents are replaced.
        request_new_account_code(user.username, PASSWORD, "logistics")
        self.assertFalse(
            AccountCodeRequest.objects.filter(
                user=user, status=AccountCodeRequest.Status.PENDING_REVIEW
            ).exists()
        )

        response = APIClient().post(
            "/api/logistics/v2/reapply/",
            {
                "username": user.username,
                "password": "wrong-password-1",
                "uploads": list(DOCUMENT_TYPES),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 401)

        response = APIClient().post(
            "/api/logistics/v2/reapply/",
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
        LogisticsDocumentUpload.objects.all().delete()
        response = APIClient().post(
            "/api/logistics/v2/reapply/",
            {
                "username": user.username,
                "password": PASSWORD,
                "uploads": list(DOCUMENT_TYPES),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 409)

    def test_buyer_purge_leaves_logistics_documents(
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
        response = APIClient().post("/api/logistics/v2/register/", data, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("vehicle", response.data)
        self.assertFalse(User.objects.filter(username="fleet_bad_body").exists())
