"""The fake push provider (PUSH_PROVIDER=fake), for development and tests.

Nothing leaves the server. Every push "sent" is kept in ``OUTBOX`` (this
process only) so tests can read it. ``forget(token)`` makes the fake answer
like FCM does for a phone that uninstalled the app: the token is no longer
valid, and the push port removes it.
"""

import uuid
from dataclasses import dataclass, field

NAME = "fake"


@dataclass(frozen=True)
class SentPush:
    token: str
    title: str
    body: str
    data: dict = field(default_factory=dict)
    provider_message_id: str = ""


OUTBOX = []
FORGOTTEN = set()


def clear():
    OUTBOX.clear()
    FORGOTTEN.clear()


def forget(token):
    """From now on, pushes to ``token`` fail as no longer valid."""
    FORGOTTEN.add(token)


class FakePushProvider:
    name = NAME

    def send(self, token, title, body, data):
        from .push import InvalidToken

        if token in FORGOTTEN:
            raise InvalidToken("The fake provider forgot this token.")
        message_id = f"fake_{uuid.uuid4().hex[:16]}"
        OUTBOX.append(SentPush(token, title, body, dict(data), message_id))
        return message_id
