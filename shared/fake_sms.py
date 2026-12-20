"""The fake SMS provider (SMS_PROVIDER=fake), for development, tests and the
test server until a real provider is chosen (ADR 0008).

Nothing leaves the server. Every text "sent" is kept twice:

- in ``OUTBOX`` (this process only), so tests can read it;
- in ``FAKE_SMS_TEXTS`` (``FakeSmsText``), in full with any Confirmation
  Code, so the Staff SMS tester (``dashboard/sms_tester.py``, capstone
  ticket 29) can show it from any gunicorn worker or cron process. Rows
  older than ``KEEP_FOR`` are deleted as new ones come.

The SMS port also logs each text in ``SMS_MESSAGES`` like any text, with
codes masked. ``fake_provider_on`` tells the tester and the DEBUG-only Fake
SMS page (``fake_sms_views``) whether they may answer at all.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .sms import SmsUnavailable, get_provider

logger = logging.getLogger(__name__)

NAME = "fake"
KEEP_FOR = timedelta(days=1)


@dataclass(frozen=True)
class SentSms:
    phone: str
    text: str
    provider_message_id: str


OUTBOX = []


def clear():
    OUTBOX.clear()


def fake_provider_on():
    """Whether the configured provider is this fake one. With a real
    provider, or SMS off, the tester and the Fake SMS page answer 404."""
    try:
        provider = get_provider()
    except SmsUnavailable:
        return False
    return isinstance(provider, FakeSmsProvider)


def full_texts(texts):
    """``{sms_id: full text}`` for the logged texts (``SmsMessage``) that this
    fake provider sent and still keeps. Texts received are never looked up,
    so an inbound message id can never show a text sent."""
    from .models import FakeSmsText, SmsMessage

    sent = {
        sms.provider_message_id: sms.pk
        for sms in texts
        if sms.direction == SmsMessage.Direction.OUT
        and sms.provider == NAME
        and sms.provider_message_id
    }
    kept = FakeSmsText.objects.filter(provider_message_id__in=list(sent))
    return {
        sent[message_id]: text
        for message_id, text in kept.values_list("provider_message_id", "text")
    }


def keep(phone, text, message_id):
    from .models import FakeSmsText

    try:
        with transaction.atomic():
            FakeSmsText.objects.filter(
                created_at__lt=timezone.now() - KEEP_FOR
            ).delete()
            FakeSmsText.objects.create(
                provider_message_id=message_id, phone=phone, text=text
            )
    except Exception:
        # The text still counts as sent; the tester shows it masked.
        logger.exception("Could not keep fake SMS %s", message_id)


class FakeSmsProvider:
    name = NAME

    def send(self, phone, text):
        message_id = f"fake_{uuid.uuid4().hex[:16]}"
        OUTBOX.append(SentSms(phone, text, message_id))
        keep(phone, text, message_id)
        return message_id

    def parse_inbound(self, data):
        """``{"message_id": "...", "from": "+639...", "text": "..."}``."""
        from .sms import InboundSms

        if not hasattr(data, "get"):
            return None
        message_id, phone, text = (data.get(k) for k in ("message_id", "from", "text"))
        if not all(isinstance(v, str) for v in (message_id, phone, text)):
            return None
        if not message_id.strip() or not phone.strip():
            return None
        return InboundSms(message_id.strip()[:100], phone.strip()[:32], text)
