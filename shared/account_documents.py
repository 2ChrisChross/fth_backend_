"""Private registration documents for bulk-buyer and logistics accounts.

Both account types register the same way (V2):

1. ``upload-urls/``: the client asks for one presigned R2 PUT per document.
2. The client uploads each file straight to R2 (``pending/<uuid>.<ext>``).
3. ``register/``: the client sends the form plus the upload tokens. The server
   verifies each object, creates the account, copies every file to
   ``<folder>/<user_id>/documents/<uuid>.<ext>`` and records the claim so a
   token cannot be reused.
4. Staff review. If rejected, ``purge_rejected_account_documents`` deletes the
   files after N days; the applicant can then ``reapply/`` with new files.

A :class:`DocumentSet` holds what differs between account types. Farmers use
their own flow in ``farmers/registration_v2.py``.
"""

import logging
import uuid
from dataclasses import dataclass, field

from django.contrib.auth.hashers import check_password
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from farmers import r2
from shared.audit import log_staff_audit_change
from shared.models import AccountCodeRequest, ElectronicDocument, User
from shared.registration import resolve_enum_order_id

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DocumentSet:
    kind: str  # AccountCodeRequest.kind: "businesses" or "logistics"
    role: str  # role enum value
    types: tuple  # required document names (also stored as doc_title)
    folder: str  # R2 folder: <folder>/<user_id>/documents/
    prefix: str  # marks upload tokens as belonging to this flow; never change
    claim_model: type  # model with unique upload_key + document FK
    replaced_action: str  # audit action when reapplying replaces a document
    label: str = field(default="Account")

    def storage_prefix(self, user_id):
        return f"{self.folder}/{user_id}/documents/"


def document_set_for(kind):
    """The DocumentSet for an AccountCodeRequest kind (imported lazily)."""
    if kind == "businesses":
        from businesses.registration_v2 import BUYER_DOCUMENTS

        return BUYER_DOCUMENTS
    if kind == "logistics":
        from logistics.registration_v2 import LOGISTICS_DOCUMENTS

        return LOGISTICS_DOCUMENTS
    raise ValueError(f"Unknown account kind: {kind}")


def storage_unavailable(document_set):
    logger.exception("%s document storage is not configured", document_set.label)
    return Response({"detail": "Document storage is unavailable."}, status=503)


def upload_slots_serializer(document_set):
    class UploadFileSerializer(serializers.Serializer):
        doc_type = serializers.ChoiceField(choices=document_set.types)
        content_type = serializers.CharField()
        size = serializers.IntegerField(min_value=1)

    class UploadSlotsSerializer(serializers.Serializer):
        files = UploadFileSerializer(
            many=True, allow_empty=False, max_length=len(document_set.types)
        )

        def validate_files(self, files):
            types = [item["doc_type"] for item in files]
            if len(set(types)) != len(types):
                raise serializers.ValidationError("Send each document type only once.")
            return files

    return UploadSlotsSerializer


def upload_slots_response(document_set, request):
    serializer = upload_slots_serializer(document_set)(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        slots = []
        for item in serializer.validated_data["files"]:
            slot = r2.create_upload_slot(
                document_set.prefix + item["doc_type"],
                item["content_type"],
                item["size"],
                bind_size=True,
            )
            slot["doc_type"] = item["doc_type"]
            slots.append(slot)
    except r2.UploadError as exc:
        return Response({"detail": str(exc)}, status=400)
    except r2.R2NotConfigured:
        return storage_unavailable(document_set)
    return Response({"uploads": slots})


def read_document_uploads(document_set, tokens):
    try:
        payloads = [r2.read_upload_token(token) for token in tokens]
    except r2.UploadError as exc:
        raise serializers.ValidationError(str(exc)) from exc
    expected = sorted(document_set.prefix + name for name in document_set.types)
    if sorted(p["doc_type"] for p in payloads) != expected or len(
        {p["key"] for p in payloads}
    ) != len(document_set.types):
        raise serializers.ValidationError("Upload one file for each required document.")
    return payloads


def verify_uploads(payloads):
    """Check every pending object; adds its ETag. Raises r2 errors."""
    for payload in payloads:
        payload["etag"] = r2.verify_upload(payload, require_stable=True)


def documents_need_replacement(document_set, user):
    documents = user.electronic_documents.filter(doc_title__in=document_set.types)
    if not documents.filter(date_time_deleted__isnull=False).exists():
        return False
    active = documents.filter(date_time_deleted__isnull=True).filter(
        Q(storage_key__isnull=False) | (Q(file_url__isnull=False) & ~Q(file_url=""))
    )
    return not set(document_set.types).issubset(
        set(active.values_list("doc_title", flat=True))
    )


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


def store_documents(document_set, user, payloads, copied, vehicle_for=None):
    """Copy verified uploads to permanent keys and record them.

    ``copied`` collects the new keys so the caller can delete them if the
    surrounding transaction fails. ``vehicle_for(name)`` may return a vehicle
    to link the document to (logistics vehicle photos).
    """
    for payload in payloads:
        name = payload["doc_type"][len(document_set.prefix) :]
        extension = r2.ALLOWED_CONTENT_TYPES[payload["content_type"]][0]
        key = f"{document_set.storage_prefix(user.pk)}{uuid.uuid4()}.{extension}"
        copied.append(key)
        r2.copy_object(
            payload["key"],
            key,
            expected_etag=payload["etag"],
            content_type=payload["content_type"],
        )
        document = ElectronicDocument.objects.create(
            user=user,
            vehicle=vehicle_for(name) if vehicle_for else None,
            doc_title=name,
            doc_type=resolve_enum_order_id("document_type", name),
            storage_key=key,
            content_type=payload["content_type"],
            file_size=payload["size"],
            file_extension=extension,
            verification_status=0,
            date_time_uploaded=timezone.now(),
        )
        document_set.claim_model.objects.create(
            upload_key=payload["key"], document=document
        )


def register_with_documents(document_set, payloads, create_account):
    """Verify uploads, run ``create_account()`` and store documents atomically.

    ``create_account`` returns ``(user, vehicle_for)``; it runs inside the
    transaction. Returns a Response for errors, or the created user.
    """
    try:
        verify_uploads(payloads)
    except r2.UploadError as exc:
        return Response({"uploads": [str(exc)]}, status=400)
    except r2.R2NotConfigured:
        return storage_unavailable(document_set)
    copied = []
    try:
        with transaction.atomic():
            user, vehicle_for = create_account()
            store_documents(document_set, user, payloads, copied, vehicle_for)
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
    discard(payload["key"] for payload in payloads)
    return user


def reapplication_serializer(document_set):
    class ReapplicationSerializer(serializers.Serializer):
        username = serializers.CharField(max_length=150)
        password = serializers.CharField(write_only=True, trim_whitespace=False)
        uploads = serializers.ListField(
            child=serializers.CharField(),
            min_length=len(document_set.types),
            max_length=len(document_set.types),
        )

        def validate_uploads(self, value):
            return read_document_uploads(document_set, value)

    return ReapplicationSerializer


def reapply_response(document_set, request, vehicle_for_user=None):
    """Replace purged documents after a rejection and reopen review."""
    serializer = reapplication_serializer(document_set)(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    role_id = resolve_enum_order_id("role", document_set.role)
    if role_id is None:
        return Response(
            {"detail": f"{document_set.label} role is not configured."}, status=503
        )
    user = User.objects.filter(
        username=data["username"], role=role_id, deleted_at__isnull=True
    ).first()
    if user is None or not check_password(data["password"], user.password_hash or ""):
        return Response({"detail": "Invalid username or password."}, status=401)
    try:
        verify_uploads(data["uploads"])
    except r2.UploadError as exc:
        return Response({"uploads": [str(exc)]}, status=400)
    except r2.R2NotConfigured:
        return storage_unavailable(document_set)
    copied = []
    obsolete = []
    try:
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user.pk)
            latest = (
                AccountCodeRequest.objects.filter(user=user, kind=document_set.kind)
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
                or not documents_need_replacement(document_set, user)
            ):
                return Response(
                    {"detail": "This account cannot submit replacement documents."},
                    status=409,
                )
            old_documents = list(
                user.electronic_documents.filter(
                    doc_title__in=document_set.types, date_time_deleted__isnull=True
                )
            )
            vehicle_for = vehicle_for_user(user) if vehicle_for_user else None
            store_documents(document_set, user, data["uploads"], copied, vehicle_for)
            for document in old_documents:
                if document.storage_key:
                    obsolete.append(document.storage_key)
                document.date_time_deleted = timezone.now()
                document.save(update_fields=["date_time_deleted"])
                log_staff_audit_change(
                    staff_user=None,
                    user=user,
                    action_type=document_set.replaced_action,
                    target_table="ELECTRONIC_DOCUMENTS",
                    target_id=document.pk,
                    request=request,
                )
            AccountCodeRequest.objects.create(user=user, kind=document_set.kind)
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
