import os
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from businesses.registration_v2 import DOCUMENT_TYPES, PREFIX
from shared.models import AccountCodeRequest, AuditLog, ElectronicDocument, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class BuyerDocumentRetentionTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        self.user = User.objects.create(
            username="retention_buyer",
            password_hash=make_password("Password-for-test-271"),
            role=resolve_enum_order_id("role", "Bulk_Buyer"),
            is_verified=0,
        )
        self.document = ElectronicDocument.objects.create(
            user=self.user,
            doc_title="national_id",
            storage_key=f"businesses/{self.user.pk}/documents/example.png",
            date_time_uploaded=timezone.now() - timedelta(days=120),
        )
        self.rejected = AccountCodeRequest.objects.create(
            user=self.user,
            kind="businesses",
            status=AccountCodeRequest.Status.REJECTED,
            reviewed_at=timezone.now() - timedelta(days=91),
        )

    @patch("farmers.r2.delete_object")
    def test_latest_pending_request_prevents_purge(self, delete):
        pending = AccountCodeRequest.objects.create(user=self.user, kind="businesses")
        call_command("purge_rejected_buyer_documents", verbosity=0)
        self.document.refresh_from_db()
        self.assertIsNotNone(self.document.storage_key)
        delete.assert_not_called()
        pending.status = AccountCodeRequest.Status.REJECTED
        pending.reviewed_at = timezone.now() - timedelta(days=91)
        pending.save(update_fields=["status", "reviewed_at"])
        call_command("purge_rejected_buyer_documents", verbosity=0, dry_run=True)
        delete.assert_not_called()
        call_command("purge_rejected_buyer_documents", verbosity=0)
        self.document.refresh_from_db()
        self.assertIsNone(self.document.storage_key)
        self.assertIsNotNone(self.document.date_time_deleted)
        delete.assert_called_once()

    @patch("farmers.r2.delete_object")
    def test_approved_document_is_retained(self, delete):
        AuditLog.objects.create(
            user=self.user,
            target_table="ACCOUNT_CODE_REQUESTS",
            action_type="CODE_REQUEST_APPROVED",
            created_at=timezone.now() - timedelta(days=100),
        )
        call_command("purge_rejected_buyer_documents", verbosity=0)
        self.document.refresh_from_db()
        self.assertIsNotNone(self.document.storage_key)
        delete.assert_not_called()

    @patch("farmers.r2.delete_object")
    @patch("farmers.r2.copy_object")
    @patch("farmers.r2.verify_upload", return_value='"etag"')
    @patch("farmers.r2.read_upload_token")
    def test_reapply_replaces_purged_documents(self, read, verify, copy, delete):
        self.document.storage_key = None
        self.document.date_time_deleted = timezone.now()
        self.document.save(update_fields=["storage_key", "date_time_deleted"])
        read.side_effect = lambda name: {
            "key": "pending/" + name,
            "doc_type": PREFIX + name,
            "content_type": "image/png",
            "size": 20,
        }
        response = APIClient().post(
            "/api/businesses/v2/reapply/",
            {
                "username": self.user.username,
                "password": "Password-for-test-271",
                "uploads": list(DOCUMENT_TYPES),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            self.user.electronic_documents.filter(
                date_time_deleted__isnull=True
            ).count(),
            4,
        )
        self.assertTrue(
            AccountCodeRequest.objects.filter(
                user=self.user, status=AccountCodeRequest.Status.PENDING_REVIEW
            ).exists()
        )
