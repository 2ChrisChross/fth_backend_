"""The push endpoints, mounted under each role's API by
push_patterns(authentication) (capstone ticket 35, ADR 0010):

- ``POST /api/<role>/devices/`` ``{"token", "platform"}`` registers the
  phone's FCM registration token (201, or 200 when it was registered);
- ``DELETE /api/<role>/devices/`` ``{"token"}`` (or ``?token=``) removes it,
  on sign-out (204, also when it was not this Account's);
- ``GET``/``PUT``/``PATCH /api/<role>/push-settings/`` ``{"enabled"}``: the
  Account's push switch.
"""

from django.urls import path
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import PushDevice
from .push import forget_device, push_available, push_setting, register_device


class DeviceInput(serializers.Serializer):
    token = serializers.CharField(max_length=1024, trim_whitespace=True)
    platform = serializers.ChoiceField(
        choices=PushDevice.Platform.choices,
        required=False,
        allow_blank=True,
        default="",
    )

    def validate_token(self, value):
        if any(
            character.isspace() or not character.isprintable() for character in value
        ):
            raise serializers.ValidationError("Send the token as the phone gave it.")
        return value


class DeviceTokenInput(serializers.Serializer):
    token = serializers.CharField(max_length=1024, trim_whitespace=True)


def device_data(device):
    return {
        "token": device.token,
        "platform": device.platform,
        "registered_at": device.created_at,
        "last_seen_at": device.last_seen_at,
    }


class DeviceView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = DeviceInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        device, created = register_device(
            request.user,
            serializer.validated_data["token"],
            serializer.validated_data["platform"],
        )
        return Response(
            device_data(device),
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def delete(self, request):
        source = request.data if request.data else request.query_params
        serializer = DeviceTokenInput(data={"token": source.get("token")})
        serializer.is_valid(raise_exception=True)
        forget_device(request.user, serializer.validated_data["token"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class PushSettingInput(serializers.Serializer):
    enabled = serializers.BooleanField()


def push_setting_data(setting):
    return {
        "enabled": setting.enabled,
        "devices": setting.user.push_devices.count(),
        # False while the server has no push provider (ticket 38).
        "push_available": push_available(),
    }


class PushSettingView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(push_setting_data(push_setting(request.user)))

    def put(self, request):
        serializer = PushSettingInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        setting = push_setting(request.user)
        setting.enabled = serializer.validated_data["enabled"]
        setting.save()
        return Response(push_setting_data(setting))

    patch = put


def push_patterns(authentication):
    return [
        path(
            "devices/",
            DeviceView.as_view(authentication_classes=[authentication]),
            name="push_devices",
        ),
        path(
            "push-settings/",
            PushSettingView.as_view(authentication_classes=[authentication]),
            name="push_settings",
        ),
    ]
