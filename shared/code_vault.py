"""The encrypted copy of an issued Verification Code (capstone ticket 45,
ADR 0011).

Codes are redeemed against their hash, as before. So that Staff who issue
codes can see a code again while it still works, a copy is also kept,
encrypted with Fernet under ``settings.CODE_ENCRYPTION_KEY``. The copy names
the Account it belongs to, so it cannot be moved to another one. Without a
valid key nothing is kept and a code is shown only once, as before.

Never log a code, a copy or the key.
"""

import logging

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

logger = logging.getLogger(__name__)


def _fernet():
    key = (getattr(settings, "CODE_ENCRYPTION_KEY", "") or "").strip()
    if not key:
        return None
    try:
        return Fernet(key)
    except ValueError, TypeError:
        logger.warning(
            "CODE_ENCRYPTION_KEY is not a valid Fernet key; codes are shown once."
        )
        return None


def enabled():
    """Whether issued codes are kept to be shown again."""
    return _fernet() is not None


def encrypt_code(code, user_id):
    """The encrypted copy to store, or None when no key is set."""
    fernet = _fernet()
    if fernet is None:
        return None
    return fernet.encrypt(f"{user_id}:{code}".encode()).decode()


def decrypt_code(copy, user_id):
    """The plain code, or None when the copy is missing, was made with
    another key, was changed, or belongs to another Account."""
    fernet = _fernet()
    if fernet is None or not copy:
        return None
    try:
        plain = fernet.decrypt(copy.encode()).decode()
    except InvalidToken, ValueError, TypeError:
        return None
    owner, _, code = plain.partition(":")
    if owner != str(user_id) or not code:
        return None
    return code
