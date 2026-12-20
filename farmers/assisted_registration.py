"""Staff-assisted registration (capstone ticket 19): Staff register a Farmer
who has no smartphone, with the documents they scanned or photographed.

The Account is SMS-only: no app password is shown to anyone (a random one is
stored, so nobody can sign in until the Farmer sets their own through account
recovery), SMS is on, and the Farmer verifies by texting ``VERIFY <code>``.
Review and the mailed Verification Code work as for any Farmer (ADR 0001).
The fields and their rules are V2 registration's; the audit log's CREATE
entry names the Staff member who registered the Farmer.
"""

import re
import secrets
import uuid

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers

from farmers import r2
from farmers.registration import create_farmer_registration
from farmers.registration_v2 import (
    DOCUMENT_TYPES,
    FarmerRegistrationV2Serializer,
    _discard,
    _extension,
)
from shared.models import ElectronicDocument, SmsSetting, User
from shared.phones import normalize_phone
from shared.registration import resolve_enum_order_id


class StaffFarmerRegistrationSerializer(FarmerRegistrationV2Serializer):
    """V2 registration's fields without a password or upload tokens; the
    username may be left out."""

    uploads = None
    password = None
    password_confirm = None
    username = serializers.RegexField(
        r"^[A-Za-z0-9_.-]+$", max_length=150, required=False, allow_blank=True
    )

    def validate_username(self, value):
        return super().validate_username(value) if value else value

    def read_uploads(self, attrs):
        """The documents come with the form (see ``checked_documents``)."""

    def check_region(self, attrs):
        """No Region III catalogue check (ticket 22). A Farmer from a
        neighbouring area the catalogue does not cover cannot register alone;
        Staff confirm the area when they register them (Delimitation 1)."""


def checked_documents(files):
    """One uploaded file per document type, in DOCUMENT_TYPES order, as
    ``{doc_type: file}``. ``files`` maps ``file_1`` … ``file_5`` to Django
    UploadedFiles. Raises ValidationError naming the first problem."""
    documents = {}
    for index, doc_type in enumerate(DOCUMENT_TYPES, start=1):
        label = doc_type.replace("_", " ")
        upload = files.get(f"file_{index}")
        if not upload:
            raise serializers.ValidationError({f"file_{index}": [f"Add the {label}."]})
        content_type = upload.content_type or ""
        try:
            r2.check_document(doc_type, content_type, upload.size)
            upload.seek(0)
            if not r2.content_matches(content_type, upload.read(16)):
                raise r2.UploadError(f"The {label} does not match its file type.")
            upload.seek(0)
        except r2.UploadError as error:
            raise serializers.ValidationError(
                {f"file_{index}": [f"{label}: {error}"]}
            ) from error
        documents[doc_type] = upload
    return documents


def free_username(phone):
    """``farmer_<last 7 digits>``, with a number added when it is taken."""
    digits = re.sub(r"\D", "", phone)
    base = f"farmer_{digits[-7:]}"
    name, count = base, 1
    while User.objects.filter(username=name).exists():
        count += 1
        name = f"{base}_{count}"
    return name


def register_sms_only_farmer(data, documents, staff_user, request=None):
    """Create the Farmer, store the documents and turn SMS on. ``data`` is
    StaffFarmerRegistrationSerializer's validated data and ``documents``
    ``checked_documents()``'s result. Returns create_farmer_registration's
    result."""
    data = {
        **data,
        "username": data.get("username")
        or free_username(normalize_phone(data["phonenumber"])),
        "password": secrets.token_urlsafe(32),
    }
    stored = []
    try:
        with transaction.atomic():
            result = create_farmer_registration(
                data,
                request,
                staff_user=staff_user,
                audit_values={"registered_by": "Staff", "sms_only": True},
            )
            user = result["user"]
            user.preferred_area_unit = data["farm_size_unit"]
            user.save(update_fields=["preferred_area_unit"])
            for doc_type, upload in documents.items():
                extension = _extension(upload.content_type)
                key = (
                    f"farmers/{user.user_id}/{doc_type.lower()}/"
                    f"{uuid.uuid4()}.{extension}"
                )
                r2.put_object(key, upload.read(), upload.content_type)
                stored.append(key)
                doc_type_id = resolve_enum_order_id("document_type", doc_type) or 1
                result["document_type_order_ids"].append(doc_type_id)
                ElectronicDocument.objects.create(
                    user=user,
                    doc_title=f"Registration document: {doc_type}",
                    doc_type=doc_type_id,
                    storage_key=key,
                    content_type=upload.content_type,
                    file_size=upload.size,
                    file_extension=extension,
                    verification_status=0,
                    date_time_uploaded=timezone.now(),
                )
            result["document_count"] = len(documents)
            SmsSetting.objects.create(user=user, enabled=True, sms_only=True)
    except IntegrityError as exc:
        _discard(stored)
        raise serializers.ValidationError(
            {"username": ["This username is already taken."]}
        ) from exc
    except Exception:
        _discard(stored)
        raise
    return result
