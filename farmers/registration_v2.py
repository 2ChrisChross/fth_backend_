import uuid

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers

from farmers import r2
from farmers.area_units import (
    DEFAULT_UNIT,
    MAX_HECTARES,
    MIN_HECTARES,
    SQUARE_METERS_PER_UNIT,
    to_hectares,
)
from farmers.registration import (
    create_farmer_registration,
    farm_address,
    residence_address,
)
from farmers.serializers import FarmerRegistrationSerializer
from farmers.web_views import check_address
from shared.models import ElectronicDocument, User
from shared.registration import resolve_enum_order_id

DOCUMENT_TYPES = (
    "Utility Bills",
    "Valid_ID",
    "Owner_Address",
    "Farm_Ownership",
    r2.PROFILE_PHOTO,
)
# The house number and street are joined into one 255-character address column.
# Both may be left out (capstone ticket 46).
HOUSE_NUMBER_MAX = 30
STREET_MAX = 220


class UploadSlotFileSerializer(serializers.Serializer):
    doc_type = serializers.ChoiceField(choices=DOCUMENT_TYPES)
    content_type = serializers.CharField()
    size = serializers.IntegerField(min_value=1)


class UploadSlotsSerializer(serializers.Serializer):
    files = UploadSlotFileSerializer(many=True, allow_empty=False)

    def validate_files(self, files):
        doc_types = [item["doc_type"] for item in files]
        if len(set(doc_types)) != len(doc_types):
            raise serializers.ValidationError("Send each document type only once.")
        return files


class FarmerRegistrationV2Serializer(FarmerRegistrationSerializer):
    uploads = serializers.ListField(child=serializers.CharField(), allow_empty=False)
    password = serializers.CharField(
        write_only=True, max_length=128, trim_whitespace=False
    )
    password_confirm = serializers.CharField(
        write_only=True, required=False, trim_whitespace=False
    )
    house_number = serializers.CharField(
        max_length=HOUSE_NUMBER_MAX, required=False, allow_blank=True, default=""
    )
    street = serializers.CharField(
        max_length=STREET_MAX, required=False, allow_blank=True, default=""
    )
    farm_house_number = serializers.CharField(
        max_length=HOUSE_NUMBER_MAX, required=False, allow_blank=True, default=""
    )
    farm_street = serializers.CharField(
        max_length=STREET_MAX, required=False, allow_blank=True, default=""
    )
    farm_size = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=0,
        error_messages={"invalid": "Enter a valid number."},
    )
    farm_size_unit = serializers.ChoiceField(
        choices=tuple(SQUARE_METERS_PER_UNIT), default=DEFAULT_UNIT
    )

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("This username is already taken.")
        return value

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def validate(self, attrs):
        confirm = attrs.pop("password_confirm", None)
        if confirm is not None and confirm != attrs["password"]:
            raise serializers.ValidationError(
                {"password_confirm": ["The passwords do not match."]}
            )
        self.check_farm_area(attrs)
        self.check_region(attrs)
        self.read_uploads(attrs)
        attrs["document_urls"] = []
        attrs["document_type_names"] = []
        return attrs

    def check_farm_area(self, attrs):
        """The farm size in its unit, stored in hectares within the limits."""
        unit = attrs["farm_size_unit"]
        hectares = to_hectares(attrs["farm_size"], unit)
        if not MIN_HECTARES <= hectares <= MAX_HECTARES:
            raise serializers.ValidationError(
                {
                    "farm_size": [
                        f"Farm size must be between {MIN_HECTARES} and "
                        f"{MAX_HECTARES} hectares."
                    ]
                }
            )
        attrs["farm_size"] = hectares

    def check_region(self, attrs):
        """Delimitation 1 (ticket 22): both addresses are in the Region III
        catalogue and match their map pins, as for Buyers, Movers and new
        Farms. Checked before the uploads are read."""
        errors = {
            name: [error]
            for name, address in (
                ("personal_address", residence_address(attrs)),
                ("farm_address", farm_address(attrs)),
            )
            # Either may go without a pin when it says so (ticket 48).
            if (error := check_address(address, allow_no_pin=True))
        }
        if errors:
            raise serializers.ValidationError(errors)

    def read_uploads(self, attrs):
        """One signed upload for each of the five document types."""
        try:
            payloads = [r2.read_upload_token(token) for token in attrs["uploads"]]
        except r2.UploadError as exc:
            raise serializers.ValidationError({"uploads": [str(exc)]}) from exc
        if sorted(item["doc_type"] for item in payloads) != sorted(DOCUMENT_TYPES):
            raise serializers.ValidationError(
                {"uploads": ["Upload one file for each of the five document types."]}
            )
        attrs["upload_payloads"] = payloads


def _extension(content_type):
    return r2.ALLOWED_CONTENT_TYPES[content_type][0]


def create_farmer_registration_v2(data, request):
    payloads = data["upload_payloads"]
    for payload in payloads:
        r2.verify_upload(payload)
    copied = []
    try:
        with transaction.atomic():
            result = create_farmer_registration(data, request)
            user = result["user"]
            user.preferred_area_unit = data["farm_size_unit"]
            user.save(update_fields=["preferred_area_unit"])
            for payload in payloads:
                extension = _extension(payload["content_type"])
                key = (
                    f"farmers/{user.user_id}/{payload['doc_type'].lower()}/"
                    f"{uuid.uuid4()}.{extension}"
                )
                r2.copy_object(payload["key"], key)
                copied.append(key)
                doc_type_id = (
                    resolve_enum_order_id("document_type", payload["doc_type"]) or 1
                )
                result["document_type_order_ids"].append(doc_type_id)
                ElectronicDocument.objects.create(
                    user=user,
                    doc_title=f"Registration document: {payload['doc_type']}",
                    doc_type=doc_type_id,
                    storage_key=key,
                    content_type=payload["content_type"],
                    file_size=payload["size"],
                    file_extension=extension,
                    verification_status=0,
                    date_time_uploaded=timezone.now(),
                )
            result["document_count"] = len(payloads)
    except IntegrityError as exc:
        _discard(copied)
        raise serializers.ValidationError(
            {"username": ["This username is already taken."]}
        ) from exc
    except Exception:
        _discard(copied)
        raise
    _discard(payload["key"] for payload in payloads)
    return result


def _discard(keys):
    for key in keys:
        try:
            r2.delete_object(key)
        except Exception:
            pass


def request_upload_marker(request_id):
    return f"request:{request_id}"


def store_requested_upload(payload, farmer_id, request_id):
    """Copy a verified pending upload to its permanent key; returns model fields."""
    extension = _extension(payload["content_type"])
    key = f"farmers/{farmer_id}/requests/{request_id}/{uuid.uuid4()}.{extension}"
    r2.copy_object(payload["key"], key)
    return {
        "storage_key": key,
        "content_type": payload["content_type"],
        "file_size": payload["size"],
        "file_extension": extension,
    }
