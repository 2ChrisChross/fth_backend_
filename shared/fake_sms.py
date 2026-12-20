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
