"""The Farmer's Verification Code check (ADR 0001), shared by
``POST /api/farmers/verify-code/`` and the ``VERIFY`` SMS Command (capstone
ticket 19), so both run the same rules.

A code verifies an unverified Account whose phone matches when it is the
Account's current Verification Code, not expired, and its Code Request was
mailed. If Staff asked for more documents, those come first.
"""

from django.contrib.auth.hashers import check_password
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from farmers.models import FarmerCodeRequest
from farmers.workflows import pending_document_requests
from shared.code_workflows import mark_contacts_verified
from shared.models import User
from shared.notifications import notify_verified
from shared.phones import phone_lookup_values

VALID = "valid"
DOCUMENTS_PENDING = "documents_pending"
INVALID = "invalid"


def code_matches(user, code, now):
    return (
        user.verification_code_purpose == FarmerCodeRequest.Purpose.VERIFICATION
        and user.verification_code_expires_at is not None
        and user.verification_code_expires_at > now
        and check_password(code, user.verification_code or "")
    )


def verify_farmer_code(phone_number, code):
    """Verify the Account ``code`` belongs to. ``code`` is already normalized
    (``normalize_code``). Returns ``(outcome, user)``: VALID with the Account
    now Verified, DOCUMENTS_PENDING with the Account, or INVALID and None."""
    users = (
        User.objects.filter(
            phone_numbers__mobile_number__in=phone_lookup_values(phone_number),
            deleted_at__isnull=True,
        )
        .filter(Q(is_verified=0) | Q(is_verified__isnull=True))
        .distinct()
        .order_by("-user_id")
    )
    now = timezone.now()
    for user in users:
        if not code_matches(user, code, now):
            continue
        code_request = (
            FarmerCodeRequest.objects.filter(
                user=user,
                purpose=FarmerCodeRequest.Purpose.VERIFICATION,
                status=FarmerCodeRequest.Status.MAILED,
            )
            .order_by("-code_issued_at")
            .first()
        )
        if code_request is None:
            continue
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user.pk)
            if pending_document_requests(user).exists():
                return DOCUMENTS_PENDING, user
            if user.is_verified == 1 or not check_password(
                code, user.verification_code or ""
            ):
                continue
            user.is_verified = 1
            user.verification_code = None
            user.verification_code_purpose = None
            user.verification_code_expires_at = None
            user.save(
                update_fields=[
                    "is_verified",
                    "verification_code",
                    "verification_code_purpose",
                    "verification_code_expires_at",
                ]
            )
            code_request.status = FarmerCodeRequest.Status.COMPLETED
            code_request.save(update_fields=["status"])
            mark_contacts_verified(user)
            notify_verified(user)
        return VALID, user
    return INVALID, None
