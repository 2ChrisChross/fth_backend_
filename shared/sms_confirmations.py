"""Confirmation Codes for SMS Commands that change something (ADR 0007).

``ask`` stores what the command will do and returns a one-time 4-digit code,
which the caller texts to the Account's own phone ("Reply YES 4821 to
confirm"). ``take`` marks it used when ``YES <code>`` comes from the same
phone within 10 minutes, once. Only a digest of the code is stored.

Three wrong codes in a row cancel every open confirmation of the Account, so
guessing is hopeless: a spoofer never sees the code, which goes to the real
phone.
"""

import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import SmsConfirmation

VALID_FOR = timedelta(minutes=10)
WRONG_CODES_ALLOWED = 3


def digest(user_id, code):
    key = settings.SECRET_KEY.encode()
    return hmac.new(key, f"sms-confirm:{user_id}:{code}".encode(), "sha256").hexdigest()


def open_confirmations(user, phone):
    return SmsConfirmation.objects.filter(
        user=user,
        phone=phone,
        used_at__isnull=True,
        cancelled_at__isnull=True,
        expires_at__gt=timezone.now(),
    )


def ask(user, phone, action, params):
    """A new code for ``action`` with ``params`` (JSON); returns the code."""
    taken = set(open_confirmations(user, phone).values_list("code_digest", flat=True))
    while True:
        code = f"{secrets.randbelow(10000):04d}"
        if digest(user.pk, code) not in taken:
            break
    SmsConfirmation.objects.create(
        user=user,
        phone=phone,
        action=action,
        params=params,
        code_digest=digest(user.pk, code),
        expires_at=timezone.now() + VALID_FOR,
    )
    return code


class Outcome:
    CONFIRMED = "confirmed"
    NONE_OPEN = "none_open"
    EXPIRED = "expired"
    WRONG = "wrong"
    CANCELLED = "cancelled"


@transaction.atomic
def take(user, phone, code):
    """The confirmation ``code`` opens, marked used, and the outcome.

    Returns ``(Outcome.CONFIRMED, confirmation)`` or ``(outcome, None)``."""
    now = timezone.now()
    mine = SmsConfirmation.objects.select_for_update().filter(
        user=user, phone=phone, used_at__isnull=True, cancelled_at__isnull=True
    )
    match = mine.filter(code_digest=digest(user.pk, code)).order_by("-pk").first()
    if match is not None and match.expires_at > now:
        match.used_at = now
        match.save(update_fields=["used_at"])
        return Outcome.CONFIRMED, match
    if match is not None:
        return Outcome.EXPIRED, None
    pending = mine.filter(expires_at__gt=now)
    if not pending.exists():
        return Outcome.NONE_OPEN, None
    wrong = max(item.wrong_codes for item in pending) + 1
    if wrong >= WRONG_CODES_ALLOWED:
        pending.update(cancelled_at=now, wrong_codes=wrong)
        return Outcome.CANCELLED, None
    pending.update(wrong_codes=wrong)
    return Outcome.WRONG, None
