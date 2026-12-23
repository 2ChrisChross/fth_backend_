"""The conversation list without per-row queries (performance ticket 12).

Safety net: every list (unpaged and paged) and every single-conversation
answer is byte for byte the one the old per-row code gave, with blocks in
both directions, an ended block, blocks a role check hides, Mock Buyers
(one being deleted), read and unread threads, unsent messages and photos;
block state matches the old two queries for every pair; sending is still
refused on POST whichever side blocked; and the list's statement count does
not grow with its rows.
"""

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from shared.conversations import (
    block_state,
    conversation_data,
    last_message_data,
    other_user,
    page_data,
    role_for,
)
from shared.models import (
    Conversation,
    MessageBlock,
    MessageBlockHistory,
    MockBuyer,
)
from shared.test_conversation_world import ConversationWorld, swapped

LISTS = (
    "conversations/",
    "conversations/?limit=100",
    "conversations/?limit=3",
    "conversations/?limit=3&offset=3",
    "conversations/?limit=4&offset=7",
    "conversations/?limit=2&offset=50",
)


# The code as it was before ticket 12, kept to compare answers.
def legacy_person_data(user):
    if user is None or user.deleted_at or user.is_verified != 1:
        return {"name": "Unavailable user", "role": None, "verified": False}
    mock = MockBuyer.objects.filter(buyer=user).first()
    return {
        "user_id": user.pk,
        "name": " ".join(
            part for part in (user.first_name, user.middle_name, user.last_name) if part
        )
        or user.username,
        "role": role_for(user),
        "verified": mock is None,
        "is_mock": mock is not None,
        "mock_buyer_id": mock.pk if mock else None,
    }


def legacy_block_state(user, other):
    if (
        other is None
        or other.deleted_at
        or other.is_verified != 1
        or role_for(other) is None
        or role_for(other) == role_for(user)
    ):
        return False, True
    blocks = MessageBlock.objects.filter(
        Q(blocker=user, blocked=other) | Q(blocker=other, blocked=user)
    )
    mine = blocks.filter(blocker=user).exists()
    return mine, blocks.exists()


_UNSET = object()


def legacy_conversation_data(conversation, user, last_message=_UNSET):
    other = other_user(conversation, user)
    mine, blocked = legacy_block_state(user, other)
    read_id = (
        conversation.first_read_id
        if conversation.first_id == user.pk
        else conversation.second_read_id
    )
    return {
        "conversation_id": conversation.pk,
        "participant": legacy_person_data(other),
        "blocked": blocked,
        "blocked_by_me": mine,
        "unread_count": conversation.messages.filter(id__gt=read_id)
        .exclude(sender=user)
        .count(),
        "last_message": last_message_data(conversation, user)
        if last_message is _UNSET
        else last_message,
    }


def legacy_page_data(page, user):
    from shared.conversations import last_messages

    page = list(page)
    latest = last_messages(page, user)
    return [
        legacy_conversation_data(item, user, last_message=latest.get(item.pk))
        for item in page
    ]


def legacy():
    """The old per-row code patched in everywhere."""
    stack = swapped(page_data, legacy_page_data)
    stack.enter_context(swapped(conversation_data, legacy_conversation_data))
    stack.enter_context(swapped(block_state, legacy_block_state))
    return stack


class ConversationRowsTests(ConversationWorld):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        account, talk = cls.account, cls.talk
        f, b = cls.farmer, cls.buyer
        # Blocks in both directions on one pair.
        MessageBlock.objects.create(blocker=f, blocked=cls.mover2)
        MessageBlock.objects.create(blocker=cls.mover2, blocked=f)
        # A block that has ended (soft deletes ticket 02): history only.
        MessageBlockHistory.objects.create(
            blocker=b,
            blocked=f,
            blocked_at=timezone.now(),
            unblocked_at=timezone.now(),
        )
        # Blocks the role and account checks hide: same role, unverified,
        # deleted, and a block with someone on no page of this list.
        MessageBlock.objects.create(blocker=f, blocked=cls.farmer2)
        MessageBlock.objects.create(blocker=cls.unverified, blocked=f)
        MessageBlock.objects.create(blocker=f, blocked=cls.gone)
        cls.outsider = account("world_outsider", "Bulk_Buyer", "Out", "Sider")
        MessageBlock.objects.create(blocker=f, blocked=cls.outsider)
        MessageBlock.objects.create(blocker=cls.outsider, blocked=cls.farmer2)
        # A Mock Buyer of another Farmer, blocked by its owner, and one being
        # deleted (left out of the list).
        cls.mock2 = account("world_mock2", "Bulk_Buyer", "Second", "Mock")
        MockBuyer.objects.create(owner=cls.farmer2, buyer=cls.mock2)
        talk(cls.farmer2, cls.mock2, [(cls.farmer2, "Test", 1, False)])
        MessageBlock.objects.create(blocker=cls.farmer2, blocked=cls.mock2)
        cls.leaving = account("world_leaving", "Bulk_Buyer", "Leaving", "Mock")
        MockBuyer.objects.create(owner=f, buyer=cls.leaving, deleting=True)
        talk(f, cls.leaving, [(cls.leaving, "Bye", 0, False)])
        # A Mock Buyer that is no longer verified shows as unavailable.
        cls.mock3 = account("world_mock3", "Bulk_Buyer", "Third", "Mock")
        MockBuyer.objects.create(owner=cls.farmer3, buyer=cls.mock3)
        talk(cls.farmer3, cls.mock3, [(cls.mock3, "Hi", 0, False)])
        cls.mock3.is_verified = 0
        cls.mock3.save(update_fields=["is_verified"])
        # A thread one side has read to the end and the other part way.
        _, sent = talk(
            b,
            cls.mover2,
            [(n % 2 and b or cls.mover2, f"M{n}", 0, n == 5) for n in range(9)],
        )
        Conversation.objects.filter(pk=sent[0].conversation_id).update(
            first_read_id=sent[-1].pk, second_read_id=sent[3].pk
        )
        cls.people = [*cls.people, cls.mock2]

    def compare(self, paths):
        now = self.answers(paths)
        with legacy():
            before = self.answers(paths)
        self.assertEqual(set(now), set(before))
        for key, answer in before.items():
            with self.subTest(key=key):
                self.assertEqual(now[key], answer)
        return now

    def test_every_list_answers_as_before(self):
        now = self.compare(LISTS)
        # The world really holds what the safety net is about.
        rows = []
        for (username, path), (status, content) in now.items():
            self.assertEqual(status, 200, (username, path, content))
        for user in self.people:
            rows += self.api(user).get(self.prefix(user) + "conversations/").json()
        self.assertTrue(any(row["blocked_by_me"] for row in rows))
        self.assertTrue(
            any(row["blocked"] and not row["blocked_by_me"] for row in rows)
        )
        self.assertTrue(any(row["participant"].get("is_mock") for row in rows))
        self.assertTrue(any(row["unread_count"] > 1 for row in rows))
        self.assertTrue(
            any(row["unread_count"] == 0 and row["last_message"] for row in rows)
        )
        self.assertTrue(any((row["last_message"] or {}).get("unsent") for row in rows))

    def test_the_list_answers_as_before_with_many_rows(self):
        self.more_rows(self.farmer, 23)
        self.compare(LISTS + ("conversations/?limit=10&offset=10",))

    def single_answers(self):
        """POST conversations/ (an existing pair), block and unblock, for
        every Conversation and side, each undone afterwards."""
        found = {}
        for conversation in Conversation.objects.select_related("first", "second"):
            for user in (conversation.first, conversation.second):
                if user is None or user.pk not in self.roles:
                    continue
                client = self.api(user)
                base = f"{self.prefix(user)}conversations/"
                other = other_user(conversation, user)
                calls = [
                    ("post", base, {"recipient_id": other.pk if other else 0}),
                    ("post", f"{base}{conversation.pk}/block/", {}),
                    ("delete", f"{base}{conversation.pk}/block/", None),
                ]
                for method, path, body in calls:
                    with transaction.atomic():
                        response = getattr(client, method)(path, body, format="json")
                        transaction.set_rollback(True)
                    key = (user.username, conversation.pk, method, path)
                    found[key] = (response.status_code, response.content)
        return found

    def test_single_conversation_answers_as_before(self):
        now = self.single_answers()
        with legacy():
            before = self.single_answers()
        self.assertEqual(set(now), set(before))
        for key, answer in before.items():
            with self.subTest(key=key):
                self.assertEqual(now[key], answer)

    def test_block_state_as_before_for_every_pair(self):
        everyone = [
            *self.people,
            self.mock,
            self.mock3,
            self.unverified,
            self.gone,
            self.outsider,
            self.leaving,
            None,
        ]
        for user in everyone[:-1]:
            for other in everyone:
                with self.subTest(user=user.username, other=other and other.username):
                    self.assertEqual(
                        block_state(user, other), legacy_block_state(user, other)
                    )

    def conversation_of(self, one, other):
        first, second = sorted((one.pk, other.pk))
        return Conversation.objects.get(first_id=first, second_id=second)

    def test_sending_is_still_refused_whichever_side_blocked(self):
        cases = [
            (self.farmer, self.buyer2, 403),  # blocked by me
            (self.buyer2, self.farmer, 403),  # blocked by them
            (self.farmer, self.buyer3, 403),
            (self.buyer3, self.farmer, 403),
            (self.farmer, self.mover2, 403),  # both ways
            (self.mover2, self.farmer, 403),
            (self.farmer, self.buyer, 201),  # the block has ended
            (self.buyer, self.farmer, 201),
        ]
        for user, other, status in cases:
            conversation = self.conversation_of(user, other)
            base = f"{self.prefix(user)}conversations/{conversation.pk}/"
            with self.subTest(user=user.username, other=other.username):
                client = self.api(user)
                sent = client.post(base + "messages/", {"body": "Hi"}, format="json")
                self.assertEqual(sent.status_code, status, sent.content)
                if status == 403:
                    slot = client.post(
                        base + "uploads/",
                        {"content_type": "image/jpeg", "size": 10},
                        format="json",
                    )
                    self.assertEqual(slot.status_code, 403, slot.content)
        # Blocking now, then sending, is refused at once.
        conversation = self.conversation_of(self.buyer, self.farmer)
        farmer, buyer = self.api(self.farmer), self.api(self.buyer)
        farmer.post(f"/api/farmers/conversations/{conversation.pk}/block/")
        sent = buyer.post(
            f"/api/businesses/conversations/{conversation.pk}/messages/",
            {"body": "Blocked"},
            format="json",
        )
        self.assertEqual(sent.status_code, 403)

    def more_rows(self, user, count):
        """``count`` more Conversations with ``user``: blocks either way, Mock
        Buyers, photos, unsent and unread messages."""
        for number in range(count):
            other = self.account(f"world_row{number}", "Bulk_Buyer", "Row", str(number))
            if number % 4 == 0:
                MessageBlock.objects.create(blocker=user, blocked=other)
            if number % 4 == 1:
                MessageBlock.objects.create(blocker=other, blocked=user)
            if number % 5 == 2:
                MockBuyer.objects.create(owner=user, buyer=other)
            self.talk(
                user,
                other,
                [(other, f"Row {number}", number % 3, number % 6 == 3)]
                + [(user, "Reply", 0, False)] * (number % 2),
            )

    def test_statements_do_not_grow_with_the_rows(self):
        paths = ("conversations/", "conversations/?limit=20")
        few = {path: len(self.queries(self.farmer, path)) for path in paths}
        self.more_rows(self.farmer, 15)
        many = {path: len(self.queries(self.farmer, path)) for path in paths}
        self.assertEqual(many, few)
        # The account, the page (and its count), the latest messages, the
        # Mock Buyers, the blocks and the unread counts.
        self.assertLessEqual(many["conversations/"], 7)
        self.assertLessEqual(many["conversations/?limit=20"], 8)
