from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Prefetch, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from businesses.models import BulkBuyer
from farmers import r2
from farmers.models import Crop, CropStagePhoto, Farm, FarmerCodeRequest
from farmers.workflows import (
    REISSUABLE_STATUSES,
    FarmerWorkflowConflict,
    FarmerWorkflowValidationError,
    issue_farmer_code,
    manually_verify_farmer,
    mark_farmer_code_mailed,
    review_farmer_code_request,
)
from movers.models import Vehicle
from shared.audit import log_staff_audit_change
from shared.models import AuditLog, ElectronicDocument, PhoneNumber
from shared.registration import resolve_enum_order_id

from .farmer_views import dashboard_user_delete
from .filters import DashboardFilterForm
from .forms import DashboardAuthenticationForm
from .frame import staff_frame
from .permissions import (
    dashboard_permission_required,
    has_dashboard_permission,
)
from .services import (
    DASHBOARD_PAGE_SIZE,
    build_dashboard_rows,
    database_ready_for_dashboard,
    farmer_users,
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
    if not database_ready_for_dashboard():
        return render(
            request,
            "dashboard/farmer_code_requests.html",
            {
                "code_requests": [],
                "page_obj": None,
                "statuses": FarmerCodeRequest.Status.choices,
                "selected_status": "all",
                "section": "code_requests",
                "frame": staff_frame(request.user, "code_requests"),
                "can_review": has_dashboard_permission(
                    request.user, "farmers.review_farmer_code_requests"
                ),
                "can_issue": has_dashboard_permission(
                    request.user, "farmers.issue_farmer_codes"
                ),
                "db_error": "The farmer code-request table is not available yet.",
            },
        )

    selected_status = request.GET.get("status", "all")
    if (
        selected_status != "all"
        and selected_status not in FarmerCodeRequest.Status.values
    ):
        return render(
            request,
            "dashboard/farmer_code_requests.html",
            {
                "code_requests": [],
                "statuses": FarmerCodeRequest.Status.choices,
                "selected_status": "all",
                "farmer_id": request.GET.get("farmer_id", ""),
                "section": "code_requests",
                "frame": staff_frame(request.user, "code_requests"),
                "error": "Select a valid status filter.",
                "can_review": has_dashboard_permission(
                    request.user, "farmers.review_farmer_code_requests"
                ),
                "can_issue": has_dashboard_permission(
                    request.user, "farmers.issue_farmer_codes"
                ),
            },
        )

    if request.method == "POST":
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
                messages.success(
                    request, "Code issued. Copy and mail it now; it is shown once."
                )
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
        from .verification_views import return_to_unified_queue

        return return_to_unified_queue(request) or redirect("dashboard_code_requests")

    code_requests = (
        FarmerCodeRequest.objects.select_related("user")
        .order_by("requested_at")
        .prefetch_related(
            Prefetch(
                "user__phone_numbers",
                queryset=PhoneNumber.objects.order_by("phone_id"),
            )
        )
    )
    if selected_status != "all":
        code_requests = code_requests.filter(status=selected_status)
    farmer_id = request.GET.get("farmer_id", "").strip()
    if farmer_id:
        if not farmer_id.isdigit():
            messages.error(request, "Enter a valid farmer ID.")
            farmer_id = ""
        else:
            code_requests = code_requests.filter(user_id=int(farmer_id))
    issued_code = request.session.pop("issued_farmer_code", None)
    page_obj = Paginator(code_requests, DASHBOARD_PAGE_SIZE).get_page(
        request.GET.get("page")
    )
    code_requests = list(page_obj.object_list)
    for code_request in code_requests:
        phone = next(iter(code_request.user.phone_numbers.all()), None)
        code_request.phone_number = phone.mobile_number if phone else None

    return render(
        request,
        "dashboard/farmer_code_requests.html",
        {
            "code_requests": code_requests,
            "page_obj": page_obj,
            "statuses": FarmerCodeRequest.Status.choices,
            "selected_status": selected_status,
            "farmer_id": farmer_id,
            "issued_code": issued_code,
            "section": "code_requests",
            "frame": staff_frame(request.user, "code_requests"),
            "can_review": has_dashboard_permission(
                request.user, "farmers.review_farmer_code_requests"
            ),
            "can_issue": has_dashboard_permission(
                request.user, "farmers.issue_farmer_codes"
            ),
        },
    )


@dashboard_permission_required("farmers.view_farmer_applications")
def farmer_code_request_detail(request, request_id):
    code_request = get_object_or_404(
        FarmerCodeRequest.objects.select_related("user"),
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
                    "It is shown only on this page load.",
                )
            except FarmerWorkflowConflict as exc:
                messages.error(request, str(exc))
            code_request = get_object_or_404(
                FarmerCodeRequest.objects.select_related("user"),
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
            and code_request.status in REISSUABLE_STATUSES,
            "can_manually_verify": has_dashboard_permission(
                request.user, "farmers.manually_verify_farmer"
            ),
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
        key = get_object_or_404(CropStagePhoto, photo_id=object_id).storage_key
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
                "summary": {},
                "recent_logs": [],
                "db_error": (
                    "The database tables for this app have not been created yet. "
                    "Run your migrations or connect the correct database."
                ),
            },
        )

    farmers = farmer_users()
    farmers_count = farmers.count()
    movers_count = Vehicle.objects.count()
    bulk_buyers_count = BulkBuyer.objects.count()

    verified_farmers = farmers.filter(is_verified__in=[1, True, "1"]).count()
    # `__in=[0, None]` never matches NULL, so a blank flag is asked for apart.
    pending_farmers = farmers.filter(
        Q(is_verified=0) | Q(is_verified__isnull=True)
    ).count()
    rejected_farmers = farmers.filter(is_verified=2).count()

    approved_bulk_buyers = BulkBuyer.objects.filter(
        user__is_verified__in=[1, True, "1"]
    ).count()
    pending_bulk_buyers = BulkBuyer.objects.filter(
        Q(user__is_verified=0) | Q(user__is_verified__isnull=True)
    ).count()
    rejected_bulk_buyers = BulkBuyer.objects.filter(user__is_verified=2).count()

    healthy_movers = Vehicle.objects.filter(current_health_status=1).count()
    pending_movers = Vehicle.objects.filter(
        Q(current_health_status=0) | Q(current_health_status__isnull=True)
    ).count()
    maintenance_movers = Vehicle.objects.filter(current_health_status=2).count()
    disabled_movers = Vehicle.objects.filter(current_health_status=3).count()

    recent_logs = AuditLog.objects.select_related("user", "staff_user").order_by(
        "-created_at"
    )[:8]
    summary = {
        "farmers": farmers_count,
        "movers": movers_count,
        "bulk_buyers": bulk_buyers_count,
        "verified_farmers": verified_farmers,
        "pending_farmers": pending_farmers,
        "rejected_farmers": rejected_farmers,
        "approved_bulk_buyers": approved_bulk_buyers,
        "pending_bulk_buyers": pending_bulk_buyers,
        "rejected_bulk_buyers": rejected_bulk_buyers,
        "healthy_movers": healthy_movers,
        "pending_movers": pending_movers,
        "maintenance_movers": maintenance_movers,
        "disabled_movers": disabled_movers,
    }

    return render(
        request,
        "dashboard/reports.html",
        {
            "section": "reports",
            "frame": staff_frame(request.user, "reports"),
            "summary": summary,
            "recent_logs": recent_logs,
        },
    )


@staff_member_required(login_url="dashboard_login")
def dashboard_users(request, section_override=None):
    query = (request.GET.get("q") or "").strip()
    sort_field = request.GET.get("sort_field", "last_name")
    sort_dir = request.GET.get("sort_dir")
    status_filter = request.GET.get("status_filter", "all")
    section = (
        section_override
        or (
            request.POST.get("section") or request.GET.get("section") or "reports"
        ).strip()
        or "reports"
    )

    if sort_dir not in ("asc", "desc"):
        sort_dir = "desc" if section == "audit_logs" else "asc"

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
            except DashboardWorkflowValidationError as exc:
                messages.error(request, str(exc))
            except DashboardWorkflowNotFound as exc:
                messages.error(request, str(exc))

        destination = _dashboard_url(section)
        params = request.GET.urlencode()
        return redirect(f"{destination}?{params}" if params else destination)

    section_title = {"businesses": "Bulk Buyers", "movers": "Movers"}.get(
        section, section.replace("_", " ").title()
    )
    context = {
        "rows": [],
        "page_obj": None,
        "query": query,
        "sort_field": sort_field,
        "sort_dir": sort_dir,
        "status_filter": status_filter,
        "section": section,
        "section_title": section_title,
        "dashboard_url": _dashboard_url(section),
        "frame": staff_frame(request.user, section),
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
