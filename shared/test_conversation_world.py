"""A rich world of Conversations for the performance safety nets (tickets
01 and 02): several Farmers, Buyers and Movers, a Mock Buyer, an unverified
and a deleted Account, blocks, read pointers, photos, long and unsent
messages, and a Conversation with none.

``ConversationWorld`` has no tests of its own; the performance tests build on
it and compare each route's full JSON before and after a change.
"""

import os
import sys
from contextlib import ExitStack
from unittest import skipUnless
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from farmers.tokens import FarmerRefreshToken
from shared.models import (
    Conversation,
    ConversationMessage,
    MessageBlock,
    MessageImage,
    MockBuyer,
    User,
)
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PREFIX = {
    "Farmer": "/api/farmers/",
    "Bulk_Buyer": "/api/businesses/",
    "Mover_Manager": "/api/movers/",
}
LONG = "Are the tomatoes ready for pickup tomorrow morning? " * 5


def swapped(original, replacement):
    """Patch every loaded module's reference to ``original`` (imported by
    name all over the code) with ``replacement``."""
    stack = ExitStack()
    for module in list(sys.modules.values()):
        try:
            names = [name for name, value in vars(module).items() if value is original]
        except TypeError:
            continue
        for name in names:
            stack.enter_context(patch.object(module, name, replacement))
    return stack


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ConversationWorld(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def account(cls, username, role, first="", last="", middle="", **extra):
        user = User.objects.create(
            username=username,
            role=resolve_enum_order_id("role", role),
            is_verified=extra.pop("is_verified", 1),
            first_name=first,
            middle_name=middle,
            last_name=last,
            **extra,
        )
        cls.roles[user.pk] = role
        return user

    @classmethod
    def talk(cls, one, other, script):
        """A Conversation of ``one`` and ``other``; ``script`` is a list of
        (sender, body, photos, unsent) for each message, oldest first."""
        first, second = sorted((one, other), key=lambda user: user.pk)
        conversation = Conversation.objects.create(first=first, second=second)
        sent = []
        for sender, body, photos, unsent in script:
            message = ConversationMessage.objects.create(
                conversation=conversation,
                sender=sender,
                body=body,
                unsent_at=timezone.now() if unsent else None,
            )
            for number in range(photos):
                MessageImage.objects.create(
                    message=message,
                    storage_key=f"world/{message.pk}/{number}",
                    upload_key=f"world-upload/{message.pk}/{number}",
                    content_type="image/jpeg",
                    file_size=1000,
                )
            sent.append(message)
        return conversation, sent

    @classmethod
    def setUpTestData(cls):
        cls.roles = {}
        account = cls.account
        cls.farmer = account("world_farmer", "Farmer", "Ana", "Cruz", "Maria")
        cls.farmer2 = account("world_farmer2", "Farmer", "Ben", "Reyes")
        cls.farmer3 = account("world_farmer3", "Farmer")  # no name: username
        cls.buyer = account("world_buyer", "Bulk_Buyer", "Carla", "Santos")
        cls.buyer2 = account("world_buyer2", "Bulk_Buyer", "Dino", "Lim")
        cls.buyer3 = account("world_buyer3", "Bulk_Buyer", "Ela", "Tan")
        cls.mover = account("world_mover", "Mover_Manager", "Fe", "Garcia")
        cls.mover2 = account("world_mover2", "Mover_Manager", "Gil", "Uy")
        cls.unverified = account(
            "world_unverified", "Bulk_Buyer", "Hana", "Go", is_verified=0
        )
        cls.gone = account(
            "world_gone", "Bulk_Buyer", "Ivy", "Ong", deleted_at=timezone.now()
        )
        cls.mock = account("world_mock", "Bulk_Buyer", "Mock", "Buyer")
        MockBuyer.objects.create(owner=cls.farmer, buyer=cls.mock)
        MessageBlock.objects.create(blocker=cls.farmer, blocked=cls.buyer2)
        MessageBlock.objects.create(blocker=cls.buyer3, blocked=cls.farmer)

        f, b = cls.farmer, cls.buyer
        cls.talk(f, b, [(b, "Hello", 0, False), (f, LONG, 2, False)])
        cls.talk(f, cls.buyer2, [(f, "Hi", 1, False), (cls.buyer2, "Bye", 0, True)])
        cls.talk(f, cls.buyer3, [(cls.buyer3, "x" * 300, 3, False)])
        cls.talk(f, cls.mover, [])  # no message yet
        cls.talk(
            f,
            cls.mover2,
            [(cls.mover2, f"Note {n}", n % 3, n == 2) for n in range(7)],
        )
        cls.talk(f, cls.mock, [(cls.mock, "From a Mock Buyer", 0, False)])
        cls.talk(f, cls.unverified, [(cls.unverified, "Unverified", 1, False)])
        cls.talk(f, cls.gone, [(cls.gone, "Gone", 0, False)])
        cls.talk(f, cls.farmer2, [(f, "Same role", 0, False)])
        cls.talk(b, cls.mover, [(cls.mover, "On my way", 2, True)])
        cls.talk(
            b,
            cls.farmer2,
            [(b, "First", 1, True), (cls.farmer2, "Second", 0, False)],
        )
        cls.talk(cls.buyer2, cls.farmer3, [(cls.farmer3, "Nameless", 0, False)])
        cls.talk(cls.mover, cls.farmer2, [(None, "Sender left", 0, False)])
        # Read pointers part way into some threads.
        for conversation in Conversation.objects.all():
            ids = list(conversation.messages.values_list("id", flat=True))
            if len(ids) > 1:
                conversation.first_read_id = ids[0]
                conversation.second_read_id = ids[-2]
                conversation.save(update_fields=["first_read_id", "second_read_id"])
        cls.people = [
            cls.farmer,
            cls.farmer2,
            cls.farmer3,
            cls.buyer,
            cls.buyer2,
            cls.buyer3,
            cls.mover,
            cls.mover2,
        ]

    def api(self, user):
        client = APIClient()
        token = FarmerRefreshToken.for_user(user).access_token
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return client

    def prefix(self, user):
        return PREFIX[self.roles[user.pk]]

    def answers(self, paths):
        """{(username, path): (status, exact bytes)} for every person."""
        found = {}
        for user in self.people:
            client = self.api(user)
            for path in paths:
                response = client.get(self.prefix(user) + path)
                found[user.username, path] = (response.status_code, response.content)
        return found

    def queries(self, user, path):
        """The SQL of one call, after a warm-up call."""
        client = self.api(user)
        client.get(self.prefix(user) + path)
        with CaptureQueriesContext(connection) as captured:
            response = client.get(self.prefix(user) + path)
        self.assertEqual(response.status_code, 200, response.content)
        return [query["sql"] for query in captured.captured_queries]

    def more_conversations(self, user, count):
        """``count`` more Buyers, each with a short Conversation with ``user``."""
        for number in range(count):
            other = self.account(f"world_more{number}", "Bulk_Buyer", "More", "Buyer")
            self.talk(user, other, [(other, f"More {number}", number % 2, False)])
