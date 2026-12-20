"""Mover V2 registration with private R2 documents.

Same flow as bulk buyers (shared/account_documents.py): upload-urls/, direct
PUT to R2, then register/ with the upload tokens; reapply/ after a rejection
whose documents were purged. The vehicle photo is linked to the first vehicle.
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

from farmers.web_views import check_address
from shared import account_documents
from shared.account_documents import DocumentSet
from shared.throttles import LoginAccountThrottle

from .models import MoverDocumentUpload, Vehicle
from .serializers import MoverRegistrationSerializer
from .views import create_mover_account, registration_preconditions

DOCUMENT_TYPES = (
    "ltfrb_franchise_for_trucking",
    "vehicle_photo",
    "vehicle_driver_license",
    "national_id",
    "official_receipt",
    "certificate_of_registration",
    "nbi_clearance",
)
MOVER_DOCUMENTS = DocumentSet(
    kind="movers",
    role="Mover_Manager",
    types=DOCUMENT_TYPES,
    # Existing R2 objects live under logistics/; purging finds them by prefix.
    folder="logistics",
    # A signing prefix for upload tokens: kept from before the rename (ticket 06)
    # so tokens issued just before a deploy stay valid.
    prefix="logistics_registration:",
    claim_model=MoverDocumentUpload,
    replaced_action="MOVER_DOCUMENT_REPLACED",
    label="Mover",
)


class RegistrationThrottle(AnonRateThrottle):
    scope = "movers_register_v2"
    rate = "20/hour"


class UploadThrottle(AnonRateThrottle):
    scope = "movers_upload_v2"
    rate = "60/hour"


def vehicle_photo_link(vehicle):
    return lambda name: vehicle if name == "vehicle_photo" else None


class MoverRegistrationV2Serializer(MoverRegistrationSerializer):
    documents = None
    uploads = serializers.ListField(
        child=serializers.CharField(),
        min_length=len(DOCUMENT_TYPES),
        max_length=len(DOCUMENT_TYPES),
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
        for field in ("personal_address", "company_address"):
            # Either may go without a pin when it says so (ticket 48).
            error = check_address(attrs[field], allow_no_pin=True)
            if error:
                raise serializers.ValidationError({field: [error]})
        try:
            attrs["upload_payloads"] = account_documents.read_document_uploads(
                MOVER_DOCUMENTS, attrs["uploads"]
            )
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"uploads": exc.detail}) from exc
        return attrs


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([UploadThrottle])
def upload_slots(request):
    return account_documents.upload_slots_response(MOVER_DOCUMENTS, request)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RegistrationThrottle])
def register(request):
    serializer = MoverRegistrationV2Serializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    checked = registration_preconditions(data)
    if isinstance(checked, Response):
        return checked
    role_id, body_type_id = checked

    def create_account():
        user, vehicle = create_mover_account(data, role_id, body_type_id, request)
        return user, vehicle_photo_link(vehicle)

    result = account_documents.register_with_documents(
        MOVER_DOCUMENTS, data["upload_payloads"], create_account
    )
    if isinstance(result, Response):
        return result
    return Response({"user_id": result.pk}, status=status.HTTP_201_CREATED)


def first_vehicle_link(user):
    vehicle = (
        Vehicle.objects.filter(user=user, deleted_at__isnull=True)
        .order_by("vehicle_id")
        .first()
    )
    return vehicle_photo_link(vehicle)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RegistrationThrottle, LoginAccountThrottle])
def reapply(request):
    return account_documents.reapply_response(
        MOVER_DOCUMENTS, request, vehicle_for_user=first_vehicle_link
    )
