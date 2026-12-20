"""The SMS setting endpoint, mounted under each role's API by
sms_setting_patterns(authentication): /api/<role>/sms-settings/ (capstone
ticket 15).

GET gives the setting; PUT or PATCH changes ``enabled``, ``language`` and
``kinds`` (any left out keep their value). Languages come from the SMS
message catalogue, kinds from what the Account's role may have texted."""

from django.urls import path
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .sms_catalogue import languages
from .sms_notifications import (
    SMS_KINDS,
    chosen_kinds,
    default_kinds,
    kinds_for,
    sms_setting,
    verified_phone,
)


def sms_setting_data(setting):
    user = setting.user
    defaults = default_kinds(user, setting.sms_only)
    phone = user.phone_numbers.order_by("phone_id").first()
    return {
        "enabled": setting.enabled,
        "language": setting.language,
        "languages": languages(),
        "kinds": chosen_kinds(setting),
        "available_kinds": [
            {
                "kind": kind,
                "label": SMS_KINDS[kind].label,
                "default": kind in defaults,
            }
            for kind in kinds_for(user)
        ],
        "default_kinds": defaults,
        "phone_number": phone.mobile_number if phone else None,
        "phone_verified": verified_phone(user) is not None,
    }


class SmsSettingInput(serializers.Serializer):
    enabled = serializers.BooleanField(required=False)
    language = serializers.CharField(max_length=10, required=False)
    kinds = serializers.ListField(
        child=serializers.CharField(max_length=50), required=False, max_length=50
    )

    def validate_language(self, value):
        if value not in languages():
            raise serializers.ValidationError(
                f"Choose one of: {', '.join(languages())}."
            )
        return value

    def validate_kinds(self, value):
        allowed = kinds_for(self.context["user"])
        wrong = [kind for kind in value if kind not in allowed]
        if wrong:
            raise serializers.ValidationError(
                f"Not offered for SMS: {', '.join(wrong)}."
            )
        # Kept in the order the API offers them, without repeats.
        return [kind for kind in allowed if kind in value]


class SmsSettingView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(sms_setting_data(sms_setting(request.user)))

    def put(self, request):
        serializer = SmsSettingInput(data=request.data, context={"user": request.user})
        serializer.is_valid(raise_exception=True)
        setting = sms_setting(request.user)
        for field, value in serializer.validated_data.items():
            setattr(setting, field, value)
        setting.save()
        return Response(sms_setting_data(setting))

    patch = put


def sms_setting_patterns(authentication):
    return [
        path(
            "sms-settings/",
            SmsSettingView.as_view(authentication_classes=[authentication]),
            name="sms_settings",
        )
    ]
