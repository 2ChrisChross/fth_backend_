"""Staff browse every v3 marketplace Order and open one to see everything
about it: its history, Payments, Payouts, the Mover that chose it and the
arrival photo. The actions on the detail page are the ones on the Marketplace
Orders page (settle a reported Problem, close as Unpaid, cancel, no-show, a
flagged Payment sorted out), applied to this Order, and lifting the block an
Unpaid Order puts on its Buyer."""

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache

from businesses.cancellation import CANCELLABLE, Requester
from businesses.completion import who_carried
from businesses.models import BulkBuyer, BuyerStrike, OrderTerms
from businesses.order_core import (
    OrderFlowError,
    crop_label,
    full_total,
    payment_total,
    produce_total,
)
from businesses.order_flow import awaiting_status, problem_open
from farmers import r2
from movers.models import Delivery, Strike
from payments.models import Payment, Payout

from .frame import staff_frame
from .marketplace_orders import (
    LIFT_BLOCK_PERMISSION,
    PERMISSION,
    handle_post,
    open_problems,
)
from .people import people
from .permissions import (
    dashboard_permission_required,
    has_dashboard_permission,
)
from .templatetags.staff_look import status

PAGE_SIZE = 50
# The badge tone of each Order Status on Staff pages: in progress waits on
# someone (amber), Completed is done (green), Unpaid is red, the rest ended.
STATUS_TONES = {
    "proposed": "wait",
    "accepted": "wait",
    "picked_up": "wait",
    "arrived": "wait",
    "completed": "done",
    "unpaid": "danger",
}


def status_tone(terms):
    return STATUS_TONES.get(terms.status, "ended")


# The status filter's choices as the portals write them ("Picked up").
STATUS_CHOICES = [(value, status(label)) for value, label in OrderTerms.Status.choices]


GROUPS = {
    "active": ("proposed", "accepted", "picked_up", "arrived"),
    "ended": ("declined", "withdrawn", "lapsed", "cancelled", "unpaid"),
}


def filtered_terms(params):
    terms = OrderTerms.objects.select_related(
        "order__buyer", "farmer", "crop__crop_type", "listing"
    ).order_by("-order_id")
    status = params.get("status", "all")
    if status in GROUPS:
        terms = terms.filter(status__in=GROUPS[status])
    elif status in OrderTerms.Status.values:
        terms = terms.filter(status=status)
    fulfilment = params.get("fulfilment", "all")
    if fulfilment in OrderTerms.Fulfilment.values:
        terms = terms.filter(fulfilment=fulfilment)
    if params.get("problem") == "1":
        terms = terms.filter(order_id__in=open_problems().values("order_id"))
    query = params.get("q", "").strip().lstrip("#")
    if query:
        # A person by username or name, the Buyer's Business or a Mover that
        # chose the Order (code review P4).
        match = Q()
        for person in ("order__buyer", "farmer"):
            for field in ("username", "first_name", "last_name"):
                match |= Q(**{f"{person}__{field}__icontains": query})
        businesses = BulkBuyer.objects.filter(business_name__icontains=query)
        movers = Delivery.objects.filter(mover__mover_name__icontains=query)
        match |= Q(order__buyer_id__in=businesses.values("user_id"))
        match |= Q(order_id__in=movers.values("order_id"))
        if query.isdigit():
            match |= Q(order_id=int(query))
        terms = terms.filter(match)
    return terms


@never_cache
@dashboard_permission_required(PERMISSION)
def marketplace_order_list(request):
    page = Paginator(filtered_terms(request.GET), PAGE_SIZE).get_page(
        request.GET.get("page")
    )
    open_problem_ids = set(
        open_problems()
        .filter(order_id__in=[terms.order_id for terms in page])
        .values_list("order_id", flat=True)
    )
    rows = [
        {
            "terms": terms,
            "crop": crop_label(terms),
            "total": payment_total(terms),
            "tone": status_tone(terms),
            "problem": terms.order_id in open_problem_ids,
        }
        for terms in page
    ]
    keep = request.GET.copy()
    keep.pop("page", None)
    return render(
        request,
        "dashboard/marketplace_order_list.html",
        {
            "rows": rows,
            "people": people(
                request.user,
                [row["terms"].order.buyer for row in rows]
                + [row["terms"].farmer for row in rows],
            ),
            "page_obj": page,
            "query_string": keep.urlencode(),
            "statuses": STATUS_CHOICES,
            "fulfilments": OrderTerms.Fulfilment.choices,
            "selected": {
                "status": request.GET.get("status", "all"),
                "fulfilment": request.GET.get("fulfilment", "all"),
                "q": request.GET.get("q", ""),
                "problem": request.GET.get("problem") == "1",
            },
            "frame": staff_frame(request.user, "marketplace_orders"),
            "section": "marketplace_orders",
        },
    )


@never_cache
@dashboard_permission_required(PERMISSION)
def marketplace_order_detail(request, order_id):
    if request.method == "POST":
        try:
            messages.success(request, handle_post(request, page_order_id=order_id))
        except OrderFlowError as error:
            messages.error(request, error.message)
        return redirect("dashboard_marketplace_order_detail", order_id=order_id)
    terms = get_object_or_404(
        OrderTerms.objects.select_related(
            "order__buyer", "farmer", "crop__crop_type", "listing"
        ),
        order_id=order_id,
    )
    deliveries = list(
        Delivery.objects.filter(order_id=order_id).select_related(
            "mover__user", "trip", "chosen_by"
        )
    )
    active_delivery = next((d for d in deliveries if d.released_at is None), None)
    carried_by = who_carried(terms)
    payouts = list(
        Payout.objects.filter(order_id=order_id)
        .select_related("recipient")
        .order_by("payout_id")
    )
    strikes = list(
        Strike.objects.filter(order_id=order_id).select_related(
            "mover__user", "recorded_by"
        )
    )
    history = list(terms.order.status_changes.select_related("changed_by"))
    buyer_strikes = list(
        BuyerStrike.objects.filter(order_id=order_id).select_related("recorded_by")
    )
    accounts = [terms.order.buyer, terms.farmer, carried_by]
    accounts += [payout.recipient for payout in payouts]
    accounts += [delivery.mover.user for delivery in deliveries]
    # Who did what is shown by name too (code review P4).
    accounts += [change.changed_by for change in history]
    accounts += [delivery.chosen_by for delivery in deliveries]
    accounts += [strike.recorded_by for strike in buyer_strikes]
    business = (
        BulkBuyer.objects.filter(
            user_id=terms.order.buyer_id, date_time_deleted__isnull=True
        )
        .order_by("business_id")
        .first()
    )
    return render(
        request,
        "dashboard/marketplace_order_detail.html",
        {
            "terms": terms,
            "crop": crop_label(terms),
            "total": payment_total(terms),
            "full_total": full_total(terms),
            "produce_total": produce_total(terms),
            "carried_by": carried_by,
            "mover": active_delivery.mover if active_delivery else None,
            "business": business,
            "tone": status_tone(terms),
            "people": people(request.user, accounts),
            "history": history,
            "payments": Payment.objects.filter(order_id=order_id).order_by(
                "payment_id"
            ),
            "payouts": payouts,
            "deliveries": deliveries,
            "strikes": strikes,
            "buyer_strikes": buyer_strikes,
            "photo_url": r2.safe_view_url(terms.arrival_photo_key)
            if terms.arrival_photo_key
            else None,
            # Ticket 44: a reported problem waiting for Staff.
            "can_settle": terms.status == awaiting_status(terms)
            and problem_open(terms),
            "can_cancel": terms.status in CANCELLABLE,
            # Ticket 43: an Order unpaid 24 hours after the Payment request.
            "can_close_unpaid": terms.status == awaiting_status(terms)
            and terms.payment_overdue_at is not None
            and not problem_open(terms),
            # An Unpaid Order blocks its Buyer until Staff lift it.
            "can_lift_block": terms.status == OrderTerms.Status.UNPAID
            and terms.unpaid_block_lifted_at is None
            and has_dashboard_permission(request.user, LIFT_BLOCK_PERMISSION),
            "can_no_show": terms.status == OrderTerms.Status.ACCEPTED
            and active_delivery is not None,
            "requesters": Requester.CHOICES,
            "frame": staff_frame(request.user, "marketplace_orders"),
            "section": "marketplace_orders",
        },
    )
