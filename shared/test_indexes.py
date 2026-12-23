"""The two indexes behind the chat poll and the notification inbox
(performance ticket 06).

Each is built with CREATE INDEX CONCURRENTLY, so the live tables keep taking
messages and notifications while it is built. The answers do not change; the
plans do.
"""

import os
from datetime import timedelta
from unittest import skipUnless

from django.db import connection
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from shared.models import Conversation, ConversationMessage, Notification, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"

THREAD_INDEX = "conversation_thread_idx"
NEWEST_INDEX = "notification_newest_idx"


def index_columns(table, name):
    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor, table)
    found = constraints.get(name)
    return found and list(zip(found["columns"], found["orders"]))


def index_is_valid(name):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT i.indisvalid FROM pg_index i "
            "JOIN pg_class c ON c.oid = i.indexrelid WHERE c.relname = %s",
            [name],
        )
        row = cursor.fetchone()
    return row and row[0]


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class InboxAndThreadIndexTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        farmer_role = resolve_enum_order_id("role", "Farmer")
        buyer_role = resolve_enum_order_id("role", "Bulk_Buyer")
        cls.farmer = User.objects.create(
            username="index_farmer", role=farmer_role, is_verified=1
        )
        buyers = [
            User.objects.create(
                username=f"index_buyer_{n}", role=buyer_role, is_verified=1
            )
            for n in range(20)
        ]
        # 20 threads interleaved like real chats, so one thread's rows are
        # spread across the table; one long thread (2,000 messages) is where
        # reading the poll's 100 rows in index order beats fetching and
        # sorting the whole thread.
        conversations = [
            Conversation.objects.create(
                first=min(cls.farmer, buyer, key=lambda u: u.pk),
                second=max(cls.farmer, buyer, key=lambda u: u.pk),
            )
            for buyer in buyers
        ]
        cls.conversation = conversations[3]
        cls.short_thread = conversations[0]
        ConversationMessage.objects.bulk_create(
            ConversationMessage(
                conversation=conversation,
                sender=cls.farmer if n % 2 else buyer,
                body=f"message {n}",
            )
            for n in range(2000)
            for conversation, buyer in zip(conversations, buyers)
            if n < 250 or conversation == cls.conversation
        )
        # 3,000 notifications for the Farmer, 150 for each Buyer; several
        # share a created_at, so the notification_id tie-break matters.
        start = timezone.now() - timedelta(days=60)
        Notification.objects.bulk_create(
            Notification(
                user=user,
                kind="order.proposed",
                title=f"Notification {n}",
                created_at=start + timedelta(minutes=n // 3),
            )
            for user, count in [(cls.farmer, 3000)] + [(b, 150) for b in buyers]
            for n in range(count)
        )
        with connection.cursor() as cursor:
            cursor.execute('ANALYZE "CONVERSATION_MESSAGES"')
            cursor.execute('ANALYZE "NOTIFICATIONS"')

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_both_indexes_exist_are_valid_and_in_column_order(self):
        self.assertEqual(
            index_columns("CONVERSATION_MESSAGES", THREAD_INDEX),
            [("conversation_id", "ASC"), ("id", "ASC")],
        )
        self.assertEqual(
            index_columns("NOTIFICATIONS", NEWEST_INDEX),
            [("user_id", "ASC"), ("created_at", "DESC"), ("notification_id", "DESC")],
        )
        self.assertTrue(index_is_valid(THREAD_INDEX))
        self.assertTrue(index_is_valid(NEWEST_INDEX))

    def test_the_old_inbox_index_is_kept_for_unread_counts(self):
        self.assertEqual(
            index_columns("NOTIFICATIONS", "notification_inbox_idx"),
            [("user_id", "ASC"), ("read_at", "ASC"), ("created_at", "DESC")],
        )

    def test_a_threads_latest_message_reads_the_thread_index(self):
        # The conversation list's preview (shared/conversations.py,
        # last_messages): a thread's newest message. A short thread whose
        # rows are far from the end of the table, as most threads are; the
        # primary key would walk back through every newer message.
        latest = self.short_thread.messages.order_by("-id")[:1]
        self.assertIn(THREAD_INDEX, latest.explain(format="json"))

    def test_a_page_of_the_inbox_reads_the_newest_index_without_sorting(self):
        # notifications/?limit=20 (shared/notification_api.py)
        page = Notification.objects.filter(user=self.farmer)[:20]
        plan = page.explain(format="json")
        self.assertIn(NEWEST_INDEX, plan)
        self.assertNotIn('"Sort"', plan)

    def test_the_answers_are_the_ones_the_ordering_defines(self):
        farmer = self.client_for(self.farmer)

        response = farmer.get("/api/farmers/notifications/?limit=20&offset=40")
        self.assertEqual(response.status_code, 200)
        expected = sorted(
            Notification.objects.filter(user=self.farmer).values_list(
                "created_at", "notification_id"
            ),
            reverse=True,
        )[40:60]
        self.assertEqual(
            [item["notification_id"] for item in response.data["results"]],
            [notification_id for _, notification_id in expected],
        )
        self.assertEqual(response.data["count"], 3000)

        ids = sorted(self.conversation.messages.values_list("id", flat=True))
        url = f"/api/farmers/conversations/{self.conversation.pk}/messages/"
        response = farmer.get(url, {"after": ids[100]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([m["message_id"] for m in response.data], ids[101:201])
        self.assertEqual(
            [m["body"] for m in response.data],
            [ConversationMessage.objects.get(pk=pk).body for pk in ids[101:201]],
        )
