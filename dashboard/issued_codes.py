"""Seeing an issued Verification Code again, and its letter (capstone ticket
45, ADR 0011).

A code can be shown again only while it still works: its Code Request is
issued or mailed, it is the Account's current code (same purpose and expiry),
it has not expired, its encrypted copy opens (shared/code_vault.py) and the
copy still matches the code's hash. An expired copy found here is wiped at
once; the daily maintenance sweep wipes the rest.
"""

from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.utils import timezone

from farmers.models import FarmerCodeRequest
from shared import code_vault
from shared.code_letter import CodeLetter
from shared.models import SmsSetting, User

SHOWN_STATUSES = ("code_issued", "mailed")
ROLE_BY_KIND = {"farmers": "farmer", "businesses": "buyer", "movers": "mover_manager"}


def kind_of(code_request):
    if isinstance(code_request, FarmerCodeRequest):
        return "farmers"
    return code_request.kind


def purpose_of(code_request):
    return getattr(code_request, "purpose", None) or "verification"


def _is_current(code_request, user, now):
    return bool(
        user.verification_code_copy
        and code_request.status in SHOWN_STATUSES
        and code_request.code_expires_at
        and user.verification_code_expires_at
        and code_request.code_expires_at == user.verification_code_expires_at
        and user.verification_code_expires_at > now
        and user.verification_code_purpose == purpose_of(code_request)
    )


def still_valid(expires_at):
    return bool(expires_at and expires_at > timezone.now())


def can_show_again(code_request):
    """Whether the request's code can be shown again (no decryption: for
    lists). Uses the request's loaded Account."""
    return _is_current(code_request, code_request.user, timezone.now())


def expired_code_copies():
    """The Accounts still holding a copy of a code that has expired (or has
    no expiry), for the daily sweep to wipe."""
    return User.objects.filter(verification_code_copy__isnull=False).exclude(
        verification_code_expires_at__gt=timezone.now()
    )


def code_for(code_request):
    """The plain code of this request while it works, otherwise None."""
    now = timezone.now()
    user = User.objects.get(pk=code_request.user_id)
    if user.verification_code_copy and (
        not user.verification_code_expires_at
        or user.verification_code_expires_at <= now
    ):
        User.objects.filter(pk=user.pk).update(verification_code_copy=None)
        return None
    if not _is_current(code_request, user, now):
        return None
    code = code_vault.decrypt_code(user.verification_code_copy, user.pk)
    if code is None or not check_password(code, user.verification_code or ""):
        return None
    return code


def full_name(user):
    parts = (user.first_name, user.middle_name, user.last_name)
    return " ".join(part.strip() for part in parts if part and part.strip())


def address_lines(address):
    """The home address the code is mailed to, as envelope lines."""
    if address is None:
        return ()
    town = ", ".join(
        part.strip()
        for part in (address.barangay, address.municipality_city)
        if part and part.strip()
    )
    region = " ".join(
        part.strip()
        for part in (address.province, address.postal_code)
        if part and part.strip()
    )
    country = (address.country or "").strip()
    if country.casefold() == "philippines":
        country = ""
    return tuple(
        line
        for line in ((address.street_address or "").strip(), town, region, country)
        if line
    )


def letter_for(code_request, code, expires_at=None):
    """The letter for this request's code. The code goes to the Account
    holder's home address, as the registration pages promise."""
    user = code_request.user
    kind = kind_of(code_request)
    expires_at = expires_at or code_request.code_expires_at
    return CodeLetter(
        role=ROLE_BY_KIND[kind],
        purpose=purpose_of(code_request),
        sms_only=kind == "farmers"
        and SmsSetting.objects.filter(user_id=user.pk, sms_only=True).exists(),
        name=full_name(user),
        address_lines=address_lines(user.personal_address),
        code=code,
        request_id=code_request.request_id,
        issued_at=code_request.code_issued_at or timezone.now(),
        expires_at=expires_at,
        contact_phone=settings.CODE_LETTER_CONTACT_PHONE,
        contact_email=settings.CODE_LETTER_CONTACT_EMAIL,
        contact_address=settings.CODE_LETTER_CONTACT_ADDRESS,
    )
