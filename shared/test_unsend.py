"""Unsending a chat message (capstone ticket 36)."""

import os
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from shared.models import ConversationMessage, MessageImage, User
from shared.registration import resolve_enum_order_id
from shared.unsend import NOT_SENDER, TOO_LATE, unsend_refusal, unsend_until

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"

SENT = datetime(2026, 12, 20, 9, 0, tzinfo=dt_timezone.utc)


def message(sender_id=1, unsent_at=None):
    return SimpleNamespace(sender_id=sender_id, created_at=SENT, unsent_at=unsent_at)


def person(pk):
    return SimpleNamespace(pk=pk)


@override_settings(MESSAGE_UNSEND_MINUTES=15)
class UnsendRuleTests(SimpleTestCase):
    def test_the_sender_may_unsend_until_the_limit_and_not_after(self):
        self.assertEqual(unsend_until(message()), SENT + timedelta(minutes=15))
        at_limit = SENT + timedelta(minutes=15)
        self.assertIsNone(unsend_refusal(message(), person(1), at_limit))
        late = at_limit + timedelta(seconds=1)
        self.assertEqual(unsend_refusal(message(), person(1), late), TOO_LATE)

    def test_only_the_sender_may_unsend(self):
        self.assertEqual(unsend_refusal(message(), person(2), SENT), NOT_SENDER)
        gone = message(sender_id=None)
        self.assertEqual(unsend_refusal(gone, person(1), SENT), NOT_SENDER)

    def test_unsending_again_is_allowed_even_after_the_limit(self):
        unsent = message(unsent_at=SENT + timedelta(minutes=1))
        self.assertIsNone(unsend_until(unsent))
        self.assertIsNone(unsend_refusal(unsent, person(1), SENT + timedelta(days=1)))
        self.assertEqual(unsend_refusal(unsent, person(2), SENT), NOT_SENDER)

    @override_settings(MESSAGE_UNSEND_MINUTES=60)
    def test_the_limit_is_a_setting(self):
        self.assertEqual(unsend_until(message()), SENT + timedelta(minutes=60))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class UnsendTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        cls.buyer = User.objects.create(
            username="unsend_buyer",
            role=resolve_enum_order_id("role", "Bulk_Buyer"),
            is_verified=1,
        )
        cls.farmer = User.objects.create(
            username="unsend_farmer",
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=1,
        )

    def setUp(self):
        self.buyer_api = APIClient()
        self.buyer_api.force_authenticate(user=self.buyer)
        self.farmer_api = APIClient()
        self.farmer_api.force_authenticate(user=self.farmer)
        conversation_id = self.buyer_api.post(
            "/api/businesses/conversations/",
            {"recipient_id": self.farmer.pk},
            format="json",
        ).data["conversation_id"]
        self.buyer_url = f"/api/businesses/conversations/{conversation_id}/"
        self.farmer_url = f"/api/farmers/conversations/{conversation_id}/"
        self.sent = self.buyer_api.post(
            self.buyer_url + "messages/", {"body": "Wrong price"}, format="json"
        ).data

    def unsend(self, api, url):
        return api.delete(f"{url}messages/{self.sent['message_id']}/")

    def test_the_sender_unsends_and_both_people_see_message_unsent(self):
        response = self.unsend(self.buyer_api, self.buyer_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["unsent"])
        self.assertEqual(response.data["body"], "")

        for api, url in (
            (self.buyer_api, self.buyer_url),
            (self.farmer_api, self.farmer_url),
        ):
            [message] = api.get(url + "messages/").data
            self.assertTrue(message["unsent"])
            self.assertEqual(message["body"], "")
            self.assertEqual(message["images"], [])

    def sent_minutes_ago(self, minutes):
        ConversationMessage.objects.filter(pk=self.sent["message_id"]).update(
            created_at=timezone.now() - timedelta(minutes=minutes)
        )

    def test_after_the_limit_the_message_stays(self):
        self.sent_minutes_ago(16)
        response = self.unsend(self.buyer_api, self.buyer_url)
        self.assertEqual(response.status_code, 409)
        [message] = self.farmer_api.get(self.farmer_url + "messages/").data
        self.assertEqual(message["body"], "Wrong price")
        self.assertFalse(message["unsent"])

    @override_settings(MESSAGE_UNSEND_MINUTES=30)
    def test_the_owner_can_lengthen_the_limit(self):
        self.sent_minutes_ago(16)
        self.assertEqual(self.unsend(self.buyer_api, self.buyer_url).status_code, 200)

    def test_the_other_person_cannot_unsend_it(self):
        response = self.unsend(self.farmer_api, self.farmer_url)
        self.assertEqual(response.status_code, 403)
        [message] = self.buyer_api.get(self.buyer_url + "messages/").data
        self.assertEqual(message["body"], "Wrong price")

    def test_someone_outside_the_conversation_gets_not_found(self):
        mover = User.objects.create(
            username="unsend_mover",
            role=resolve_enum_order_id("role", "Mover_Manager"),
            is_verified=1,
        )
        api = APIClient()
        api.force_authenticate(user=mover)
        url = self.buyer_url.replace("/businesses/", "/movers/")
        self.assertEqual(self.unsend(api, url).status_code, 404)

    def test_the_sender_sees_until_when_they_can_unsend(self):
        [message] = self.buyer_api.get(self.buyer_url + "messages/").data
        sent = ConversationMessage.objects.get(pk=self.sent["message_id"])
        self.assertEqual(
            message["unsend_until"], sent.created_at + timedelta(minutes=15)
        )
        self.unsend(self.buyer_api, self.buyer_url)
        [message] = self.buyer_api.get(self.buyer_url + "messages/").data
        self.assertIsNone(message["unsend_until"])
        self.assertIsNotNone(message["unsent_at"])

    def test_unsending_twice_answers_the_same(self):
        self.unsend(self.buyer_api, self.buyer_url)
        self.sent_minutes_ago(16)
        again = self.unsend(self.buyer_api, self.buyer_url)
        self.assertEqual(again.status_code, 200)
        self.assertTrue(again.data["unsent"])

    def test_the_conversation_list_previews_it_with_no_text(self):
        self.unsend(self.buyer_api, self.buyer_url)
        for api, url in (
            (self.buyer_api, "/api/businesses/conversations/"),
            (self.farmer_api, "/api/farmers/conversations/"),
        ):
            last = api.get(url).data[0]["last_message"]
            self.assertTrue(last["unsent"])
            self.assertEqual(last["body"], "")
            self.assertEqual(last["image_count"], 0)

    @patch("shared.conversations.r2.presigned_view_url", return_value="https://r2/x")
    def test_its_images_are_no_longer_served_to_either_person(self, view_url):
        image = MessageImage.objects.create(
            message_id=self.sent["message_id"],
            storage_key="messages/unsend.jpg",
            upload_key="pending/unsend.jpg",
            content_type="image/jpeg",
            file_size=20,
        )
        image_url = f"images/{image.pk}/"
        self.assertEqual(
            self.farmer_api.get(self.farmer_url + image_url).status_code, 200
        )
        self.unsend(self.buyer_api, self.buyer_url)
        [message] = self.farmer_api.get(self.farmer_url + "messages/").data
        self.assertEqual(message["images"], [])
        for api, url in (
            (self.buyer_api, self.buyer_url),
            (self.farmer_api, self.farmer_url),
        ):
            self.assertEqual(api.get(url + image_url).status_code, 404)

    @patch(
        "dashboard.message_reports.r2.presigned_view_url", return_value="https://r2/x"
    )
    def test_a_reported_message_can_be_unsent_and_the_report_keeps_its_copy(
        self, view_url
    ):
        image = MessageImage.objects.create(
            message_id=self.sent["message_id"],
            storage_key="messages/reported.jpg",
            upload_key="pending/reported.jpg",
            content_type="image/jpeg",
            file_size=20,
        )
        report_id = self.farmer_api.post(
            self.farmer_url + "report/", {"reason": "Misleading"}, format="json"
        ).data["report_id"]
        self.assertEqual(self.unsend(self.buyer_api, self.buyer_url).status_code, 200)

        staff = get_user_model().objects.create_superuser(
            username="unsend_staff", password="LocalStaff!482"
        )
        self.client.force_login(staff)
        page = self.client.get(f"/dashboard/message-reports/{report_id}/")
        self.assertContains(page, "Wrong price")
        self.assertContains(page, "Unsent by the sender")
        image_page = self.client.get(
            f"/dashboard/message-reports/{report_id}/images/{image.pk}/"
        )
        self.assertEqual(image_page.status_code, 302)
