"""The fake SMS provider (SMS_PROVIDER=fake), for development and tests.

Nothing leaves the server. Every text "sent" is kept in ``OUTBOX`` (this
process only) so tests can read it, and the SMS port also logs it in
``SMS_MESSAGES`` like any text, which the Fake SMS page shows
(``fake_sms_views``, DEBUG only).
"""

import uuid
from dataclasses import dataclass

NAME = "fake"


@dataclass(frozen=True)
class SentSms:
    phone: str
    text: str
    provider_message_id: str


OUTBOX = []


def clear():
    OUTBOX.clear()


class FakeSmsProvider:
    name = NAME

    def send(self, phone, text):
        message_id = f"fake_{uuid.uuid4().hex[:16]}"
        OUTBOX.append(SentSms(phone, text, message_id))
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
