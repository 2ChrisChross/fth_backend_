"""The push port: notifications to phones (capstone ticket 35, ADR 0010).

Code outside this module never talks to a push provider, the way SMS goes
through ``shared/sms.py`` (ADR 0008). ``PushChannel`` is a notification
channel (``NOTIFICATION_CHANNELS``): after the event commits, it pushes the
notification's title and body to every phone the Account registered
(``PushDevice``), unless the Account turned push off (``PushSetting``).

The provider is chosen by ``PUSH_PROVIDER``:

- ``fake`` (the default with DEBUG on and under ``manage.py test``):
  ``shared/fake_push.py``, which sends nothing and records every push;
- ``fcm`` (the production default): Firebase Cloud Messaging
  (``shared/fcm.py``). Until the owner's Firebase credentials are set
  (capstone ticket 38) push is off;
- empty: push is off.

While push is off, nothing is sent, which is logged and never an error. A
provider is any object with ``name`` and ``send(token, title, body, data) ->
provider message id`` that raises ``InvalidToken`` when the token is no
longer valid; the port then removes that device. Log lines name records by
id, never tokens.
"""

import json
import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import PushDevice, PushSetting

logger = logging.getLogger(__name__)

# The most phones one Account keeps; registering another forgets the one
# seen longest ago.
MAX_DEVICES = 10
# FCM keeps these data keys for itself.
RESERVED_KEYS = {"from", "notification", "message_type"}
RESERVED_PREFIXES = ("google", "gcm")
MAX_BODY = 1000


class PushUnavailable(Exception):
    """Push is off or not configured."""


class PushFailed(Exception):
    """The provider could not send this push; the token may still be good."""


class InvalidToken(PushFailed):
    """The provider says this device token is no longer valid."""


def get_provider():
    """The configured provider, or PushUnavailable."""
    name = (getattr(settings, "PUSH_PROVIDER", "") or "").strip().lower()
    if not name:
        raise PushUnavailable("Push is off: no PUSH_PROVIDER is set.")
    if name == "fake":
        from .fake_push import FakePushProvider

        return FakePushProvider()
    if name == "fcm":
        from .fcm import provider_from_settings

        return provider_from_settings()
    raise PushUnavailable(f"Unknown push provider {name!r}.")


def push_available():
    try:
        get_provider()
    except PushUnavailable:
        return False
    return True


def push_setting(user):
    """The Account's PushSetting; unsaved defaults (on) if it has none."""
    return PushSetting.objects.filter(user=user).first() or PushSetting(
        user=user, enabled=True
    )


def register_device(user, token, platform=""):
    """Register ``token`` for ``user``. A token already registered moves to
    this Account (the phone changed hands or someone else signed in on it).
    Returns ``(device, created)``."""
    with transaction.atomic():
        device, created = PushDevice.objects.update_or_create(
            token=token,
            defaults={
                "user": user,
                "platform": platform,
                "last_seen_at": timezone.now(),
            },
        )
        stale = PushDevice.objects.filter(user=user).order_by(
            "-last_seen_at", "-device_id"
        )[MAX_DEVICES:]
        PushDevice.objects.filter(
            pk__in=list(stale.values_list("pk", flat=True))
        ).delete()
    return device, created


def forget_device(user, token):
    """Remove ``token`` from ``user``'s phones, if it is one of them."""
    PushDevice.objects.filter(user=user, token=token).delete()


def push_data(notification):
    """The push's data: every value a string, as FCM requires."""
    data = {}
    for key, value in (notification.data or {}).items():
        key = str(key)
        if key in RESERVED_KEYS or key.lower().startswith(RESERVED_PREFIXES):
            continue
        data[key] = value if isinstance(value, str) else json.dumps(value)
    data["notification_id"] = str(notification.pk)
    data["kind"] = notification.kind
    return data


def push_notification(notification):
    """Push ``notification`` to the Account's phones. Returns how many got it.
    Never raises for a provider failure: it is logged."""
    user = notification.user
    if user.deleted_at is not None or not push_setting(user).enabled:
        return 0
    devices = list(PushDevice.objects.filter(user=user).order_by("device_id"))
    if not devices:
        return 0
    try:
        provider = get_provider()
    except PushUnavailable as error:
        logger.info("Push for notification %s not sent: %s", notification.pk, error)
        return 0
    title = notification.title
    body = (notification.body or "")[:MAX_BODY]
    data = push_data(notification)
    sent = 0
    for device in devices:
        try:
            provider.send(device.token, title, body, data)
            sent += 1
        except InvalidToken:
            logger.info(
                "Push device %s of user %s is no longer valid; removed",
                device.pk,
                user.pk,
            )
            PushDevice.objects.filter(pk=device.pk, token=device.token).delete()
        except Exception:
            logger.exception(
                "Push of notification %s to device %s failed",
                notification.pk,
                device.pk,
            )
    return sent


class PushChannel:
    """Pushes every notification to the Account's registered phones."""

    def send(self, notification, email):
        push_notification(notification)
