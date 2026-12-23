"""Unblocking keeps its history (soft deletes ticket 02, the owner's rule:
nothing a person gave us is erased). ``MESSAGE_BLOCKS`` still means "blocked
now"; ending a block first copies it into ``MESSAGE_BLOCK_HISTORY`` (who
blocked whom, when it began and ended), in the same transaction."""

import os
from unittest import skipUnless

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from shared.models import MessageBlock, MessageBlockHistory, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class UnblockKeepsHistoryTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        cls.buyer = User.objects.create(
            username="history_buyer",
            role=resolve_enum_order_id("role", "Bulk_Buyer"),
            is_verified=1,
        )
        cls.farmer = User.objects.create(
            username="history_farmer",
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=1,
        )

    def setUp(self):
        self.buyer_api = self.client_for(self.buyer)
        self.farmer_api = self.client_for(self.farmer)
        response = self.buyer_api.post(
            "/api/businesses/conversations/",
            {"recipient_id": self.farmer.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.url = (
            f"/api/farmers/conversations/{response.data['conversation_id']}/block/"
        )

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def block(self):
        response = self.farmer_api.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 200)
        return response

    def unblock(self, api=None):
        return (api or self.farmer_api).delete(self.url)

    def test_the_answer_is_unchanged(self):
        self.block()
        response = self.unblock()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            (response.data["blocked"], response.data["blocked_by_me"]), (False, False)
        )
        self.assertFalse(MessageBlock.objects.exists())

    def test_the_block_is_kept_with_when_it_began_and_ended(self):
        self.block()
        began = MessageBlock.objects.get().created_at
        before = timezone.now()
        self.unblock()
        after = timezone.now()
        kept = MessageBlockHistory.objects.get()
        self.assertEqual(
            (kept.blocker_id, kept.blocked_id, kept.blocked_at),
            (self.farmer.pk, self.buyer.pk, began),
        )
        self.assertTrue(before <= kept.unblocked_at <= after)

    def test_blocking_again_after_unblocking_works(self):
        self.block()
        self.unblock()
        response = self.block()
        self.assertEqual(
            (response.data["blocked"], response.data["blocked_by_me"]), (True, True)
        )
        self.assertEqual(
            self.buyer_api.post(
                self.url.replace("farmers", "businesses").replace(
                    "block/", "messages/"
                ),
                {"body": "Hello?"},
                format="json",
            ).status_code,
            403,
        )
        self.unblock()
        self.assertEqual(MessageBlockHistory.objects.count(), 2)
        self.assertFalse(MessageBlock.objects.exists())

    def test_unblocking_with_no_block_keeps_nothing(self):
        self.assertEqual(self.unblock().status_code, 200)
        self.assertFalse(MessageBlockHistory.objects.exists())

    def test_the_other_person_cannot_end_your_block(self):
        self.block()
        other_url = self.url.replace("farmers", "businesses")
        response = self.buyer_api.delete(other_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            (response.data["blocked"], response.data["blocked_by_me"]), (True, False)
        )
        self.assertTrue(MessageBlock.objects.exists())
        self.assertFalse(MessageBlockHistory.objects.exists())
