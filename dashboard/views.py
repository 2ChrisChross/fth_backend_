from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.dateparse import parse_datetime
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from businesses.models import BulkBuyer
from farmers import r2
from farmers.models import Crop, CropStagePhoto, Farm, FarmerCodeRequest
from farmers.workflows import (
    FarmerWorkflowConflict,
    FarmerWorkflowValidationError,
    issue_farmer_code,
    manually_verify_farmer,
    mark_farmer_code_mailed,
    review_farmer_code_request,
)
from movers.models import Mover, Vehicle
from shared import code_requests, code_vault
from shared.audit import log_staff_audit_change
from shared.models import AccountCodeRequest, AuditLog, ElectronicDocument
from shared.registration import resolve_enum_order_id

from . import code_views
from .audit_entries import describe
from .farmer_views import dashboard_user_delete
from .filters import DashboardFilterForm
from .forms import DashboardAuthenticationForm
from .frame import staff_frame
from .lists import CONDITION_TONES, VEHICLE_CONDITIONS, list_toolbar
from .permissions import (
    dashboard_permission_required,
    has_dashboard_permission,
)
from .services import (
    DASHBOARD_PAGE_SIZE,
    build_dashboard_rows,
    database_ready_for_dashboard,
    farmer_users,
    full_name,
    verified_filter,
)
from .services import dashboard_url as _dashboard_url
from .simulator import simulator_allowed
from .workflows import (
    DashboardWorkflowNotFound,
    DashboardWorkflowValidationError,
    update_dashboard_status,
)

PROFILE_PHOTO_TITLE = f": {r2.PROFILE_PHOTO}"


class DashboardLoginView(LoginView):
    template_name = "dashboard/login.html"
    authentication_form = DashboardAuthenticationForm
    next_page = "dashboard_home"


@require_POST
@login_required(login_url="dashboard_login")
def dashboard_logout(request):
    logout(request)
    return redirect("dashboard_login")


@never_cache
@dashboard_permission_required("farmers.view_farmer_code_requests")
def farmer_code_requests(request):
    """The queue's actions on a Farmer's Code Request. Opening it shows the
    one Code Requests queue, on its Farmers (ticket 15)."""
    from .verification_views import open_unified_queue, return_to_unified_queue

    if request.method != "POST":
        return open_unified_queue(request, "farmers")

    request_id = request.POST.get("request_id")
    action = request.POST.get("action")
    reason = (request.POST.get("reason") or "").strip()
    if action in ("approve", "reject"):
        permission = "farmers.review_farmer_code_requests"
    elif action in ("issue", "mark_mailed"):
        permission = "farmers.issue_farmer_codes"
    else:
        raise PermissionDenied
    if not has_dashboard_permission(request.user, permission):
        raise PermissionDenied
    try:
        if action in ("approve", "reject"):
            code_request = review_farmer_code_request(
                request_id, request.user, action, reason, request=request
            )
            messages.success(request, f"Request {code_request.status}.")
        elif action == "issue":
            code_request, code, expires_at = issue_farmer_code(
                request_id, request.user, request=request
            )
            request.session["issued_farmer_code"] = {
                "request_id": code_request.request_id,
                "code": code,
                "expires_at": expires_at.isoformat(),
            }
            messages.success(request, code_views.issued_message())
        else:
            code_request = mark_farmer_code_mailed(
                request_id, request.user, request=request
            )
            messages.success(request, "Mailing recorded.")
    except FarmerCodeRequest.DoesNotExist:
        messages.error(request, "Code request not found.")
    except FarmerWorkflowValidationError as exc:
        messages.error(request, str(exc))
    except FarmerWorkflowConflict as exc:
        messages.error(request, str(exc))
    if request.GET.get("back") == "detail" and str(request_id).isdigit():
        # Reviewed from the request's own page (ticket 15): stay there.
        return redirect("dashboard_code_request_detail", request_id=request_id)
    return return_to_unified_queue(request) or open_unified_queue(request, "farmers")


@never_cache
@dashboard_permission_required("farmers.view_farmer_applications")
def farmer_code_request_detail(request, request_id):
    code_request = get_object_or_404(
        FarmerCodeRequest.objects.select_related("user", "user__personal_address"),
        request_id=request_id,
    )
    issued_code = None
    if request.method == "POST":
        if request.POST.get("action") == "reissue_code":
            if not has_dashboard_permission(request.user, "farmers.issue_farmer_codes"):
                raise PermissionDenied
            try:
                code_request, code, expires_at = issue_farmer_code(
                    request_id, request.user, request=request, reissue=True
                )
                issued_code = {"code": code, "expires_at": expires_at}
                messages.success(
                    request,
                    "New code generated; the previous code no longer works. "
                    + (
                        "Download its letter and mail it."
                        if code_vault.enabled()
                        else "It is shown only on this page load."
                    ),
                )
            except FarmerWorkflowConflict as exc:
                messages.error(request, str(exc))
            code_request = get_object_or_404(
                FarmerCodeRequest.objects.select_related(
                    "user", "user__personal_address"
                ),
                request_id=request_id,
            )
        else:
            if not has_dashboard_permission(
                request.user, "farmers.manually_verify_farmer"
            ):
                raise PermissionDenied
            try:
                manually_verify_farmer(
                    code_request.user_id,
                    request.user,
                    request.POST.get("reason", ""),
                    request=request,
                )
                messages.success(request, "Farmer manually verified.")
            except FarmerWorkflowValidationError as exc:
                messages.error(request, str(exc))
            except FarmerWorkflowConflict as exc:
                messages.error(request, str(exc))
            return redirect("dashboard_code_request_detail", request_id=request_id)

    phone = code_request.user.phone_numbers.order_by("phone_id").first()
    documents = list(
        code_request.user.electronic_documents.filter(date_time_deleted__isnull=True)
    )
    for document in documents:
        document.view_url = (
            reverse("dashboard_farmer_document", args=[document.doc_id])
            if document.storage_key
            else document.file_url
        )
        document.is_image = bool(
            document.storage_key and (document.content_type or "").startswith("image/")
        )
    profile_photo = next(
        (
            document
            for document in documents
            if (document.doc_title or "").endswith(PROFILE_PHOTO_TITLE)
        ),
        None,
    )
    documents = [document for document in documents if document is not profile_photo]
    can_issue = has_dashboard_permission(request.user, "farmers.issue_farmer_codes")
    queue_code = request.session.get("issued_farmer_code")
    if (
        issued_code is None
        and can_issue
        and queue_code
        and queue_code.get("request_id") == code_request.request_id
    ):
        # Issued from this page through the queue's handler (ticket 15).
        request.session.pop("issued_farmer_code")
        issued_code = {
            "code": queue_code.get("code"),
            "expires_at": parse_datetime(queue_code.get("expires_at") or ""),
        }
    if issued_code is not None:
        issued_code["letter"] = code_views.just_issued_letter(
            code_request, issued_code["code"], issued_code["expires_at"]
        )
    return render(
        request,
        "dashboard/farmer_code_request_detail.html",
        {
            "code_request": code_request,
            "section": "code_requests",
            "frame": staff_frame(request.user, "code_requests"),
            "farmer": code_request.user,
            "phone": phone,
            "profile_photo": profile_photo,
            "documents": documents,
            "audit_events": code_request.admin_events.select_related("staff_user"),
            "issued_code": issued_code,
            "can_reissue_code": has_dashboard_permission(
                request.user, "farmers.issue_farmer_codes"
            )
            and code_request.status in code_requests.REISSUABLE_STATUSES,
            "can_manually_verify": has_dashboard_permission(
                request.user, "farmers.manually_verify_farmer"
            ),
            "can_review": has_dashboard_permission(
                request.user, "farmers.review_farmer_code_requests"
            ),
            "can_issue": can_issue,
            "code_kind": "farmers",
            "code_state": code_views.code_state(code_request, can_issue),
            "codes_kept": code_vault.enabled(),
            "action_url": reverse("dashboard_code_requests") + "?back=detail",
        },
    )


@never_cache
@dashboard_permission_required("farmers.view_farmer_applications")
def farmer_document_view(request, doc_id):
    """Send staff to a short-lived private link for one stored document."""
    role_id = resolve_enum_order_id("role", "Farmer")
    if role_id is None:
        raise Http404
    document = get_object_or_404(
        ElectronicDocument,
        doc_id=doc_id,
        user__role=role_id,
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


@never_cache
@dashboard_permission_required(
    ("farmers.view_farmer_applications", "farmers.manage_dashboard_records")
)
def farmer_photo_view(request, kind, object_id):
    """Send staff to a short-lived private link for a farm, crop or stage photo."""
    if kind == "farm":
        key = get_object_or_404(Farm, farm_id=object_id).photo_storage_key
    elif kind == "crop":
        key = get_object_or_404(Crop, crop_id=object_id).image_storage_key
    elif kind == "stage":
        key = get_object_or_404(
            CropStagePhoto.objects.not_deleted(), photo_id=object_id
        ).storage_key
    else:
        raise Http404
    if not key:
        raise Http404
    try:
        url = r2.presigned_view_url(key)
    except r2.R2NotConfigured:
        return HttpResponse("Photo storage is not configured.", status=503)
    return redirect(url)


@dashboard_permission_required("farmers.view_dashboard_reports")
def dashboard_reports(request):
    if not database_ready_for_dashboard():
        return render(
            request,
            "dashboard/reports.html",
            {
                "section": "reports",
                "frame": staff_frame(request.user, "reports"),
                "cards": [],
                "recent_logs": [],
                "db_error": (
                    "The database tables for this app have not been created yet. "
                    "Run your migrations or connect the correct database."
                ),
            },
        )

    def part(label, count, url, tone):
        return {"label": label, "count": count, "url": url, "tone": tone}

    def verified_parts(queryset, prefix, list_url):
        chips = verified_filter(prefix)
        return [
            part(
                label,
                queryset.filter(chips[key]).count(),
                f"{list_url}?status_filter={key}",
                tone,
            )
            for key, label, tone in (
                ("verified", "Verified", "tone-done"),
                ("pending", "Pending", "tone-wait"),
                ("rejected", "Rejected", "tone-danger"),
            )
        ]

    farmers = farmer_users()
    buyers = BulkBuyer.objects.all()
    movers = Mover.objects.filter(date_time_deleted__isnull=True)
    # The Vehicles the Movers list shows: not removed, of a Mover not removed
    # (dashboard/services.py _mover_rows; code review P3).
    vehicles = Vehicle.objects.filter(
        deleted_at__isnull=True,
        mover__isnull=False,
        mover__date_time_deleted__isnull=True,
    )
    movers_url = reverse("movers:dashboard")
    cards = [
        {
            "key": "farmers",
            "label": "Farmers",
            "total": farmers.count(),
            "url": reverse("farmers:dashboard"),
            "parts": verified_parts(farmers, "", reverse("farmers:dashboard")),
        },
        {
            "key": "businesses",
            "label": "Buyers",
            "total": buyers.count(),
            "url": reverse("businesses:dashboard"),
            "parts": verified_parts(buyers, "user__", reverse("businesses:dashboard")),
        },
        {
            "key": "movers",
            "label": "Movers",
            "total": movers.count(),
            "url": movers_url,
            "parts": verified_parts(movers, "user__", movers_url),
        },
        {
            "key": "vehicles",
            "label": "Vehicles",
            "total": vehicles.count(),
            "url": movers_url,
            "parts": [
                part(
                    label,
                    vehicles.filter(
                        Q(current_health_status=0)
                        | Q(current_health_status__isnull=True)
                        if number == 0
                        else Q(current_health_status=number)
                    ).count(),
                    f"{movers_url}?condition={key}",
                    CONDITION_TONES[number],
                )
                for key, number, label in REPORT_CONDITIONS
            ],
        },
    ]
    if has_dashboard_permission(request.user, "farmers.view_farmer_code_requests"):
        waiting = (
            FarmerCodeRequest.objects.filter(status="pending_review").count()
            + AccountCodeRequest.objects.filter(status="pending_review").count()
        )
        cards.append(
            {
                "key": "code_requests",
                "label": "Code Requests waiting",
                "total": waiting,
                "url": reverse("dashboard_verification_requests")
                + "?status=pending_review",
                "parts": [],
            }
        )
    for card in cards:
        # Only counts that say something: a part of none is left out.
        card["parts"] = [item for item in card["parts"] if item["count"]]

    recent_logs = list(
        AuditLog.objects.select_related("user", "staff_user").order_by(
            "-created_at", "-log_id"
        )[:8]
    )
    return render(
        request,
        "dashboard/reports.html",
        {
            "section": "reports",
            "frame": staff_frame(request.user, "reports"),
            "cards": cards,
            "recent_logs": describe(recent_logs, full_name),
            "can_view_audit_logs": has_dashboard_permission(
                request.user, "farmers.view_dashboard_audit_logs"
            ),
        },
    )


# Reports lists Vehicles by condition, the healthy ones first.
REPORT_CONDITIONS = sorted(VEHICLE_CONDITIONS, key=lambda item: item[1] != 1)

# The Accounts lists and the Audit log (ticket 15): what the toolbar offers.
VERIFIED_CHIPS = (
    ("all", "All"),
    ("pending", "Pending"),
    ("verified", "Verified"),
    ("rejected", "Rejected"),
)
BY_DATE = (("newest", "Newest first"), ("oldest", "Oldest first"))
LISTS = {
    "farmers": {
        "title": "Farmers",
        "search": "Search name, phone or place",
        "chips": VERIFIED_CHIPS,
        "sorts": (("name", "Name A–Z"),) + BY_DATE,
    },
    "businesses": {
        "title": "Buyers",
        "search": "Search Business, Buyer or registration no.",
        "chips": VERIFIED_CHIPS,
        "sorts": (("name", "Business A–Z"), ("buyer", "Buyer A–Z")) + BY_DATE,
    },
    "movers": {
        "title": "Movers",
        "search": "Search Mover, Mover Manager or plate",
        "chips": VERIFIED_CHIPS,
        "sorts": (("name", "Mover A–Z"),) + BY_DATE,
    },
    "audit_logs": {
        "title": "Audit log",
        "search": "Search names, actions or reasons",
        "chips": (),
        "sorts": BY_DATE,
    },
}
# The one sort choice the toolbar sends, as (sort_field, sort_dir).
SORTS = {
    "name": ("last_name", "asc"),
    "buyer": ("owner", "asc"),
    "newest": ("newest", "desc"),
    "oldest": ("oldest", "asc"),
}


def _chosen_sort(request, section):
    """The list's sort as (choice, sort_field, sort_dir). Old links that
    send sort_field and sort_dir still work."""
    choice = request.GET.get("sort")
    if choice not in dict(LISTS[section]["sorts"]):
        choice = None
    if choice is None and request.GET.get("sort_field"):
        sort_dir = request.GET.get("sort_dir")
        if sort_dir not in ("asc", "desc"):
            sort_dir = "desc" if section == "audit_logs" else "asc"
        return "", request.GET["sort_field"], sort_dir
    choice = choice or LISTS[section]["sorts"][0][0]
    sort_field, sort_dir = SORTS[choice]
    if section == "audit_logs":
        sort_field = "newest"
    elif section == "businesses" and choice == "name":
        sort_field = "business_name"
    return choice, sort_field, sort_dir


@staff_member_required(login_url="dashboard_login")
def dashboard_users(request, section_override=None):
    query = (request.GET.get("q") or "").strip()
    status_filter = request.GET.get("status_filter", "all")
    section = (
        section_override
        or (
            request.POST.get("section") or request.GET.get("section") or "reports"
        ).strip()
        or "reports"
    )

    required_permissions = {
        "reports": "farmers.view_dashboard_reports",
        "farmers": (
            "farmers.view_farmer_applications",
            "farmers.manage_dashboard_records",
        ),
        "businesses": "farmers.manage_dashboard_records",
        "movers": "farmers.manage_dashboard_records",
        "audit_logs": "farmers.view_dashboard_audit_logs",
    }
    if not has_dashboard_permission(
        request.user,
        required_permissions.get(section, "farmers.manage_dashboard_records"),
    ):
        raise PermissionDenied

    if section == "reports" and request.method == "GET":
        return dashboard_reports(request)
    if section == "audit_logs" and section_override is None and request.method == "GET":
        return redirect("dashboard_audit_logs")
    if section not in LISTS:
        section = "farmers"

    if request.method == "POST":
        target_id = request.POST.get("target_id")
        stage = request.POST.get("stage")
        if target_id and stage is not None:
            if section != "movers":
                raise PermissionDenied
            try:
                update_dashboard_status(
                    section,
                    target_id,
                    stage,
                    request.user,
                    request,
                )
                messages.success(request, "Vehicle condition saved.")
            except DashboardWorkflowValidationError as exc:
                messages.error(request, str(exc))
            except DashboardWorkflowNotFound as exc:
                messages.error(request, str(exc))

        back = request.POST.get("next", "")
        if back.startswith("/dashboard/") and url_has_allowed_host_and_scheme(
            back, allowed_hosts={request.get_host()}
        ):
            # Changed on a Mover's page (ticket 15): go back there.
            return redirect(back)
        destination = _dashboard_url(section)
        params = request.GET.urlencode()
        return redirect(f"{destination}?{params}" if params else destination)

    sort, sort_field, sort_dir = _chosen_sort(request, section)
    config = LISTS[section]
    context = {
        "rows": [],
        "page_obj": None,
        "query": query,
        "sort_field": sort_field,
        "sort_dir": sort_dir,
        "status_filter": status_filter,
        "section": section,
        "section_title": config["title"],
        "dashboard_url": _dashboard_url(section),
        "frame": staff_frame(request.user, section),
        "can_view_audit_logs": has_dashboard_permission(
            request.user, "farmers.view_dashboard_audit_logs"
        ),
        "local_simulator_enabled": (
            section in ("farmers", "businesses", "movers")
            and simulator_allowed(request)
        ),
    }
    if not database_ready_for_dashboard():
        context["db_error"] = (
            "The database tables for this app have not been created yet. "
            "Run your migrations or connect the project to the correct database."
        )
    else:
        filter_form = DashboardFilterForm(section, request.GET)
        context["filter_form"] = filter_form
        context["toolbar"] = list_toolbar(
            request,
            search_label=config["search"],
            status_param="status_filter",
            status=status_filter if config["chips"] else "",
            status_options=config["chips"],
            sort_options=config["sorts"],
            sort=sort,
            filter_form=filter_form,
        )
        params = request.GET.copy()
        params.pop("page", None)
        context["filter_query"] = params.urlencode()
        if filter_form.is_valid():
            context["rows"], context["page_obj"] = build_dashboard_rows(
                section,
                query,
                sort_field,
                sort_dir,
                status_filter,
                page_number=request.GET.get("page", 1),
                page_size=DASHBOARD_PAGE_SIZE,
                filters=filter_form.cleaned_data,
            )
        else:
            context["filter_error"] = True
    return render(
        request,
        "dashboard/records.html",
        context,
        status=400 if context.get("filter_error") else 200,
    )


@dashboard_permission_required("farmers.view_dashboard_audit_logs")
def dashboard_audit_logs(request):
    return dashboard_users(request, section_override="audit_logs")


@dashboard_permission_required(
    (
        "farmers.view_farmer_applications",
        "farmers.manage_dashboard_records",
    )
)
def farmers_dashboard(request):
    return dashboard_users(request, section_override="farmers")


@dashboard_permission_required("farmers.manage_dashboard_records")
def farmer_delete(request, user_id):
    return dashboard_user_delete(request, user_id)


@dashboard_permission_required("farmers.manage_dashboard_records")
def businesses_dashboard(request):
    return dashboard_users(request, section_override="businesses")


@dashboard_permission_required("farmers.manage_dashboard_records")
def movers_dashboard(request):
    return dashboard_users(request, section_override="movers")
