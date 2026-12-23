"""Buyers' and Mover Managers' Code Requests.

Staff's steps (review, issue, mark mailed, verify by hand) run in the one
Code Request workflow, ``shared/code_requests.py`` (architecture ticket 11);
the functions here keep their names for the pages that call them. Redeeming
a code and asking for a new one stay here.
"""

from django.contrib.auth.hashers import check_password
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from shared import code_requests
from shared.code_requests import (
    CodeRequestConflict,
    CodeRequestValidationError,
    mark_contacts_verified,
)
from shared.models import AccountCodeRequest, User
from shared.notifications import notify_verified
from shared.phones import phone_lookup_values
from shared.registration import resolve_enum_order_id
from shared.verification_codes import normalize_code

ROLE_BY_KIND = {
    kind.name: kind.role for kind in (code_requests.BUSINESSES, code_requests.MOVERS)
}

# One family of errors for every Code Request step.
AccountWorkflowValidationError = CodeRequestValidationError
AccountWorkflowConflict = CodeRequestConflict


def _kind(request_id):
    """The kind of the Account Code Request ``request_id``. A missing one is
    reported by the step itself (``AccountCodeRequest.DoesNotExist``), after
    it checks its input, as before."""
    kind = (
        AccountCodeRequest.objects.filter(pk=request_id)
        .values_list("kind", flat=True)
        .first()
    )
    return code_requests.kind_named(kind) or code_requests.BUSINESSES


def review_account_code_request(
    request_id, staff_user, decision, reason="", request=None
):
    return code_requests.review(
        _kind(request_id), request_id, staff_user, decision, reason, request
    )


def issue_account_code(request_id, staff_user, request=None):
    return code_requests.issue(_kind(request_id), request_id, staff_user, request)


def mark_account_code_mailed(request_id, staff_user, request=None):
    return code_requests.mark_mailed(_kind(request_id), request_id, staff_user, request)


def manually_verify_account(request_id, staff_user, reason, request=None):
    return code_requests.verify_by_hand(
        _kind(request_id),
        staff_user,
        reason,
        request_id=request_id,
        request=request,
    )


def verify_account_code(phone_number, code, kind):
    role_id = resolve_enum_order_id("role", ROLE_BY_KIND[kind])
    if not phone_number or not code or role_id is None:
        return False
    hashed_code = normalize_code(code)
    user_ids = (
        User.objects.filter(
            role=role_id,
            phone_numbers__mobile_number__in=phone_lookup_values(phone_number),
        )
        .distinct()
        .order_by("-user_id")
        .values_list("user_id", flat=True)
    )
    for user_id in user_ids:
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user_id)
            requests = AccountCodeRequest.objects.filter(user=user)
            if not requests.exists():
                # Accounts created before the review workflow keep their original
                # code; a deleted Account is never verified (soft deletes 01).
                if user.deleted_at is not None:
                    continue
                if user.verification_code and constant_time_compare(
                    user.verification_code.strip(), code
                ):
                    if user.is_verified != 1:
                        user.is_verified = 1
                        user.save(update_fields=["is_verified"])
                        mark_contacts_verified(user)
                        notify_verified(user)
                    return True
                continue
            code_request = (
                requests.select_for_update()
                .filter(kind=kind, status=AccountCodeRequest.Status.MAILED)
                .order_by("-code_issued_at")
                .first()
            )
            now = timezone.now()
            if (
                user.deleted_at is not None
                or user.is_verified == 1
                or code_request is None
                or not code_request.code_expires_at
                or code_request.code_expires_at <= now
                or user.verification_code_purpose != "verification"
                or not user.verification_code_expires_at
                or user.verification_code_expires_at <= now
                or not check_password(hashed_code, user.verification_code or "")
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
            code_request.status = AccountCodeRequest.Status.COMPLETED
            code_request.save(update_fields=["status"])
            mark_contacts_verified(user)
            notify_verified(user)
            return True
    return False


def request_new_account_code(username, password, kind):
    role_id = resolve_enum_order_id("role", ROLE_BY_KIND[kind])
    if role_id is None:
        return
    with transaction.atomic():
        user = (
            User.objects.select_for_update()
            .filter(username=username, role=role_id, deleted_at__isnull=True)
            .first()
        )
        if (
            user is None
            or user.is_verified == 1
            or not check_password(password, user.password_hash or "")
        ):
            return
        # Accounts whose documents were purged must use v2/reapply/ instead.
        from shared.account_documents import (
            document_set_for,
            documents_need_replacement,
        )

        if documents_need_replacement(document_set_for(kind), user):
            return
        requests = AccountCodeRequest.objects.filter(user=user, kind=kind)
        if not requests.exists():
            return
        active = (
            requests.select_for_update()
            .filter(
                status__in=[
                    AccountCodeRequest.Status.PENDING_REVIEW,
                    AccountCodeRequest.Status.APPROVED,
                    AccountCodeRequest.Status.CODE_ISSUED,
                    AccountCodeRequest.Status.MAILED,
                ]
            )
            .first()
        )
        if active:
            if active.status in (
                AccountCodeRequest.Status.PENDING_REVIEW,
                AccountCodeRequest.Status.APPROVED,
            ) or (active.code_expires_at and active.code_expires_at > timezone.now()):
                return
            active.status = AccountCodeRequest.Status.EXPIRED
            active.save(update_fields=["status"])
            user.verification_code = None
            user.verification_code_purpose = None
            user.verification_code_expires_at = None
            user.save(
                update_fields=[
                    "verification_code",
                    "verification_code_purpose",
                    "verification_code_expires_at",
                ]
            )
        AccountCodeRequest.objects.create(user=user, kind=kind)
