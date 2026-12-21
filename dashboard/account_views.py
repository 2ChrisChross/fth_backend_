from urllib.parse import urlsplit

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, connection
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from businesses.models import BulkBuyer
from farmers import r2
from movers.models import Mover, Vehicle
from shared import code_requests, code_vault
from shared.audit import log_staff_audit_change
from shared.code_workflows import (
    AccountWorkflowConflict,
    AccountWorkflowValidationError,
    issue_account_code,
    manually_verify_account,
    mark_account_code_mailed,
    review_account_code_request,
)
from shared.models import (
    AccountCodeRequest,
    AuditLog,
    ElectronicDocument,
    EmailAddress,
)

from . import code_views
from .frame import staff_frame
from .permissions import (
    dashboard_permission_required,
    has_dashboard_permission,
)

KINDS = {
    kind.name: kind.label for kind in (code_requests.BUSINESSES, code_requests.MOVERS)
}
AUDIT_ACTION_LABELS = {
    "CODE_REQUEST_APPROVED": "Request approved",
    "CODE_REQUEST_REJECTED": "Request rejected",
    "CODE_ISSUED": "Code issued",
    "CODE_MAILED": "Mailing recorded",
    "CODE_REVEALED": "Code shown again",
    "CODE_LETTER_DOWNLOADED": "Code letter downloaded",
    "CODE_EXPIRED": "Code expired",
    "ACCOUNT_MANUALLY_VERIFIED": "Account manually verified",
}


def _kind_label(kind):
    from django.http import Http404

    if kind not in KINDS:
        raise Http404
    return KINDS[kind]


def _table_ready():
    try:
        tables = {name.casefold() for name in connection.introspection.table_names()}
        return AccountCodeRequest._meta.db_table.casefold() in tables
    except DatabaseError:
        return False


def _document_link(value):
    value = (value or "").strip()
    if not value or "\\" in value or any(ord(char) < 32 for char in value):
        return ""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ""
    if parsed.scheme.lower() in ("http", "https") and parsed.netloc:
        return value
    return ""


@never_cache
@require_http_methods(["GET", "POST"])
@dashboard_permission_required("farmers.view_farmer_code_requests")
def account_code_requests(request, kind):
    """The queue's actions on a Buyer's or Mover Manager's Code Request.
    Opening it shows the one Code Requests queue, on that kind (ticket 15)."""
    from .verification_views import open_unified_queue, return_to_unified_queue

    _kind_label(kind)
    if request.method != "POST":
        return open_unified_queue(request, kind)
    can_review = has_dashboard_permission(
        request.user, "farmers.review_farmer_code_requests"
    )
    can_issue = has_dashboard_permission(request.user, "farmers.issue_farmer_codes")
    if not _table_ready():
        messages.error(request, "The account code-request table is not available yet.")
        return open_unified_queue(request, kind)

    action = request.POST.get("action")
    if action in ("approve", "reject"):
        allowed = can_review
    elif action in ("issue", "mark_mailed"):
        allowed = can_issue
    else:
        raise PermissionDenied
    if not allowed:
        raise PermissionDenied
    request_id = request.POST.get("request_id", "")
    if not request_id.isdigit():
        messages.error(request, "Code request not found.")
        return return_to_unified_queue(request) or open_unified_queue(request, kind)
    code_request = get_object_or_404(
        AccountCodeRequest, request_id=int(request_id), kind=kind
    )
    try:
        if action in ("approve", "reject"):
            code_request = review_account_code_request(
                code_request.request_id,
                request.user,
                action,
                (request.POST.get("reason") or "").strip(),
                request=request,
            )
            messages.success(request, f"Request {code_request.status}.")
        elif action == "issue":
            code_request, code, expires_at = issue_account_code(
                code_request.request_id, request.user, request=request
            )
            request.session["issued_account_code"] = {
                "kind": kind,
                "request_id": code_request.request_id,
                "code": code,
                "expires_at": expires_at.isoformat(),
            }
            messages.success(request, code_views.issued_message())
        else:
            mark_account_code_mailed(
                code_request.request_id, request.user, request=request
            )
            messages.success(request, "Mailing recorded.")
    except AccountCodeRequest.DoesNotExist:
        messages.error(request, "Code request not found.")
    except (AccountWorkflowValidationError, AccountWorkflowConflict) as exc:
        messages.error(request, str(exc))
    if request.GET.get("back") == "detail":
        # Reviewed from the request's own page (ticket 15): stay there.
        return redirect(
            "dashboard_account_code_request_detail",
            kind=kind,
            request_id=code_request.request_id,
        )
    return return_to_unified_queue(request) or open_unified_queue(request, kind)


@never_cache
@require_http_methods(["GET", "POST"])
@dashboard_permission_required("farmers.view_farmer_code_requests")
def account_code_request_detail(request, kind, request_id):
    label = _kind_label(kind)
    if not (
        has_dashboard_permission(request.user, "farmers.review_farmer_code_requests")
        and has_dashboard_permission(request.user, "farmers.view_farmer_applications")
    ):
        raise PermissionDenied
    code_request = get_object_or_404(
        AccountCodeRequest.objects.select_related("user", "user__personal_address"),
        request_id=request_id,
        kind=kind,
    )
    can_manually_verify = has_dashboard_permission(
        request.user, "farmers.manually_verify_farmer"
    )
    if request.method == "POST":
        if (
            not can_manually_verify
            or request.POST.get("action", "manual_verify") != "manual_verify"
        ):
            raise PermissionDenied
        reason = (request.POST.get("reason") or "").strip()
        try:
            if not reason:
                raise AccountWorkflowValidationError("A reason is required.")
            manually_verify_account(request_id, request.user, reason, request=request)
            messages.success(request, "Account manually verified.")
        except AccountCodeRequest.DoesNotExist:
            messages.error(request, "Code request not found.")
        except (AccountWorkflowValidationError, AccountWorkflowConflict) as exc:
            messages.error(request, str(exc))
        return redirect(
            "dashboard_account_code_request_detail", kind=kind, request_id=request_id
        )

    account = code_request.user
    organization = None
    vehicle = None
    if kind == "businesses":
        organization = (
            BulkBuyer.objects.filter(user=account, date_time_deleted__isnull=True)
            .select_related("address")
            .order_by("business_id")
            .first()
        )
    else:
        organization = (
            Mover.objects.filter(user=account, date_time_deleted__isnull=True)
            .select_related("address")
            .first()
        )
        if organization:
            vehicle = (
                Vehicle.objects.filter(
                    user=account,
                    mover=organization,
                    deleted_at__isnull=True,
                )
                .order_by("vehicle_id")
                .first()
            )
    audit_events = list(
        AuditLog.objects.filter(
            target_table="ACCOUNT_CODE_REQUESTS", target_id=request_id
        )
        .order_by("-created_at", "-log_id")
        .values("created_at", "action_type", "staff_user__username")
    )
    for event in audit_events:
        event["label"] = AUDIT_ACTION_LABELS.get(event["action_type"], "Staff activity")
    documents = code_request.user.electronic_documents.filter(
        date_time_deleted__isnull=True
    )
    for document in documents:
        document.safe_file_url = _document_link(document.file_url)
    can_issue = has_dashboard_permission(request.user, "farmers.issue_farmer_codes")
    issued_code = request.session.get("issued_account_code")
    if (
        can_issue
        and issued_code
        and issued_code.get("kind") == kind
        and issued_code.get("request_id") == code_request.request_id
    ):
        request.session.pop("issued_account_code")
        issued_code = {
            "code": issued_code.get("code"),
            "expires_at": parse_datetime(issued_code.get("expires_at") or ""),
        }
        issued_code["letter"] = code_views.just_issued_letter(
            code_request, issued_code["code"], issued_code["expires_at"]
        )
    else:
        issued_code = None
    return render(
        request,
        "dashboard/account_code_request_detail.html",
        {
            "kind": kind,
            "kind_label": label,
            "section": "code_requests",
            "frame": staff_frame(request.user, "code_requests"),
            "code_request": code_request,
            "account": account,
            "phone": account.phone_numbers.order_by("phone_id").first(),
            "email": (
                EmailAddress.objects.filter(user=account, deleted_at__isnull=True)
                .order_by("email_id")
                .first()
            ),
            "organization": organization,
            "vehicle": vehicle,
            "audit_events": audit_events,
            "can_manually_verify": can_manually_verify,
            "can_review": True,
            "can_issue": can_issue,
            "issued_code": issued_code,
            "code_kind": kind,
            "code_state": code_views.code_state(code_request, can_issue),
            "codes_kept": code_vault.enabled(),
            "documents": documents,
            "action_url": reverse("dashboard_account_code_requests", args=[kind])
            + "?back=detail",
        },
    )


@never_cache
@require_http_methods(["GET"])
@dashboard_permission_required("farmers.view_farmer_code_requests")
def account_document_view(request, kind, request_id, doc_id):
    _kind_label(kind)
    if not (
        has_dashboard_permission(request.user, "farmers.review_farmer_code_requests")
        and has_dashboard_permission(request.user, "farmers.view_farmer_applications")
    ):
        raise PermissionDenied
    code_request = get_object_or_404(
        AccountCodeRequest, request_id=request_id, kind=kind
    )
    document = get_object_or_404(
        ElectronicDocument,
        doc_id=doc_id,
        user=code_request.user,
        storage_key__isnull=False,
        date_time_deleted__isnull=True,
    )
    try:
        url = r2.presigned_view_url(document.storage_key)
    except r2.R2NotConfigured:
        return HttpResponse("Document storage is not configured.", status=503)
    log_staff_audit_change(
        staff_user=request.user,
        user=document.user,
        action_type="DOCUMENT_VIEWED",
        target_table="ELECTRONIC_DOCUMENTS",
        target_id=document.doc_id,
        request=request,
    )
    return redirect(url)
