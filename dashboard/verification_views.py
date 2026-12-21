from django.core.paginator import Paginator
from django.db.models import CharField, Prefetch, Q, Value
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from farmers.models import FarmerCodeRequest
from shared import code_requests, code_vault
from shared.models import PhoneNumber

from . import code_views
from .account_views import _table_ready
from .filters import DashboardFilterForm, apply_date_filter
from .frame import staff_frame
from .lists import list_toolbar
from .permissions import (
    dashboard_permission_required,
    has_dashboard_permission,
)
from .services import DASHBOARD_PAGE_SIZE, database_ready_for_dashboard

REQUEST_TYPES = {"all", *code_requests.KINDS}
# The status chips, in the order a request moves through them. The queue
# opens on the requests waiting for review, as the menu badge counts them.
STATUS_CHIPS = (
    ("pending_review", "Waiting for review"),
    ("approved", "Code to issue"),
    ("code_issued", "Code to mail"),
    ("mailed", "Mailed"),
    ("completed", "Completed"),
    ("rejected", "Rejected"),
    ("expired", "Expired"),
    ("all", "All"),
)
# Statuses are the same in both Code Request tables (shared/code_requests.py).
STATUSES = FarmerCodeRequest.Status


def _just_issued_letter(issued):
    """The letter offered beside a code just issued (capstone ticket 45)."""
    kind = code_requests.kind_named(issued.get("kind"))
    if kind is None:
        return None
    code_request = (
        kind.requests()
        .select_related("user", "user__personal_address")
        .filter(request_id=issued.get("request_id"))
        .first()
    )
    if code_request is None or not issued.get("code"):
        return None
    return code_views.just_issued_letter(
        code_request, issued["code"], parse_datetime(issued.get("expires_at") or "")
    )


def return_to_unified_queue(request):
    if request.GET.get("queue") != "unified":
        return None
    params = request.GET.copy()
    params.pop("queue", None)
    for key in list(params):
        if key not in {
            "type",
            "status",
            "farmer_id",
            "page",
            "purpose",
            "q",
            "date_from",
            "date_to",
        }:
            params.pop(key)
    url = reverse("dashboard_verification_requests")
    return redirect(f"{url}?{params.urlencode()}" if params else url)


def open_unified_queue(request, kind):
    """The one Code Requests queue, showing one kind of Account and keeping
    the old per-kind lists' filters (ticket 15)."""
    params = request.GET.copy()
    params.pop("queue", None)
    params.pop("back", None)
    params["type"] = kind
    return redirect(
        f"{reverse('dashboard_verification_requests')}?{params.urlencode()}"
    )


@never_cache
@require_GET
@dashboard_permission_required("farmers.view_farmer_code_requests")
def verification_requests(request):
    selected_type = request.GET.get("type") or (
        "farmers" if request.GET.get("farmer_id") else "all"
    )
    selected_status = request.GET.get("status") or "pending_review"
    query = (request.GET.get("q") or "").strip()
    farmer_id = request.GET.get("farmer_id", "").strip()
    filter_form = DashboardFilterForm("verification", request.GET)
    if selected_type != "farmers":
        farmer_id = ""
    can_review = has_dashboard_permission(
        request.user, "farmers.review_farmer_code_requests"
    )
    can_issue = has_dashboard_permission(request.user, "farmers.issue_farmer_codes")
    can_view_applications = has_dashboard_permission(
        request.user, "farmers.view_farmer_applications"
    )
    context = {
        "section": "code_requests",
        "frame": staff_frame(request.user, "code_requests"),
        "selected_type": selected_type,
        "selected_status": selected_status,
        "farmer_id": farmer_id,
        "statuses": STATUSES.choices,
        "can_review": can_review,
        "can_issue": can_issue,
        "can_view_farmer_detail": can_view_applications,
        "can_view_account_detail": can_review and can_view_applications,
        "filter_form": filter_form,
        "toolbar": list_toolbar(
            request,
            search_label="Search name or phone",
            status_param="status",
            status=selected_status,
            status_options=STATUS_CHIPS,
            filter_form=filter_form,
            hidden=("farmer_id",) if farmer_id else (),
        ),
    }
    if not database_ready_for_dashboard() or not _table_ready():
        context["error"] = (
            "Verification request tables are not available. Run migrations."
        )
        return render(request, "dashboard/verification_requests.html", context)
    if selected_type not in REQUEST_TYPES:
        context["error"] = "Select a valid request type."
        return render(
            request, "dashboard/verification_requests.html", context, status=400
        )
    if selected_status != "all" and selected_status not in STATUSES.values:
        context["error"] = "Select a valid status filter."
        return render(
            request, "dashboard/verification_requests.html", context, status=400
        )
    if farmer_id and not farmer_id.isdigit():
        context["error"] = "Select a valid farmer ID."
        return render(
            request, "dashboard/verification_requests.html", context, status=400
        )
    if not filter_form.is_valid():
        context["error"] = "Correct the filter errors below."
        return render(
            request, "dashboard/verification_requests.html", context, status=400
        )

    filters = filter_form.cleaned_data
    match = (
        Q(user__first_name__icontains=query)
        | Q(user__last_name__icontains=query)
        | Q(user__username__icontains=query)
        | Q(user__phone_numbers__mobile_number__icontains=query)
    )
    shown = (
        list(code_requests.KINDS.values())
        if selected_type == "all"
        else [code_requests.kind_named(selected_type)]
    )
    row_sets = []
    for kind in shown:
        requests = apply_date_filter(kind.requests(), "requested_at", filters)
        if filters["purpose"]:
            requests = kind.with_purpose(requests, filters["purpose"])
        if selected_status != "all":
            requests = requests.filter(status=selected_status)
        if farmer_id:
            # Kept only when the queue shows Farmers.
            requests = requests.filter(user_id=int(farmer_id))
        if query:
            requests = requests.filter(
                request_id__in=kind.requests().filter(match).values("pk")
            )
        row_sets.append(
            requests.order_by()
            .annotate(queue_kind=Value(kind.name, output_field=CharField()))
            .values("request_id", "requested_at", "queue_kind")
        )
    rows = row_sets[0].union(*row_sets[1:]) if len(row_sets) > 1 else row_sets[0]
    page_obj = Paginator(
        rows.order_by("requested_at", "queue_kind", "request_id"), DASHBOARD_PAGE_SIZE
    ).get_page(request.GET.get("page"))
    page_rows = list(page_obj.object_list)
    phones = Prefetch(
        "user__phone_numbers", queryset=PhoneNumber.objects.order_by("phone_id")
    )
    ids_by_kind = {}
    for row in page_rows:
        ids_by_kind.setdefault(row["queue_kind"], []).append(row["request_id"])
    loaded = {
        name: code_requests.kind_named(name)
        .requests()
        .select_related("user")
        .prefetch_related(phones)
        .in_bulk(ids)
        for name, ids in ids_by_kind.items()
    }
    items = []
    for row in page_rows:
        kind = row["queue_kind"]
        item = loaded[kind].get(row["request_id"])
        if item is None:
            continue
        item.queue_kind = kind
        item.kind_label = code_requests.kind_named(kind).label
        phone = next(iter(item.user.phone_numbers.all()), None)
        item.phone_number = phone.mobile_number if phone else None
        item.code_state = code_views.code_state(item, can_issue)
        items.append(item)

    farmer_code = request.session.pop("issued_farmer_code", None)
    account_code = request.session.pop("issued_account_code", None)
    issued_codes = []
    if farmer_code:
        issued_codes.append({**farmer_code, "kind": "farmers"})
    if account_code:
        issued_codes.append(account_code)
    issued_codes = [code for code in issued_codes if code] if can_issue else []
    for issued in issued_codes:
        issued["letter"] = _just_issued_letter(issued)
    context.update(
        code_requests=items,
        page_obj=page_obj,
        issued_codes=issued_codes,
        codes_kept=code_vault.enabled(),
    )
    params = request.GET.copy()
    params.pop("page", None)
    context["filter_query"] = params.urlencode()
    params["page"] = str(page_obj.number)
    params["queue"] = "unified"
    context["action_query"] = params.urlencode()
    return render(request, "dashboard/verification_requests.html", context)
