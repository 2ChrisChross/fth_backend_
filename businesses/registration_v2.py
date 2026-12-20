"""Bulk-buyer V2 registration with private R2 documents.

The upload, storage and reapplication logic is shared with movers in
shared/account_documents.py; this module supplies the buyer specifics.
"""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers, status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

# r2 stays importable from here: tests patch businesses.registration_v2.r2.*
from farmers import r2  # noqa: F401
from farmers.web_views import check_address
from shared import account_documents
from shared.account_documents import DocumentSet, discard  # noqa: F401
from shared.models import User
from shared.registration import resolve_enum_order_id
from shared.throttles import LoginAccountThrottle

from .models import BuyerDocumentUpload
from .serializers import BulkBuyerRegistrationSerializer
from .views import create_buyer

DOCUMENT_TYPES = (
    "birth_certificate",
    "business_utility_bill",
    "business_permit",
    "national_id",
)
PREFIX = "buyer_registration:"
BUYER_DOCUMENTS = DocumentSet(
    kind="businesses",
    role="Bulk_Buyer",
    types=DOCUMENT_TYPES,
    folder="businesses",
    prefix=PREFIX,
    claim_model=BuyerDocumentUpload,
    replaced_action="BUYER_DOCUMENT_REPLACED",
    label="Buyer",
)


class RegistrationThrottle(AnonRateThrottle):
    scope = "buyer_register_v2"
    rate = "20/hour"


class UploadThrottle(AnonRateThrottle):
    scope = "buyer_upload_v2"
    rate = "60/hour"


def read_document_uploads(tokens):
    return account_documents.read_document_uploads(BUYER_DOCUMENTS, tokens)


def documents_need_replacement(user):
    return account_documents.documents_need_replacement(BUYER_DOCUMENTS, user)


def store_documents(user, payloads, copied):
    account_documents.store_documents(BUYER_DOCUMENTS, user, payloads, copied)


class BuyerRegistrationV2Serializer(BulkBuyerRegistrationSerializer):
    documents = None
    uploads = serializers.ListField(
        child=serializers.CharField(), min_length=4, max_length=4
    )
    password = serializers.CharField(
        write_only=True, max_length=128, trim_whitespace=False
    )
    password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if attrs.pop("password_confirm") != attrs["password"]:
            raise serializers.ValidationError(
                {"password_confirm": ["The passwords do not match."]}
            )
        for field in ("personal_address", "business_address"):
            # Either may go without a pin when it says so (ticket 48).
            error = check_address(attrs[field], allow_no_pin=True)
            if error:
                raise serializers.ValidationError({field: [error]})
        try:
            attrs["upload_payloads"] = read_document_uploads(attrs["uploads"])
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"uploads": exc.detail}) from exc
        attrs["documents"] = []
        return attrs


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([UploadThrottle])
def upload_slots(request):
    return account_documents.upload_slots_response(BUYER_DOCUMENTS, request)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RegistrationThrottle])
def register(request):
    serializer = BuyerRegistrationV2Serializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    role_id = resolve_enum_order_id("role", "Bulk_Buyer")
    if role_id is None:
        return Response({"detail": "Buyer role is not configured."}, status=503)
    if User.objects.filter(username=data["username"]).exists():
        return Response({"username": ["This username is already in use."]}, status=409)
    result = account_documents.register_with_documents(
        BUYER_DOCUMENTS,
        data["upload_payloads"],
        lambda: (create_buyer(data, role_id, request), None),
    )
    if isinstance(result, Response):
        return result
    return Response({"user_id": result.pk}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RegistrationThrottle, LoginAccountThrottle])
def reapply(request):
    return account_documents.reapply_response(BUYER_DOCUMENTS, request)
