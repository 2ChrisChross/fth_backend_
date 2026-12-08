import os
from unittest import skipUnless
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from shared.conversations import MessageInput
from shared.models import User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


class MessageInputTests(SimpleTestCase):
    def test_mock_buyer_controls_are_feature_gated(self):
        url = "/users/frontend_access/farmers/dashboard/"
        with override_settings(ENABLE_MOCK_BUYERS=False):
            self.assertNotContains(self.client.get(url), 'id="mock-buyer-form"')
        with override_settings(ENABLE_MOCK_BUYERS=True):
            self.assertContains(self.client.get(url), 'id="mock-buyer-form"')

    def test_legacy_message_endpoints_are_removed(self):
        for path in (
            "/api/farmers/messages/",
            "/api/businesses/farmer-messages/",
            "/api/logistics/farmer-messages/",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)
                self.assertEqual(self.client.post(path).status_code, 404)

    def test_dashboards_include_labeled_example_and_message_icons(self):
        for role, participant in (("farmers", "Bulk buyer"), ("businesses", "Farmer")):
            with self.subTest(role=role):
                response = self.client.get(f"/users/frontend_access/{role}/dashboard/")
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Preview only")
                self.assertContains(
                    response,
                    f"Example contact &#10003; &middot; {participant}",
                    html=False,
                )
                self.assertContains(response, 'data-view="messages"><svg', count=2)
                self.assertNotContains(response, "Earlier one-way messages")

    def test_requires_content_and_limits_images(self):
        serializer = MessageInput(data={"body": "", "uploads": []})
        self.assertFalse(serializer.is_valid())
        serializer = MessageInput(data={"uploads": ["token"] * 6})
        self.assertFalse(serializer.is_valid())
        serializer = MessageInput(data={"uploads": ["token"]})
        self.assertTrue(serializer.is_valid(), serializer.errors)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ConversationTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        cls.buyer = User.objects.create(
            username="message_buyer",
            role=resolve_enum_order_id("role", "Bulk_Buyer"),
            is_verified=1,
        )
        cls.farmer = User.objects.create(
            username="message_farmer",
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=1,
        )
        cls.logistics = User.objects.create(
            username="message_logistics",
            role=resolve_enum_order_id("role", "Logistics_Manager"),
            is_verified=1,
        )

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_two_way_unread_block_report_and_isolation(self):
        buyer = self.client_for(self.buyer)
        farmer = self.client_for(self.farmer)
        other = self.client_for(self.logistics)
        response = buyer.post(
            "/api/businesses/conversations/",
            {"recipient_id": self.farmer.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        conversation_id = response.data["conversation_id"]
        buyer_url = f"/api/businesses/conversations/{conversation_id}/"
        farmer_url = f"/api/farmers/conversations/{conversation_id}/"
        self.assertEqual(
            other.get(
                f"/api/logistics/conversations/{conversation_id}/messages/"
            ).status_code,
            404,
        )
        sent = buyer.post(buyer_url + "messages/", {"body": "Hello"}, format="json")
        self.assertEqual(sent.status_code, 201)
        self.assertEqual(
            farmer.get("/api/farmers/conversations/").data[0]["unread_count"], 1
        )
        self.assertEqual(
            farmer.post(
                farmer_url + "read/",
                {"message_id": sent.data["message_id"]},
                format="json",
            ).status_code,
            200,
        )
        self.assertEqual(
            farmer.get("/api/farmers/conversations/").data[0]["unread_count"], 0
        )
        self.assertEqual(
            farmer.post(
                farmer_url + "messages/", {"body": "Reply"}, format="json"
            ).status_code,
            201,
        )
        self.assertEqual(
            farmer.post(
                farmer_url + "report/", {"reason": "Concern"}, format="json"
            ).status_code,
            201,
        )
        self.assertEqual(
            farmer.post(farmer_url + "block/", {}, format="json").status_code, 200
        )
        self.assertEqual(
            buyer.post(
                buyer_url + "messages/", {"body": "Blocked"}, format="json"
            ).status_code,
            403,
        )
        self.assertEqual(buyer.get(buyer_url + "messages/").status_code, 200)
        self.assertEqual(farmer.delete(farmer_url + "block/").status_code, 200)
        self.assertEqual(
            buyer.post(
                buyer_url + "messages/", {"body": "Hello again"}, format="json"
            ).status_code,
            201,
        )

    @patch("shared.conversations.r2.delete_object")
    @patch("shared.conversations.r2.copy_object")
    @patch("shared.conversations.r2.verify_upload")
    @patch("shared.conversations.r2.read_upload_token")
    def test_image_tokens_are_conversation_and_sender_bound(
        self, read, verify, copy, delete
    ):
        buyer = self.client_for(self.buyer)
        conversation = buyer.post(
            "/api/businesses/conversations/",
            {"recipient_id": self.farmer.pk},
            format="json",
        ).data
        conversation_id = conversation["conversation_id"]
        url = f"/api/businesses/conversations/{conversation_id}/messages/"
        read.return_value = {
            "key": "pending/image.jpg",
            "doc_type": f"message:{conversation_id}",
            "user_id": self.farmer.pk,
            "content_type": "image/jpeg",
            "size": 20,
        }
        self.assertEqual(
            buyer.post(url, {"uploads": ["token"]}, format="json").status_code, 400
        )
        read.return_value["user_id"] = self.buyer.pk
        verify.return_value = '"etag"'
        self.assertEqual(
            buyer.post(url, {"uploads": ["token"]}, format="json").status_code, 201
        )
        self.assertEqual(copy.call_args.kwargs["expected_etag"], '"etag"')
        self.assertEqual(
            buyer.post(url, {"uploads": ["token"]}, format="json").status_code, 409
        )
