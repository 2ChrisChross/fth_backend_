from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers, status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from shared.models import PhoneNumber
from shared.phones import normalize_phone, phone_lookup_values

from .authentication import FarmerJWTAuthentication
from .models import FarmerCodeRequest
from .tokens import fresh_tokens
from .workflows import OPEN_CODE_REQUEST_STATUSES


class SensitiveChangeThrottle(UserRateThrottle):
    scope = "farmer_sensitive_change"
    rate = "10/hour"


class CurrentPasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(
        write_only=True, trim_whitespace=False, max_length=128
    )

    def validate_current_password(self, value):
        user = self.context["user"]
        if not check_password(value, user.password_hash or ""):
            raise serializers.ValidationError("The current password is incorrect.")
        return value


class PasswordChangeSerializer(CurrentPasswordSerializer):
    new_password = serializers.CharField(
        write_only=True, trim_whitespace=False, max_length=128
    )

    def validate_new_password(self, value):
        try:
            validate_password(value, user=self.context["user"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value


class PhoneChangeSerializer(CurrentPasswordSerializer):
    phone_number = serializers.RegexField(r"^\+?[0-9\s().-]{7,25}$", max_length=25)

    def validate_phone_number(self, value):
        value = normalize_phone(value)
        user = self.context["user"]
        current = user.phone_numbers.order_by("phone_id").first()
        if current is not None and normalize_phone(current.mobile_number) == value:
            raise serializers.ValidationError("This is already your phone number.")
        if (
            PhoneNumber.objects.filter(mobile_number__in=phone_lookup_values(value))
            .exclude(user=user)
            .exists()
        ):
            raise serializers.ValidationError("This phone number is already in use.")
        return value


@api_view(["POST"])
@authentication_classes([FarmerJWTAuthentication])
@permission_classes([IsAuthenticated])
@throttle_classes([SensitiveChangeThrottle])
def change_password_v2(request):
    serializer = PasswordChangeSerializer(
        data=request.data, context={"user": request.user}
    )
    serializer.is_valid(raise_exception=True)
    user = request.user
    user.password_hash = make_password(serializer.validated_data["new_password"])
    user.save(update_fields=["password_hash"])
    return Response(
        {
            "detail": "Password updated. Other devices are signed out.",
            **fresh_tokens(user),
        }
    )


@api_view(["POST"])
@authentication_classes([FarmerJWTAuthentication])
@permission_classes([IsAuthenticated])
@throttle_classes([SensitiveChangeThrottle])
def change_phone_v2(request):
    """Change the phone number and send the account back through verification."""
    serializer = PhoneChangeSerializer(
        data=request.data, context={"user": request.user}
    )
    serializer.is_valid(raise_exception=True)
    number = serializer.validated_data["phone_number"]
    user = request.user
    with transaction.atomic():
        phone = user.phone_numbers.order_by("phone_id").first()
        if phone is None:
            phone = PhoneNumber(user=user, phone_type="mobile", contact_status=1)
        phone.mobile_number = number
        phone.is_verified = 0
        phone.save()
        user.is_verified = 0
        user.verification_code = None
        user.verification_code_purpose = None
        user.verification_code_expires_at = None
        user.save(
            update_fields=[
                "is_verified",
                "verification_code",
                "verification_code_purpose",
                "verification_code_expires_at",
            ]
        )
        if not FarmerCodeRequest.objects.filter(
            user=user,
            purpose=FarmerCodeRequest.Purpose.VERIFICATION,
            status__in=OPEN_CODE_REQUEST_STATUSES,
        ).exists():
            FarmerCodeRequest.objects.create(
                user=user, purpose=FarmerCodeRequest.Purpose.VERIFICATION
            )
    return Response(
        {
            "detail": "Phone number updated. Staff must verify it again "
            "before you can sign in.",
            "reverification_required": True,
        },
        status=status.HTTP_200_OK,
    )
