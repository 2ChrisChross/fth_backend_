"""The SMS port, as the rest of Farm to Home sees it (ADR 0008).

Code outside this module calls ``send_message`` (a catalogue message, in the
reader's SMS language) and never talks to a provider directly, the way
``payments/gateway.py`` stands between Payments and Xendit. The provider is
chosen by ``SMS_PROVIDER``:

- ``fake`` (the default with DEBUG on and under ``manage.py test``):
  ``shared/fake_sms.py``, which sends nothing and records every text;
- empty (the default in production until a provider is chosen, ticket 20):
  SMS is off. Sending is skipped and logged, never an error.

A provider is any object with ``name``, ``send(phone, text) -> provider
message id`` and ``parse_inbound(data) -> InboundSms or None`` (the inbound
webhook's body in the provider's format, ticket 16). The real one (ticket
21) goes in ``get_provider``.

Texts are sent at once: callers inside a transaction send after commit
(notifications already do, through ``shared.notifications.deliver``). Every
text sent is logged in ``SMS_MESSAGES``, with secret values masked. Log
lines name the message id and Account id, never the phone number or text.
"""

import logging
from dataclasses import dataclass

from django.conf import settings

from .models import SmsMessage
from .sms_catalogue import DEFAULT_LANGUAGE, render

logger = logging.getLogger(__name__)

MASK = "****"


class SmsUnavailable(Exception):
    """SMS is off or not configured."""


@dataclass(frozen=True)
class InboundSms:
    """One text the provider received for us (capstone ticket 16)."""

    provider_message_id: str
    phone: str
    text: str


def get_provider():
    """The configured provider, or SmsUnavailable."""
    name = (getattr(settings, "SMS_PROVIDER", "") or "").strip().lower()
    if not name:
        raise SmsUnavailable("SMS is off: no SMS_PROVIDER is set.")
    if name == "fake":
        from .fake_sms import FakeSmsProvider

        return FakeSmsProvider()
    raise SmsUnavailable(f"Unknown SMS provider {name!r}.")


def send_message(
    phone, message_id, language=DEFAULT_LANGUAGE, user=None, secret=(), **values
):
    """Text catalogue message ``message_id`` to ``phone``. Returns the logged
    SmsMessage, or None when SMS is off or the provider failed (logged, never
    raised). Values named in ``secret`` are masked in the log."""
    text = render(message_id, language, **values)
    user_id = getattr(user, "pk", None)
    try:
        provider = get_provider()
    except SmsUnavailable as error:
        logger.info("SMS %s for user %s not sent: %s", message_id, user_id, error)
        return None
    logged = SmsMessage(
        direction=SmsMessage.Direction.OUT,
        user=user,
        phone=phone,
        message_id=message_id,
        text=render(message_id, language, **{**values, **dict.fromkeys(secret, MASK)})
        if secret
        else text,
        provider=provider.name,
    )
    try:
        logged.provider_message_id = provider.send(phone, text) or ""
        logged.status = SmsMessage.Status.SENT
    except Exception:
        logger.exception("SMS %s for user %s failed", message_id, user_id)
        logged.status = SmsMessage.Status.FAILED
    try:
        logged.save()
    except Exception:
        logger.exception("Could not log SMS %s for user %s", message_id, user_id)
    return logged if logged.status == SmsMessage.Status.SENT else None
