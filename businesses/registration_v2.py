import logging
import uuid

from django.contrib.auth.hashers import check_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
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

from farmers import r2
from farmers.web_views import check_address
from shared.audit import log_staff_audit_change
from shared.models import AccountCodeRequest, ElectronicDocument, User
from shared.registration import resolve_enum_order_id

from .models import BuyerDocumentUpload
from .serializers import BulkBuyerRegistrationSerializer
from .views import create_buyer

logger = logging.getLogger(__name__)
DOCUMENT_TYPES = (
    "birth_certificate",
    "business_utility_bill",
    "business_permit",
    "national_id",
)
PREFIX = "buyer_registration:"


class RegistrationThrottle(AnonRateThrottle):
    scope = "buyer_register_v2"
    rate = "20/hour"


class UploadThrottle(AnonRateThrottle):
    scope = "buyer_upload_v2"
    rate = "60/hour"


class UploadFileSerializer(serializers.Serializer):
    doc_type = serializers.ChoiceField(choices=DOCUMENT_TYPES)
    content_type = serializers.CharField()
    size = serializers.IntegerField(min_value=1)


class UploadSlotsSerializer(serializers.Serializer):
    files = UploadFileSerializer(many=True, allow_empty=False, max_length=4)

    def validate_files(self, files):
        types = [item["doc_type"] for item in files]
        if len(set(types)) != len(types):
            raise serializers.ValidationError("Send each document type only once.")
        return files


def read_document_uploads(tokens):
    try:
        payloads = [r2.read_upload_token(token) for token in tokens]
    except r2.UploadError as exc:
        raise serializers.ValidationError(str(exc)) from exc
    if sorted(p["doc_type"] for p in payloads) != sorted(
        PREFIX + name for name in DOCUMENT_TYPES
    ) or len({p["key"] for p in payloads}) != len(DOCUMENT_TYPES):
        raise serializers.ValidationError("Upload one file for each required document.")
    return payloads


def documents_need_replacement(user):
    documents = user.electronic_documents.filter(doc_title__in=DOCUMENT_TYPES)
    if not documents.filter(date_time_deleted__isnull=False).exists():
        return False
    active = documents.filter(date_time_deleted__isnull=True).filter(
        Q(storage_key__isnull=False) | (Q(file_url__isnull=False) & ~Q(file_url=""))
    )
    return not set(DOCUMENT_TYPES).issubset(
        set(active.values_list("doc_title", flat=True))
    )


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
            error = check_address(attrs[field])
            if error:
                raise serializers.ValidationError({field: [error]})
        try:
            attrs["upload_payloads"] = read_document_uploads(attrs["uploads"])
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"uploads": exc.detail}) from exc
        attrs["documents"] = []
        return attrs


def discard(keys):
    removed = []
    for key in keys:
        try:
            r2.delete_object(key)
        except Exception:
            logger.exception("Could not remove a registration upload from storage")
        else:
            removed.append(key)
    return removed


def store_documents(user, payloads, copied):
    for payload in payloads:
        name = payload["doc_type"][len(PREFIX) :]
        extension = r2.ALLOWED_CONTENT_TYPES[payload["content_type"]][0]
        key = f"businesses/{user.pk}/documents/{uuid.uuid4()}.{extension}"
        copied.append(key)
        r2.copy_object(
            payload["key"],
            key,
            expected_etag=payload["etag"],
            content_type=payload["content_type"],
        )
        document = ElectronicDocument.objects.create(
            user=user,
            doc_title=name,
            doc_type=resolve_enum_order_id("document_type", name),
            storage_key=key,
            content_type=payload["content_type"],
            file_size=payload["size"],
            file_extension=extension,
            verification_status=0,
            date_time_uploaded=timezone.now(),
        )
        BuyerDocumentUpload.objects.create(upload_key=payload["key"], document=document)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([UploadThrottle])
def upload_slots(request):
    serializer = UploadSlotsSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        slots = []
        for item in serializer.validated_data["files"]:
            slot = r2.create_upload_slot(
                PREFIX + item["doc_type"],
                item["content_type"],
                item["size"],
                bind_size=True,
            )
            slot["doc_type"] = item["doc_type"]
            slots.append(slot)
    except r2.UploadError as exc:
        return Response({"detail": str(exc)}, status=400)
    except r2.R2NotConfigured:
        logger.exception("Buyer document storage is not configured")
        return Response({"detail": "Document storage is unavailable."}, status=503)
    return Response({"uploads": slots})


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
    try:
        for payload in data["upload_payloads"]:
            payload["etag"] = r2.verify_upload(payload, require_stable=True)
    except r2.UploadError as exc:
        return Response({"uploads": [str(exc)]}, status=400)
    except r2.R2NotConfigured:
        logger.exception("Buyer document storage is not configured")
        return Response({"detail": "Document storage is unavailable."}, status=503)
    copied = []
    try:
        with transaction.atomic():
            user = create_buyer(data, role_id, request)
            store_documents(user, data["upload_payloads"], copied)
    except IntegrityError:
        discard(copied)
        return Response(
            {"detail": "Registration conflicts with an existing record."}, status=409
        )
    except r2.UploadError as exc:
        discard(copied)
        return Response({"uploads": [str(exc)]}, status=400)
    except Exception:
        discard(copied)
        raise
    discard(payload["key"] for payload in data["upload_payloads"])
    return Response({"user_id": user.pk}, status=status.HTTP_201_CREATED)


class ReapplicationSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    uploads = serializers.ListField(
        child=serializers.CharField(), min_length=4, max_length=4
    )

    def validate_uploads(self, value):
        return read_document_uploads(value)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RegistrationThrottle])
def reapply(request):
    serializer = ReapplicationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    role_id = resolve_enum_order_id("role", "Bulk_Buyer")
    if role_id is None:
        return Response({"detail": "Buyer role is not configured."}, status=503)
    user = User.objects.filter(
        username=data["username"], role=role_id, deleted_at__isnull=True
    ).first()
    if user is None or not check_password(data["password"], user.password_hash or ""):
        return Response({"detail": "Invalid username or password."}, status=401)
    try:
        for payload in data["uploads"]:
            payload["etag"] = r2.verify_upload(payload, require_stable=True)
    except r2.UploadError as exc:
        return Response({"uploads": [str(exc)]}, status=400)
    except r2.R2NotConfigured:
        logger.exception("Buyer document storage is not configured")
        return Response({"detail": "Document storage is unavailable."}, status=503)
    copied = []
    obsolete = []
    try:
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user.pk)
            latest = (
                AccountCodeRequest.objects.filter(user=user, kind="businesses")
                .order_by("-requested_at", "-request_id")
                .first()
            )
            if (
                user.deleted_at
                or user.is_verified == 1
                or user.role != role_id
                or not check_password(data["password"], user.password_hash or "")
                or latest is None
                or latest.status != AccountCodeRequest.Status.REJECTED
                or not documents_need_replacement(user)
            ):
                return Response(
                    {"detail": "This account cannot submit replacement documents."},
                    status=409,
                )
            old_documents = list(
                user.electronic_documents.filter(
                    doc_title__in=DOCUMENT_TYPES, date_time_deleted__isnull=True
                )
            )
            store_documents(user, data["uploads"], copied)
            for document in old_documents:
                if document.storage_key:
                    obsolete.append(document.storage_key)
                document.date_time_deleted = timezone.now()
                document.save(update_fields=["date_time_deleted"])
                log_staff_audit_change(
                    staff_user=None,
                    user=user,
                    action_type="BUYER_DOCUMENT_REPLACED",
                    target_table="ELECTRONIC_DOCUMENTS",
                    target_id=document.pk,
                    request=request,
                )
            AccountCodeRequest.objects.create(user=user, kind="businesses")
    except IntegrityError:
        discard(copied)
        return Response({"detail": "A document upload was already used."}, status=409)
    except r2.UploadError as exc:
        discard(copied)
        return Response({"uploads": [str(exc)]}, status=400)
    except Exception:
        discard(copied)
        raise
    removed = discard(obsolete)
    ElectronicDocument.objects.filter(
        user=user, storage_key__in=removed, date_time_deleted__isnull=False
    ).update(storage_key=None)
    discard(payload["key"] for payload in data["uploads"])
    return Response(
        {"detail": "Replacement documents submitted for review."}, status=201
    )
