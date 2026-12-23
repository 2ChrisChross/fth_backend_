"""The conversation list's latest messages in one cheap query (performance
ticket 02).

Safety net: the list answers byte for byte as with the old correlated
subquery, for every person and page, and the lookup stays one query however
many conversations a page has.
"""

from django.db import connection
from django.db.models import Count, OuterRef, Q, Subquery
from django.test.utils import CaptureQueriesContext

from shared.conversations import _preview, last_message_data, last_messages
from shared.models import Conversation, ConversationMessage
from shared.test_conversation_world import ConversationWorld, swapped

ROUTES = (
    "conversations/",
    "conversations/?limit=3&offset=1",
    "conversations/?limit=2&offset=5",
)


def legacy_last_messages(conversations, user):
    """``last_messages`` as it was before ticket 02, kept to compare answers."""
    ids = [conversation.pk for conversation in conversations]
    if not ids:
        return {}
    latest = (
        ConversationMessage.objects.filter(conversation_id=OuterRef("conversation_id"))
        .order_by("-id")
        .values("id")[:1]
    )
    messages = (
        ConversationMessage.objects.filter(conversation_id__in=ids, id=Subquery(latest))
        .annotate(image_count=Count("images"))
        .order_by()
    )
    return {message.conversation_id: _preview(message, user) for message in messages}


class LatestMessageTests(ConversationWorld):
    def conversations_of(self, user):
        return list(Conversation.objects.filter(Q(first=user) | Q(second=user)))

    def test_the_list_answers_as_with_the_old_query(self):
        now = self.answers(ROUTES)
        with swapped(last_messages, legacy_last_messages):
            before = self.answers(ROUTES)
        self.assertEqual(set(now), set(before))
        for key, answer in before.items():
            with self.subTest(key=key):
                self.assertEqual(now[key], answer)

    def test_same_latest_messages_for_everyone(self):
        for user in [*self.people, self.mock, self.unverified, self.gone]:
            conversations = self.conversations_of(user)
            with self.subTest(user=user.username):
                self.assertEqual(
                    last_messages(conversations, user),
                    legacy_last_messages(conversations, user),
                )
                for conversation in conversations:
                    self.assertEqual(
                        last_message_data(conversation, user),
                        legacy_last_messages([conversation], user).get(conversation.pk),
                    )
        self.assertEqual(last_messages([], self.farmer), {})

    def test_unsent_photos_and_empty_conversations(self):
        found = last_messages(self.conversations_of(self.farmer), self.farmer)
        previews = sorted(found.values(), key=lambda item: str(item["created_at"]))
        self.assertTrue(any(item["unsent"] for item in previews))
        self.assertTrue(any(item["image_count"] > 1 for item in previews))
        for item in previews:
            if item["unsent"]:
                self.assertEqual((item["body"], item["image_count"]), ("", 0))
        # The Conversation with the Mover has no message: it is left out.
        self.assertEqual(len(found), len(self.conversations_of(self.farmer)) - 1)

    def lookup_sql(self, user):
        conversations = self.conversations_of(user)
        with CaptureQueriesContext(connection) as captured:
            last_messages(conversations, user)
        return [query["sql"] for query in captured.captured_queries]

    def test_one_grouped_query_however_many_conversations(self):
        few = self.lookup_sql(self.farmer)
        self.more_conversations(self.farmer, 8)
        many = self.lookup_sql(self.farmer)
        self.assertEqual((len(few), len(many)), (1, 1))
        # One grouped pass finds the latest ids, not a subquery per message.
        self.assertIn("MAX(", many[0])
        self.assertNotIn("LIMIT 1", many[0])
