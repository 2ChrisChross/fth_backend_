import logging
import random
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from farmers import r2
from farmers.authentication import FarmerJWTAuthentication
from shared.conversations import block_state, conversation_data, message_data
from shared.models import (
    Conversation,
    ConversationMessage,
    MessageImage,
    MockBuyer,
    MockBuyerReply,
    User,
)
from shared.registration import resolve_enum_order_id

logger = logging.getLogger(__name__)
REPLIES = (
    "Is this crop still available?",
    "Could you tell me the available quantity?",
    "What price are you asking per kilogram?",
    "When would the harvest be ready?",
    "Can we discuss the delivery arrangements?",
)


class MockBuyerInput(serializers.Serializer):
    name = serializers.CharField(max_length=100)


@method_decorator(never_cache, name="dispatch")
class MockBuyerView(APIView):
    authentication_classes = [FarmerJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        if not settings.ENABLE_MOCK_BUYERS:
            raise Http404
        super().initial(request, *args, **kwargs)

    def get(self, request):
        buyers = MockBuyer.objects.filter(owner=request.user).select_related("buyer")
        return Response(
            [
                {
                    "id": item.pk,
                    "buyer_id": item.buyer_id,
                    "name": item.buyer.first_name,
                    "deleting": item.deleting,
                }
                for item in buyers
            ]
        )

    def post(self, request):
        serializer = MockBuyerInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        buyer_role = resolve_enum_order_id("role", "Bulk_Buyer")
        if buyer_role is None:
            return Response({"detail": "Buyer role is not configured."}, status=503)
        with transaction.atomic():
            buyer = User.objects.create(
                username=f"mock_{uuid.uuid4().hex}",
                password_hash=make_password(None),
                first_name=serializer.validated_data["name"],
                role=buyer_role,
                is_verified=1,
            )
            mock = MockBuyer.objects.create(owner=request.user, buyer=buyer)
            first, second = sorted((request.user.pk, buyer.pk))
            conversation = Conversation.objects.create(first_id=first, second_id=second)
        return Response(
            {
                "id": mock.pk,
                "conversation": conversation_data(conversation, request.user),
            },
            status=201,
        )


class MockBuyerDeleteView(MockBuyerView):
    http_method_names = ["delete", "options"]

    def delete(self, request, mock_id):
        with transaction.atomic():
            mock = get_object_or_404(
                MockBuyer.objects.select_for_update(), pk=mock_id, owner=request.user
            )
            conversations = list(
                Conversation.objects.select_for_update().filter(
                    Q(first=mock.buyer) | Q(second=mock.buyer)
                )
            )
            if any(
                request.user.pk not in (item.first_id, item.second_id)
                for item in conversations
            ):
                logger.error("Mock buyer %s has an unexpected conversation", mock.pk)
                return Response(
                    {"detail": "Cannot delete this mock buyer; contact support."},
                    status=409,
                )
            mock.deleting = True
            mock.save(update_fields=["deleting"])
            ids = [item.pk for item in conversations]

        try:
            keys = list(
                MessageImage.objects.filter(
                    message__conversation_id__in=ids
                ).values_list("storage_key", flat=True)
            )
            for key in keys:
                r2.delete_object(key)
        except Exception:
            logger.exception("Could not remove images for mock buyer %s", mock_id)
            return Response(
                {
                    "detail": (
                        "Could not delete the images. Retry deleting this mock buyer."
                    )
                },
                status=503,
            )

        with transaction.atomic():
            mock = get_object_or_404(
                MockBuyer.objects.select_for_update(), pk=mock_id, owner=request.user
            )
            Conversation.objects.filter(pk__in=ids).delete()
            mock.buyer.delete()
        return Response(status=204)


class MockBuyerReplyView(MockBuyerView):
    http_method_names = ["post", "options"]

    def post(self, request, mock_id, message_id):
        with transaction.atomic():
            mock = get_object_or_404(
                MockBuyer.objects.select_for_update(),
                pk=mock_id,
                owner=request.user,
                deleting=False,
            )
            conversation = get_object_or_404(
                Conversation.objects.select_for_update().filter(
                    Q(first=request.user, second=mock.buyer)
                    | Q(second=request.user, first=mock.buyer)
                )
            )
            source = get_object_or_404(
                ConversationMessage,
                pk=message_id,
                conversation=conversation,
                sender=request.user,
            )
            existing = (
                MockBuyerReply.objects.filter(source=source)
                .select_related("reply")
                .first()
            )
            if existing:
                return Response(message_data(existing.reply))
            if source.created_at + timedelta(seconds=10) > timezone.now():
                return Response({"detail": "The reply is not ready yet."}, status=409)
            if block_state(request.user, mock.buyer)[1]:
                return Response({"detail": "Messaging is unavailable."}, status=403)
            reply = ConversationMessage.objects.create(
                conversation=conversation,
                sender=mock.buyer,
                body=random.choice(REPLIES),
            )
            MockBuyerReply.objects.create(source=source, reply=reply)
        return Response(message_data(reply), status=201)
