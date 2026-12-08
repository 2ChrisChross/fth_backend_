import os
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.hashers import check_password
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from shared.models import (
    Conversation,
    ConversationMessage,
    EnumeratedValue,
    MessageImage,
    MessageReport,
    MockBuyer,
    User,
)


@skipUnless(os.environ.get("FTH_DATABASE_TESTS") == "1", "Requires a test database")
@override_settings(ENABLE_MOCK_BUYERS=True)
class MockBuyerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        EnumeratedValue.objects.get_or_create(
            type="role", value="Farmer", defaults={"ordering": 1}
        )
        EnumeratedValue.objects.get_or_create(
            type="role", value="Bulk_Buyer", defaults={"ordering": 2}
        )
        from shared.registration import resolve_enum_order_id

        role = resolve_enum_order_id("role", "Farmer")
        cls.farmer = User.objects.create(
            username="mock_owner", role=role, is_verified=1
        )
        cls.other = User.objects.create(
            username="other_farmer", role=role, is_verified=1
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.farmer)
        self.other_client = APIClient()
        self.other_client.force_authenticate(user=self.other)

    def create_mock(self):
        result = self.client.post(
            "/api/farmers/mock-buyers/", {"name": "Demo buyer"}, format="json"
        )
        self.assertEqual(result.status_code, 201, result.data)
        return result.data

    def test_isolation_timing_idempotence_and_deletion(self):
        data = self.create_mock()
        mock_id = data["id"]
        conversation_id = data["conversation"]["conversation_id"]
        mock = MockBuyer.objects.get(pk=mock_id)
        self.assertFalse(check_password("anything", mock.buyer.password_hash))
        self.assertTrue(data["conversation"]["participant"]["is_mock"])
        self.assertEqual(
            self.other_client.post(
                "/api/farmers/conversations/",
                {"recipient_id": mock.buyer_id},
                format="json",
            ).status_code,
            404,
        )
        self.assertEqual(
            self.other_client.delete(
                f"/api/farmers/mock-buyers/{mock_id}/"
            ).status_code,
            404,
        )
        url = f"/api/farmers/conversations/{conversation_id}/messages/"
        sent = self.client.post(url, {"body": "Hello"}, format="json")
        reply_url = (
            f"/api/farmers/mock-buyers/{mock_id}/replies/{sent.data['message_id']}/"
        )
        self.assertEqual(self.client.post(reply_url).status_code, 409)
        ConversationMessage.objects.filter(pk=sent.data["message_id"]).update(
            created_at=timezone.now() - timedelta(seconds=11)
        )
        self.assertEqual(self.client.post(reply_url).status_code, 201)
        self.assertEqual(self.client.post(reply_url).status_code, 200)
        self.assertEqual(
            ConversationMessage.objects.filter(conversation_id=conversation_id).count(),
            2,
        )
        self.assertEqual(
            self.client.post(
                f"/api/farmers/conversations/{conversation_id}/report/",
                {"reason": "test report"},
                format="json",
            ).status_code,
            201,
        )
        other_buyer = User.objects.create(
            username="real_buyer", role=mock.buyer.role, is_verified=1
        )
        real_conversation = self.client.post(
            "/api/farmers/conversations/",
            {"recipient_id": other_buyer.pk},
            format="json",
        )
        self.assertEqual(real_conversation.status_code, 201)
        MessageImage.objects.create(
            message_id=sent.data["message_id"],
            storage_key="messages/test",
            upload_key="pending/test",
            content_type="image/png",
            file_size=20,
        )
        with patch("farmers.mock_buyers.r2.delete_object") as delete:
            self.assertEqual(
                self.client.delete(f"/api/farmers/mock-buyers/{mock_id}/").status_code,
                204,
            )
            delete.assert_called_once_with("messages/test")
        self.assertFalse(Conversation.objects.filter(pk=conversation_id).exists())
        self.assertTrue(
            Conversation.objects.filter(
                pk=real_conversation.data["conversation_id"]
            ).exists()
        )
        self.assertFalse(
            MessageReport.objects.filter(conversation_id=conversation_id).exists()
        )
        self.assertFalse(User.objects.filter(pk=mock.buyer_id).exists())

    def test_image_delete_failure_is_retryable(self):
        data = self.create_mock()
        mock_id = data["id"]
        conversation_id = data["conversation"]["conversation_id"]
        message = ConversationMessage.objects.create(
            conversation_id=conversation_id, sender=self.farmer, body="photo"
        )
        MessageImage.objects.create(
            message=message,
            storage_key="messages/fail",
            upload_key="pending/fail",
            content_type="image/png",
            file_size=20,
        )
        with patch(
            "farmers.mock_buyers.r2.delete_object",
            side_effect=RuntimeError("storage unavailable"),
        ):
            self.assertEqual(
                self.client.delete(f"/api/farmers/mock-buyers/{mock_id}/").status_code,
                503,
            )
        self.assertTrue(MockBuyer.objects.get(pk=mock_id).deleting)
        self.assertEqual(
            self.client.get(
                f"/api/farmers/conversations/{conversation_id}/messages/"
            ).status_code,
            404,
        )
        with patch("farmers.mock_buyers.r2.delete_object"):
            self.assertEqual(
                self.client.delete(f"/api/farmers/mock-buyers/{mock_id}/").status_code,
                204,
            )

    @override_settings(ENABLE_MOCK_BUYERS=False)
    def test_feature_disabled(self):
        self.assertEqual(
            self.client.post(
                "/api/farmers/mock-buyers/", {"name": "Demo"}, format="json"
            ).status_code,
            404,
        )
