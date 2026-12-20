"""Who may unsend a chat message, and until when (capstone ticket 36).

Only the sender may unsend, within ``MESSAGE_UNSEND_MINUTES`` of sending. An
unsent message stays in the database for Staff and reports; both people in the
conversation see "Message unsent", with no text and no images.
"""

from datetime import timedelta

from django.conf import settings

UNSENT_TEXT = "Message unsent"

NOT_SENDER = "not_sender"
TOO_LATE = "too_late"


def unsend_until(message):
    """The last moment the sender may unsend ``message``; None once unsent."""
    if message.unsent_at is not None:
        return None
    return message.created_at + timedelta(minutes=settings.MESSAGE_UNSEND_MINUTES)


def unsend_refusal(message, user, now):
    """Why ``user`` may not unsend ``message`` at ``now``, or None if they may.

    Unsending a message that is already unsent is allowed again (the request
    is repeated, nothing changes), so a retry after a lost reply succeeds.
    """
    if user is None or message.sender_id != user.pk:
        return NOT_SENDER
    if message.unsent_at is not None:
        return None
    if now > unsend_until(message):
        return TOO_LATE
    return None
