"""One Code Request workflow (architecture ticket 11).

A Code Request asks Staff to review an Account and, if approved, mail it a
Verification Code on paper (ADR 0001). Farmers' requests are kept in
``FARMER_CODE_REQUESTS``, Buyers' and Mover Managers' in
``ACCOUNT_CODE_REQUESTS``. Both tables stay; this module runs the same steps
over each of them:

    review -> issue -> mark mailed -> redeemed, or verified by hand by Staff

A **kind** (``FARMERS``, ``BUSINESSES``, ``MOVERS``) is the one interface over
the two tables: which rows are its requests, which role may hold its codes,
what its audit entries record, and what its messages say. The steps take a
kind and a request id; nothing outside this module needs to ask which model a
Code Request is (``kind_of`` answers it here, once).

Issuing stores the code's hash and, when ``CODE_ENCRYPTION_KEY`` is set, an
encrypted copy (``shared/code_vault.py``, ADR 0011), so Staff who issue codes
can see it again and print its letter while it still works: see "Showing an
issued code again" below. Redeeming a code stays with each role's own check
(``farmers/verification.py``, ``shared/code_workflows.verify_account_code``).

Every step raises ``CodeRequestValidationError`` for a bad input and
``CodeRequestConflict`` when the request or Account is not in a state for it;
``farmers.workflows`` and ``shared.code_workflows`` know them by their older
names. A missing request raises its model's ``DoesNotExist``.
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import get_random_string

from farmers.models import FarmerAdminAuditEvent, FarmerCodeRequest
from shared import code_vault
from shared.audit import log_staff_audit_change
from shared.code_letter import CodeLetter
from shared.models import (
    AccountCodeRequest,
    EmailAddress,
    PhoneNumber,
    SmsSetting,
    User,
)
from shared.notifications import notify_review, notify_verified
from shared.registration import resolve_enum_order_id
from shared.verification_codes import CODE_ALPHABET, CODE_LENGTH

# A code stays valid for 14 days (ADR 0001), whoever it was issued to.
CODE_LIFETIME = timedelta(days=14)

VERIFICATION = "verification"
RECOVERY = "recovery"

# Both tables use the same statuses (checked by shared/test_code_requests.py).
PENDING_REVIEW = "pending_review"
APPROVED = "approved"
REJECTED = "rejected"
CODE_ISSUED = "code_issued"
MAILED = "mailed"
COMPLETED = "completed"
EXPIRED = "expired"
# Still on its way: verifying the Account by hand completes these.
OPEN_STATUSES = (PENDING_REVIEW, APPROVED, CODE_ISSUED, MAILED)
# A new code may replace the one already issued.
REISSUABLE_STATUSES = (CODE_ISSUED, MAILED, EXPIRED)
# Its code is out and may still work: it can be shown again.
SHOWN_STATUSES = (CODE_ISSUED, MAILED)


class CodeRequestValidationError(Exception):
    pass


class CodeRequestConflict(Exception):
    pass


class CodeRequestKind:
    """Whose Code Requests these are, and the little that differs between
    the two tables. Subclasses below; use ``FARMERS``, ``BUSINESSES``,
    ``MOVERS`` or ``kind_named``."""

    name = ""  # The word in URLs, sessions and the queue: "farmers", ...
    label = ""  # Staff pages: "Farmer", "Buyer", "Mover Manager".
    role = ""  # The ENUM role an Account must hold.
    letter_role = ""  # shared/code_letter.CodeLetter.role.
    model = None
    target_table = ""
    # Conflict messages, as each kind's pages have always said them.
    not_eligible = "The account is not eligible for this code."
    not_verifiable = "The account is not eligible for verification."
    already_verified = "The account is already verified."
    expired_on_mailing = "The code has expired; request a new code."
    # Whether an Account marked deleted (USERS.deleted_at) is refused a code
    # or verifying by hand, as Buyers' and Mover Managers' always were.
    refuses_deleted_accounts = True
    # Verifying by hand is logged against the Code Request it was done from.
    verified_from_a_request = True

    def __repr__(self):
        return f"<CodeRequestKind {self.name}>"

    def requests(self):
        """This kind's Code Requests."""
        raise NotImplementedError

    def with_purpose(self, queryset, purpose):
        """``queryset`` narrowed to requests for ``purpose``."""
        raise NotImplementedError

    def purpose_of(self, code_request):
        return VERIFICATION

    def snapshot(self, code_request):
        """What the audit log records of a request, before and after."""
        raise NotImplementedError

    def audit_values(self, code_request, reason):
        return self.snapshot(code_request)

    def record(self, action, user, staff_user, code_request=None, reason=""):
        """A kind's own record of a Staff step (Farmers keep one)."""

    def before_code(self, code_request, user):
        """Refuse a code the kind's own rules do not allow yet."""

    def before_verifying(self, user):
        """Refuse verifying by hand what the kind's own rules do not allow."""

    def log_verified_by_hand(
        self, staff_user, user, code_request, before, reason, request
    ):
        raise NotImplementedError

    def sms_only(self, user):
        """Whether the Account verifies by text (the letter says so)."""
        return False


class _FarmerKind(CodeRequestKind):
    name = "farmers"
    label = "Farmer"
    role = "Farmer"
    letter_role = "farmer"
    model = FarmerCodeRequest
    target_table = "FARMER_CODE_REQUESTS"
    not_eligible = "The farmer account is not eligible for this code."
    not_verifiable = "Only farmer accounts can be manually verified."
    already_verified = "The farmer is already verified."
    expired_on_mailing = "The code has expired; issue a new code request."
    # Kept as it was: issuing never looked at deleted_at for a Farmer, and
    # verifying a Farmer by hand finds only undeleted Accounts. (No page
    # marks an Account deleted; a deleted Farmer's rows are removed.)
    refuses_deleted_accounts = False
    # A Farmer is verified by hand from their Account (logged against USERS).
    verified_from_a_request = False

    def requests(self):
        return FarmerCodeRequest.objects.all()

    def with_purpose(self, queryset, purpose):
        return queryset.filter(purpose=purpose)

    def purpose_of(self, code_request):
        return code_request.purpose

    def snapshot(self, code_request):
        return {
            "status": code_request.status,
            "purpose": code_request.purpose,
            "review_reason": code_request.review_reason,
            "code_expires_at": code_request.code_expires_at,
        }

    def audit_values(self, code_request, reason):
        values = self.snapshot(code_request)
        if reason:
            values["reason"] = reason
        return values

    def record(self, action, user, staff_user, code_request=None, reason=""):
        FarmerAdminAuditEvent.objects.create(
            user=user,
            code_request=code_request,
            staff_user=staff_user,
            action=action,
            reason=reason,
        )

    def before_code(self, code_request, user):
        if code_request.purpose == VERIFICATION:
            _ensure_no_pending_document_requests(user)

    def before_verifying(self, user):
        _ensure_no_pending_document_requests(user)

    def log_verified_by_hand(
        self, staff_user, user, code_request, before, reason, request
    ):
        log_staff_audit_change(
            staff_user=staff_user,
            user=user,
            action_type="FARMER_MANUALLY_VERIFIED",
            target_table="USERS",
            target_id=user.user_id,
            old_values={"is_verified": before["is_verified"]},
            new_values={"is_verified": 1, "reason": reason},
            request=request,
        )

    def sms_only(self, user):
        return SmsSetting.objects.filter(user_id=user.pk, sms_only=True).exists()


class _AccountKind(CodeRequestKind):
    """Buyers' and Mover Managers' Code Requests: verification only."""

    model = AccountCodeRequest
    target_table = "ACCOUNT_CODE_REQUESTS"

    def __init__(self, name, label, role, letter_role):
        self.name = name
        self.label = label
        self.role = role
        self.letter_role = letter_role

    def requests(self):
        return AccountCodeRequest.objects.filter(kind=self.name)

    def with_purpose(self, queryset, purpose):
        return queryset if purpose == VERIFICATION else queryset.none()

    def snapshot(self, code_request):
        return {
            "kind": code_request.kind,
            "status": code_request.status,
            "review_reason": code_request.review_reason,
            "code_expires_at": code_request.code_expires_at,
        }

    def log_verified_by_hand(
        self, staff_user, user, code_request, before, reason, request
    ):
        code_request.refresh_from_db()
        log_staff_audit_change(
            staff_user=staff_user,
            user=user,
            action_type="ACCOUNT_MANUALLY_VERIFIED",
            target_table=self.target_table,
            target_id=code_request.pk,
            old_values=before["request"],
            new_values={
                **self.snapshot(code_request),
                "reason": reason,
                "is_verified": 1,
            },
            request=request,
        )


FARMERS = _FarmerKind()
BUSINESSES = _AccountKind("businesses", "Buyer", "Bulk_Buyer", "buyer")
MOVERS = _AccountKind("movers", "Mover Manager", "Mover_Manager", "mover_manager")
KINDS = {kind.name: kind for kind in (FARMERS, BUSINESSES, MOVERS)}


def kind_named(name):
    """The kind called ``name`` ("farmers", "businesses", "movers"), or None."""
    return KINDS.get(name)


def kind_of(code_request):
    """The kind a loaded Code Request belongs to: the one place that asks
    which table a request came from."""
    if isinstance(code_request, FarmerCodeRequest):
        return FARMERS
    return KINDS[code_request.kind]


def purpose_of(code_request):
    return kind_of(code_request).purpose_of(code_request)


def mark_contacts_verified(user):
    """Being Verified covers the whole Account: every phone and email it holds.
    Every verification path calls this, so it also reminds the Account of a
    map pin still to add (capstone ticket 48)."""
    from .map_pins import remind_missing_pins

    PhoneNumber.objects.filter(user=user).update(is_verified=1)
    EmailAddress.objects.filter(user=user).update(is_verified=1)
    remind_missing_pins(user)


def _ensure_no_pending_document_requests(user):
    """A Farmer whose documents Staff asked for answers that first."""
    from farmers.workflows import ensure_no_pending_document_requests

    ensure_no_pending_document_requests(user)


def _holds_role(kind, user):
    role_id = resolve_enum_order_id("role", kind.role)
    if role_id is None or user.role != role_id:
        return False
    return not (kind.refuses_deleted_accounts and user.deleted_at)


def _locked(kind, request_id):
    """The request and its Account, both locked: the Account first, as every
    step locks them, so two steps cannot wait on each other."""
    user_id = kind.requests().values_list("user_id", flat=True).get(pk=request_id)
    user = User.objects.select_for_update().get(pk=user_id)
    code_request = kind.requests().select_for_update().get(pk=request_id)
    code_request.user = user
    return code_request, user


def _audit(kind, code_request, staff_user, action, before, request, reason=""):
    log_staff_audit_change(
        staff_user=staff_user,
        user=code_request.user,
        action_type=action,
        target_table=kind.target_table,
        target_id=code_request.request_id,
        old_values=before,
        new_values=kind.audit_values(code_request, reason),
        request=request,
    )


def review(kind, request_id, staff_user, decision, reason="", request=None):
    """Approve or reject a request waiting for review; a rejection needs a
    reason. The Account is told either way."""
    reason = (reason or "").strip()
    if decision not in ("approve", "reject"):
        raise CodeRequestValidationError("Choose approve or reject.")
    if decision == "reject" and not reason:
        raise CodeRequestValidationError(
            "A reason is required when rejecting a request."
        )
    approved = decision == "approve"
    with transaction.atomic():
        code_request, user = _locked(kind, request_id)
        if code_request.status != PENDING_REVIEW:
            raise CodeRequestConflict("Only pending requests can be reviewed.")
        before = kind.snapshot(code_request)
        code_request.status = APPROVED if approved else REJECTED
        code_request.reviewed_at = timezone.now()
        code_request.reviewed_by = staff_user
        code_request.review_reason = reason
        code_request.save(
            update_fields=["status", "reviewed_at", "reviewed_by", "review_reason"]
        )
        kind.record(
            FarmerAdminAuditEvent.Action.APPROVED
            if approved
            else FarmerAdminAuditEvent.Action.REJECTED,
            user,
            staff_user,
            code_request,
            reason,
        )
        _audit(
            kind,
            code_request,
            staff_user,
            "CODE_REQUEST_APPROVED" if approved else "CODE_REQUEST_REJECTED",
            before,
            request,
            reason,
        )
        notify_review(user, approved, reason, purpose=kind.purpose_of(code_request))
    return code_request


def issue(kind, request_id, staff_user, request=None, reissue=False):
    """Issue the code of an approved request, or with ``reissue`` replace one
    already issued (the old code stops working). Returns ``(code_request,
    code, expires_at)``; the plain code is never stored."""
    with transaction.atomic():
        code_request, user = _locked(kind, request_id)
        if reissue:
            if code_request.status not in REISSUABLE_STATUSES:
                raise CodeRequestConflict(
                    "A new code can only be generated after one was issued."
                )
        elif code_request.status != APPROVED:
            raise CodeRequestConflict("Only approved requests can receive a code.")
        kind.before_code(code_request, user)
        purpose = kind.purpose_of(code_request)
        # Verification is for an unverified Account, recovery for a Verified one.
        needs_verified = purpose == RECOVERY
        if not _holds_role(kind, user) or (user.is_verified == 1) != needs_verified:
            raise CodeRequestConflict(kind.not_eligible)

        before = kind.snapshot(code_request)
        code = get_random_string(CODE_LENGTH, allowed_chars=CODE_ALPHABET)
        issued_at = timezone.now()
        expires_at = issued_at + CODE_LIFETIME
        user.verification_code = make_password(code)
        user.verification_code_copy = code_vault.encrypt_code(code, user.pk)
        user.verification_code_purpose = purpose
        user.verification_code_expires_at = expires_at
        user.save(
            update_fields=[
                "verification_code",
                "verification_code_copy",
                "verification_code_purpose",
                "verification_code_expires_at",
            ]
        )
        code_request.status = CODE_ISSUED
        code_request.code_issued_at = issued_at
        code_request.code_expires_at = expires_at
        code_request.issued_by = staff_user
        code_request.mailed_at = None
        code_request.mailed_by = None
        code_request.save(
            update_fields=[
                "status",
                "code_issued_at",
                "code_expires_at",
                "issued_by",
                "mailed_at",
                "mailed_by",
            ]
        )
        kind.record(
            FarmerAdminAuditEvent.Action.CODE_REISSUED
            if reissue
            else FarmerAdminAuditEvent.Action.CODE_ISSUED,
            user,
            staff_user,
            code_request,
        )
        _audit(
            kind,
            code_request,
            staff_user,
            "CODE_REISSUED" if reissue else "CODE_ISSUED",
            before,
            request,
        )
    return code_request, code, expires_at


def mark_mailed(kind, request_id, staff_user, request=None):
    """Record that an issued code was posted. A code that expired first is
    marked expired instead (and the step refused), so a new Code Request is
    needed."""
    expired = False
    with transaction.atomic():
        code_request, user = _locked(kind, request_id)
        if code_request.status != CODE_ISSUED:
            raise CodeRequestConflict("Only issued codes can be marked as mailed.")
        before = kind.snapshot(code_request)
        if (
            not code_request.code_expires_at
            or code_request.code_expires_at <= timezone.now()
        ):
            code_request.status = EXPIRED
            code_request.save(update_fields=["status"])
            _audit(kind, code_request, staff_user, "CODE_EXPIRED", before, request)
            expired = True
        else:
            code_request.status = MAILED
            code_request.mailed_at = timezone.now()
            code_request.mailed_by = staff_user
            code_request.save(update_fields=["status", "mailed_at", "mailed_by"])
            kind.record(
                FarmerAdminAuditEvent.Action.CODE_MAILED,
                user,
                staff_user,
                code_request,
            )
            _audit(kind, code_request, staff_user, "CODE_MAILED", before, request)
    if expired:
        raise CodeRequestConflict(kind.expired_on_mailing)
    return code_request


def verify_by_hand(
    kind, staff_user, reason, *, user_id=None, request_id=None, request=None
):
    """Staff make an Account Verified without a code, giving a reason. Name
    the Account (``user_id``, which skips deleted Accounts) or one of its
    requests (``request_id``); Buyers and Mover Managers are verified from a
    request, as their audit entry belongs to it. Its open verification
    requests are completed and its current code stops working. Returns the
    Account."""
    if request_id is None and kind.verified_from_a_request:
        raise TypeError(f"Verify {kind.name} by hand from a request_id.")
    reason = (reason or "").strip()
    if not reason:
        raise CodeRequestValidationError(
            "A reason is required for manual verification."
        )
    with transaction.atomic():
        if request_id is not None:
            code_request, user = _locked(kind, request_id)
        else:
            code_request = None
            user = User.objects.select_for_update().get(
                user_id=user_id, deleted_at__isnull=True
            )
        if not _holds_role(kind, user):
            raise CodeRequestConflict(kind.not_verifiable)
        if user.is_verified == 1:
            raise CodeRequestConflict(kind.already_verified)
        kind.before_verifying(user)
        before = {
            "is_verified": user.is_verified,
            "request": kind.snapshot(code_request) if code_request else None,
        }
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
        mark_contacts_verified(user)
        kind.with_purpose(kind.requests(), VERIFICATION).filter(
            user=user, status__in=OPEN_STATUSES
        ).update(
            status=COMPLETED,
            reviewed_at=timezone.now(),
            reviewed_by=staff_user,
            review_reason=reason,
        )
        kind.record(
            FarmerAdminAuditEvent.Action.MANUALLY_VERIFIED,
            user,
            staff_user,
            reason=reason,
        )
        kind.log_verified_by_hand(
            staff_user, user, code_request, before, reason, request
        )
        notify_verified(user)
    return user


# Showing an issued code again (capstone ticket 45, ADR 0011).
#
# A code can be shown again only while it still works: its Code Request is
# issued or mailed, it is the Account's current code (same purpose and
# expiry), it has not expired, its encrypted copy opens (shared/code_vault.py)
# and the copy still matches the code's hash. An expired copy found here is
# wiped at once; the daily maintenance sweep wipes the rest.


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
    return CodeLetter(
        role=kind.letter_role,
        purpose=kind.purpose_of(code_request),
        sms_only=kind.sms_only(user),
        name=full_name(user),
        address_lines=address_lines(user.personal_address),
        code=code,
        request_id=code_request.request_id,
        issued_at=code_request.code_issued_at or timezone.now(),
        expires_at=expires_at or code_request.code_expires_at,
        contact_phone=settings.CODE_LETTER_CONTACT_PHONE,
        contact_email=settings.CODE_LETTER_CONTACT_EMAIL,
        contact_address=settings.CODE_LETTER_CONTACT_ADDRESS,
    )
