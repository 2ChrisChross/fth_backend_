import logging
import uuid

from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from farmers import r2
from shared.models import (
    Conversation,
    ConversationMessage,
    MessageBlock,
    MessageBlockHistory,
    MessageImage,
    MessageReport,
    MockBuyer,
    User,
)
from shared.notifications import notify_message
from shared.pagination import paginated_response
from shared.registration import resolve_enum_order_id
from shared.unsend import NOT_SENDER, TOO_LATE, unsend_refusal, unsend_until

logger = logging.getLogger(__name__)
ROLES = ("Farmer", "Bulk_Buyer", "Mover_Manager")


def role_for(user):
    if user is None:
        return None
    for role in ROLES:
        role_id = resolve_enum_order_id("role", role)
        if role_id is not None and user.role == role_id:
            return role
    return None


def _available(user):
    return user is not None and not user.deleted_at and user.is_verified == 1


def mock_buyer_ids(people):
    """``{user_id: MockBuyer id}`` for the available ``people`` who are Mock
    Buyers, in one query (performance ticket 12)."""
    ids = {person.pk for person in people if _available(person)}
    if not ids:
        return {}
    return dict(
        MockBuyer.objects.filter(buyer_id__in=ids)
        .order_by()
        .values_list("buyer_id", "id")
    )


def person_data(user, mocks=None):
    """``mocks`` is ``mock_buyer_ids`` for a page; looked up when not given."""
    if not _available(user):
        return {"name": "Unavailable user", "role": None, "verified": False}
    if mocks is None:
        mocks = mock_buyer_ids([user])
    mock_id = mocks.get(user.pk)
    return {
        "user_id": user.pk,
        "name": " ".join(
            part for part in (user.first_name, user.middle_name, user.last_name) if part
        )
        or user.username,
        "role": role_for(user),
        "verified": mock_id is None,
        "is_mock": mock_id is not None,
        "mock_buyer_id": mock_id,
    }


def participant_conversation(user, pk, lock=False):
    queryset = Conversation.objects.select_related("first", "second")
    if lock:
        queryset = queryset.select_for_update(of=("self",))
    conversation = get_object_or_404(
        queryset.filter(Q(first=user) | Q(second=user)), pk=pk
    )
    mock = MockBuyer.objects.filter(
        Q(buyer_id=conversation.first_id) | Q(buyer_id=conversation.second_id)
    ).first()
    if mock and (mock.owner_id != user.pk or mock.deleting):
        raise Http404
    return conversation


def other_user(conversation, user):
    return (
        conversation.second if conversation.first_id == user.pk else conversation.first
    )


def _blockable(user, other):
    """Whether a block can matter between ``user`` and ``other``; when not,
    messaging is unavailable anyway."""
    return (
        _available(other)
        and role_for(other) is not None
        and role_for(other) != role_for(user)
    )


def block_pairs(user, others):
    """The live blocks between ``user`` and any of ``others``, as a set of
    ``(blocker_id, blocked_id)``, in one query (performance ticket 12).
    ``MESSAGE_BLOCKS`` is who is blocked now; ended blocks are in its
    history and never count."""
    ids = {other.pk for other in others if _blockable(user, other)}
    if not ids:
        return set()
    return set(
        MessageBlock.objects.filter(
            Q(blocker=user, blocked_id__in=ids) | Q(blocked=user, blocker_id__in=ids)
        )
        .order_by()
        .values_list("blocker_id", "blocked_id")
    )


def block_state(user, other, pairs=None):
    """``(blocked by me, messaging unavailable)``. ``pairs`` is
    ``block_pairs`` for a page; looked up when not given, as every send
    does."""
    if not _blockable(user, other):
        return False, True
    if pairs is None:
        pairs = block_pairs(user, [other])
    mine = (user.pk, other.pk) in pairs
    return mine, mine or (other.pk, user.pk) in pairs


PREVIEW_LENGTH = 140


def _preview(message, user):
    # An unsent message previews with no text and no photos (ticket 36).
    unsent = message.unsent_at is not None
    return {
        "body": "" if unsent else message.body[:PREVIEW_LENGTH],
        "created_at": message.created_at,
        "from_me": message.sender_id == user.pk,
        "image_count": 0 if unsent else message.image_count,
        "unsent": unsent,
    }


def last_messages(conversations, user):
    """``{conversation_id: latest message}`` for the list's preview and time
    (ticket 07), for a whole page of conversations in one query (code review
    S10). A conversation with no message is left out. Each latest id comes
    from one grouped ``MAX(id)`` over the page's conversations (performance
    ticket 02): a subquery per message took seconds on long threads. An
    unsent message counts as the latest, as ever."""
    ids = [conversation.pk for conversation in conversations]
    if not ids:
        return {}
    latest = (
        ConversationMessage.objects.filter(conversation_id__in=ids)
        .order_by()
        .values("conversation_id")
        .annotate(latest_id=Max("id"))
        .values("latest_id")
    )
    messages = (
        ConversationMessage.objects.filter(id__in=latest)
        .annotate(image_count=Count("images"))
        .order_by()
    )
    return {message.conversation_id: _preview(message, user) for message in messages}


def last_message_data(conversation, user):
    """The latest message of one conversation (see last_messages)."""
    return last_messages([conversation], user).get(conversation.pk)


def _read_id(conversation, user):
    return (
        conversation.first_read_id
        if conversation.first_id == user.pk
        else conversation.second_read_id
    )


def unread_counts(conversations, user):
    """``{conversation_id: messages after the user's read pointer that the
    user did not send}`` for a page, in one grouped query (performance
    ticket 12). Unsent messages and those whose sender has gone count, as
    ever; a conversation with none is left out. Each conversation reads
    its own range of the thread index from its read pointer."""
    ranges = [
        Q(conversation_id=conversation.pk, id__gt=_read_id(conversation, user))
        for conversation in conversations
    ]
    if not ranges:
        return {}
    return dict(
        ConversationMessage.objects.filter(Q(*ranges, _connector=Q.OR))
        .exclude(sender=user)
        .order_by()
        .values("conversation_id")
        .annotate(unread=Count("id"))
        .values_list("conversation_id", "unread")
    )


def page_data(page, user):
    """A page of the conversation list. Its latest messages, Mock Buyers,
    blocks and unread counts are each fetched once for the whole page
    (performance tickets 02 and 12), not per row."""
    page = list(page)
    others = [other_user(item, user) for item in page]
    latest = last_messages(page, user)
    mocks = mock_buyer_ids(others)
    pairs = block_pairs(user, others)
    unread = unread_counts(page, user)
    rows = []
    for item, other in zip(page, others):
        mine, blocked = block_state(user, other, pairs)
        rows.append(
            {
                "conversation_id": item.pk,
                "participant": person_data(other, mocks),
                "blocked": blocked,
                "blocked_by_me": mine,
                "unread_count": unread.get(item.pk, 0),
                "last_message": latest.get(item.pk),
            }
        )
    return rows


def conversation_data(conversation, user):
    """One conversation as its list row shows it."""
    return page_data([conversation], user)[0]


class ConversationInput(serializers.Serializer):
    recipient_id = serializers.IntegerField(min_value=1)


@method_decorator(never_cache, name="dispatch")
class ConversationView(APIView):
    permission_classes = [IsAuthenticated]


class ConversationsView(ConversationView):
    def get(self, request):
        deleting_buyers = MockBuyer.objects.filter(deleting=True).values("buyer_id")
        conversations = (
            Conversation.objects.filter(Q(first=request.user) | Q(second=request.user))
            .exclude(Q(first_id__in=deleting_buyers) | Q(second_id__in=deleting_buyers))
            .select_related("first", "second")
            .order_by("-id")
        )
        return paginated_response(
            request,
            conversations,
            lambda page: page_data(page, request.user),
        )

    def post(self, request):
        serializer = ConversationInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        recipient = User.objects.filter(
            pk=serializer.validated_data["recipient_id"],
            is_verified=1,
            deleted_at__isnull=True,
        ).first()
        if recipient and MockBuyer.objects.filter(buyer=recipient).exists():
            return Response({"detail": "Recipient is unavailable."}, status=404)
        sender_role, recipient_role = role_for(request.user), role_for(recipient)
        if (
            recipient is None
            or recipient.pk == request.user.pk
            or not sender_role
            or not recipient_role
            or sender_role == recipient_role
        ):
            return Response({"detail": "Recipient is unavailable."}, status=404)
        first_id, second_id = sorted((request.user.pk, recipient.pk))
        conversation, created = Conversation.objects.get_or_create(
            first_id=first_id, second_id=second_id
        )
        return Response(
            conversation_data(conversation, request.user),
            status=201 if created else 200,
        )


class ImageSlotInput(serializers.Serializer):
    content_type = serializers.CharField()
    size = serializers.IntegerField(min_value=1)


class ConversationImageSlotView(ConversationView):
    def post(self, request, conversation_id):
        conversation = participant_conversation(request.user, conversation_id)
        other = other_user(conversation, request.user)
        if block_state(request.user, other)[1]:
            return Response({"detail": "Messaging is unavailable."}, status=403)
        serializer = ImageSlotInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            slot = r2.create_image_slot(
                f"message:{conversation.pk}",
                request.user.pk,
                serializer.validated_data["content_type"],
                serializer.validated_data["size"],
                bind_size=True,
            )
        except r2.UploadError as exc:
            return Response({"detail": str(exc)}, status=400)
        except r2.R2NotConfigured:
            logger.exception("Message storage is not configured")
            return Response({"detail": "Image storage is unavailable."}, status=503)
        return Response(slot)


class MessageInput(serializers.Serializer):
    body = serializers.CharField(max_length=4000, required=False, allow_blank=True)
    uploads = serializers.ListField(
        child=serializers.CharField(), required=False, max_length=5, default=list
    )

    def validate(self, attrs):
        if not attrs.get("body", "").strip() and not attrs["uploads"]:
            raise serializers.ValidationError("Provide text or at least one image.")
        return attrs


def message_data(message):
    """A message as both people see it. An unsent one has no text and no
    images; Staff still see both on the report page (ticket 36)."""
    unsent = message.unsent_at is not None
    return {
        "message_id": message.pk,
        "sender_id": message.sender_id,
        "body": "" if unsent else message.body,
        "created_at": message.created_at,
        "images": []
        if unsent
        else [{"image_id": image.pk} for image in message.images.all()],
        "unsent": unsent,
        "unsent_at": message.unsent_at,
        "unsend_until": unsend_until(message),
    }


def discard(keys):
    for key in keys:
        try:
            r2.delete_object(key)
        except Exception:
            logger.exception("Could not remove a message upload")


class ConversationMessagesView(ConversationView):
    def get(self, request, conversation_id):
        conversation = participant_conversation(request.user, conversation_id)
        try:
            after = int(request.query_params.get("after", "0"))
            if after < 0:
                raise ValueError
        except ValueError:
            raise ValidationError({"after": "Provide a nonnegative message ID."})
        messages = conversation.messages.filter(id__gt=after).prefetch_related(
            "images"
        )[:100]
        return Response([message_data(message) for message in messages])

    def post(self, request, conversation_id):
        conversation = participant_conversation(request.user, conversation_id)
        serializer = MessageInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            payloads = [r2.read_upload_token(token) for token in data["uploads"]]
            if len({item["key"] for item in payloads}) != len(payloads):
                raise r2.UploadError("Each image can be attached only once.")
            for item in payloads:
                if (
                    item["doc_type"] != f"message:{conversation.pk}"
                    or item["user_id"] != request.user.pk
                    or item["content_type"] not in r2.IMAGE_TYPES
                ):
                    raise r2.UploadError(
                        "Image upload is not valid for this conversation."
                    )
                item["etag"] = r2.verify_upload(item, require_stable=True)
        except r2.UploadError as exc:
            return Response({"detail": str(exc)}, status=400)
        except r2.R2NotConfigured:
            logger.exception("Message storage is not configured")
            return Response({"detail": "Image storage is unavailable."}, status=503)
        copied = []
        try:
            with transaction.atomic():
                conversation = participant_conversation(
                    request.user, conversation_id, lock=True
                )
                other = other_user(conversation, request.user)
                if block_state(request.user, other)[1]:
                    return Response({"detail": "Messaging is unavailable."}, status=403)
                message = ConversationMessage.objects.create(
                    conversation=conversation,
                    sender=request.user,
                    body=data.get("body", ""),
                )
                notify_message(conversation, request.user, other)
                for item in payloads:
                    extension = r2.IMAGE_TYPES[item["content_type"]]
                    key = f"messages/{conversation.pk}/{uuid.uuid4()}.{extension}"
                    copied.append(key)
                    r2.copy_object(
                        item["key"],
                        key,
                        expected_etag=item["etag"],
                        content_type=item["content_type"],
                    )
                    MessageImage.objects.create(
                        message=message,
                        storage_key=key,
                        upload_key=item["key"],
                        content_type=item["content_type"],
                        file_size=item["size"],
                    )
        except IntegrityError:
            discard(copied)
            return Response({"detail": "An image upload was already used."}, status=409)
        except r2.UploadError as exc:
            discard(copied)
            return Response({"detail": str(exc)}, status=400)
        except Exception:
            discard(copied)
            raise
        discard(item["key"] for item in payloads)
        return Response(message_data(message), status=201)


class ConversationMessageView(ConversationView):
    """The sender unsends one message (ticket 36)."""

    def delete(self, request, conversation_id, message_id):
        with transaction.atomic():
            conversation = participant_conversation(request.user, conversation_id)
            message = get_object_or_404(
                ConversationMessage.objects.select_for_update(),
                conversation=conversation,
                pk=message_id,
            )
            refusal = unsend_refusal(message, request.user, timezone.now())
            if refusal == NOT_SENDER:
                return Response(
                    {"detail": "Only the sender can unsend a message."}, status=403
                )
            if refusal == TOO_LATE:
                return Response(
                    {"detail": "This message can no longer be unsent."}, status=409
                )
            if message.unsent_at is None:
                message.unsent_at = timezone.now()
                message.save(update_fields=["unsent_at"])
        return Response(message_data(message))


class MessageImageView(ConversationView):
    def get(self, request, conversation_id, image_id):
        conversation = participant_conversation(request.user, conversation_id)
        # An unsent message's images are for Staff only (ticket 36).
        image = get_object_or_404(
            MessageImage,
            pk=image_id,
            message__conversation=conversation,
            message__unsent_at__isnull=True,
        )
        try:
            url = r2.presigned_view_url(image.storage_key)
        except r2.R2NotConfigured:
            logger.exception("Message storage is not configured")
            return Response({"detail": "Image storage is unavailable."}, status=503)
        return Response({"url": url})


class ReadInput(serializers.Serializer):
    message_id = serializers.IntegerField(min_value=1)


class ConversationReadView(ConversationView):
    def post(self, request, conversation_id):
        serializer = ReadInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            conversation = participant_conversation(
                request.user, conversation_id, lock=True
            )
            message = get_object_or_404(
                ConversationMessage,
                conversation=conversation,
                pk=serializer.validated_data["message_id"],
            )
            field = (
                "first_read_id"
                if conversation.first_id == request.user.pk
                else "second_read_id"
            )
            setattr(conversation, field, max(getattr(conversation, field), message.pk))
            conversation.save(update_fields=[field])
        return Response({"read_through": getattr(conversation, field)})


class ConversationBlockView(ConversationView):
    def post(self, request, conversation_id):
        with transaction.atomic():
            conversation = participant_conversation(
                request.user, conversation_id, lock=True
            )
            other = other_user(conversation, request.user)
            if other is None:
                return Response({"detail": "Participant is unavailable."}, status=404)
            MessageBlock.objects.get_or_create(blocker=request.user, blocked=other)
        return Response(conversation_data(conversation, request.user))

    def delete(self, request, conversation_id):
        with transaction.atomic():
            conversation = participant_conversation(
                request.user, conversation_id, lock=True
            )
            other = other_user(conversation, request.user)
            # The block ends but is kept (soft deletes ticket 02): copied to
            # its history first; MESSAGE_BLOCKS is only who is blocked now.
            for block in MessageBlock.objects.select_for_update().filter(
                blocker=request.user, blocked=other
            ):
                MessageBlockHistory.objects.create(
                    blocker_id=block.blocker_id,
                    blocked_id=block.blocked_id,
                    blocked_at=block.created_at,
                    unblocked_at=timezone.now(),
                )
                block.delete()
        return Response(conversation_data(conversation, request.user))


class ReportInput(serializers.Serializer):
    reason = serializers.CharField(max_length=2000)


class ConversationReportView(ConversationView):
    def post(self, request, conversation_id):
        conversation = participant_conversation(request.user, conversation_id)
        serializer = ReportInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = MessageReport.objects.create(
            conversation=conversation,
            reporter=request.user,
            reason=serializer.validated_data["reason"],
        )
        return Response({"report_id": report.pk}, status=201)
