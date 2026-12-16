from decimal import Decimal

from rest_framework import serializers

from shared.registration import PHONE_IN_USE_MESSAGE, phone_number_in_use
from shared.serializers import (
    AddressInputSerializer,
    RegistrationDocumentInputSerializer,
)

from .models import LEGACY_MOVER_ROLE, MOVER_MANAGER_ROLE


class StrictBooleanField(serializers.BooleanField):
    default_error_messages = {
        "invalid": "Must be a JSON boolean.",
    }

    def to_internal_value(self, data):
        if not isinstance(data, bool):
            self.fail("invalid")
        return data


class MoverVehicleInputSerializer(serializers.Serializer):
    model = serializers.CharField(max_length=255)
    plate_number = serializers.CharField(max_length=255)
    # Must be positive (vehicle_*_capacity_positive database checks).
    max_weight_capacity_kg = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )
    max_volume_capacity_m3 = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )
    body_type = serializers.CharField(max_length=255)
    is_refrigerated = StrictBooleanField()


class MoverRegistrationSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True)
    first_name = serializers.CharField(max_length=255)
    middle_name = serializers.CharField(
        max_length=255, required=False, allow_blank=True
    )
    last_name = serializers.CharField(max_length=255)
    date_of_birth = serializers.DateField()
    phone_number = serializers.CharField(max_length=255)
    company_name = serializers.CharField(max_length=255)
    company_phone = serializers.CharField(max_length=255)
    company_email = serializers.EmailField(max_length=255)
    role = serializers.CharField(required=False, allow_blank=True)
    personal_address = AddressInputSerializer()
    company_address = AddressInputSerializer()
    vehicle = MoverVehicleInputSerializer()
    documents = RegistrationDocumentInputSerializer(many=True)

    def validate_phone_number(self, value):
        if phone_number_in_use(value):
            raise serializers.ValidationError(PHONE_IN_USE_MESSAGE)
        return value

    def validate_role(self, value):
        # Older clients still send the pre-rename role value.
        if value not in (MOVER_MANAGER_ROLE, LEGACY_MOVER_ROLE):
            raise serializers.ValidationError(f"Must be {MOVER_MANAGER_ROLE}.")
        return MOVER_MANAGER_ROLE

    def validate_documents(self, documents):
        required_types = {
            "ltfrb_franchise_for_trucking",
            "vehicle_photo",
            "vehicle_driver_license",
            "national_id",
            "official_receipt",
            "certificate_of_registration",
            "nbi_clearance",
        }
        supplied_types = {document["type"] for document in documents}
        if not required_types.issubset(supplied_types):
            raise serializers.ValidationError(
                "Provide all required document types and URLs."
            )
        return documents

    def validate(self, attrs):
        if attrs.get("role") != MOVER_MANAGER_ROLE:
            raise serializers.ValidationError(
                {"role": [f"Must be {MOVER_MANAGER_ROLE}."]}
            )
        return attrs
