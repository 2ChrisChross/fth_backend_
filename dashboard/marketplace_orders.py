"""Staff view of v3 marketplace Orders.

- Ticket 22: Orders whose Buyer reported a problem after arrival, instead of
  paying, wait here until Staff settle them: complete or cancel.
- Ticket 23: Open Deliveries nobody chose for 48 hours; Movers' Strikes, and
  recording a no-show.
- Ticket 42: Buyers' Strikes.
- Ticket 43: Orders whose Buyer did not pay within 24 hours, to chase or
  close as Unpaid.
- Ticket 46: cancelling any Order before it is Completed, at the Buyer's or
  Farmer's request, with or without a Buyer Strike. It moves no money.
- Ticket 47: v3 has no refunds and no amounts owed. A Payment that cleared
  on a closed Order is flagged here; Staff sort it out by hand and clear the
  flag with a note.
"""

from django.contrib import messages
from django.db.models import Count, Max, OuterRef, Subquery
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from businesses.cancellation import Requester, cancel
from businesses.completion import staff_complete, who_carried
from businesses.models import BulkBuyer, BuyerStrike, OrderTerms
from businesses.order_flow import OrderFlowError, crop_label, payment_total
from businesses.payment_window import close_unpaid, overdue_orders
from farmers import r2
from movers.models import Mover, Strike
from movers.releases import long_unchosen, record_no_show
from payments.models import Payment
from payments.service import mark_sorted

from .permissions import dashboard_navigation, dashboard_permission_required

PERMISSION = "businesses.manage_orders"
REQUESTERS = dict(Requester.CHOICES)


def buyer_strike_rows():
    """Each Buyer with a Strike: how many, the latest, and their Business."""
    business = (
        BulkBuyer.objects.filter(
            user_id=OuterRef("buyer_id"), date_time_deleted__isnull=True
        )
        .order_by("business_id")
        .values("business_name")[:1]
    )
    return (
        BuyerStrike.objects.values("buyer_id", "buyer__username")
        .annotate(
            strike_count=Count("strike_id"),
            last_strike=Max("created_at"),
            business_name=Subquery(business),
        )
        .order_by("-strike_count", "buyer__username")
    )


def problem_rows():
    terms = (
        OrderTerms.objects.filter(
            status=OrderTerms.Status.ARRIVED, problem_reported_at__isnull=False
        )
        .select_related("order__buyer", "farmer", "crop__crop_type")
        .order_by("problem_reported_at")
    )
    return [
        {
            "terms": item,
            "crop": crop_label(item),
            "carried_by": who_carried(item),
            "photo_url": r2.safe_view_url(item.arrival_photo_key)
            if item.arrival_photo_key
            else None,
        }
        for item in terms
    ]


def order_id_from(request):
    try:
        return int(request.POST.get("order_id", ""))
    except ValueError:
        return None


def handle_post(request):
    action = request.POST.get("action")
    note = request.POST.get("note", "").strip()[:255]
    order_id = order_id_from(request)
    try:
        if action == "complete" and order_id:
            staff_complete(order_id, request.user, note, request=request)
            return (
                f"Order #{order_id} is completed. The Buyer paid nothing, so no "
                "Payouts go out."
            )
        if action == "cancel" and order_id:
            requested_by = request.POST.get("requested_by")
            if requested_by not in REQUESTERS:
                raise OrderFlowError("Choose who asked for the cancellation.")
            if not note:
                raise OrderFlowError("Give a reason for the cancellation.")
            _, strike = cancel(
                order_id,
                requested_by,
                note,
                staff_user=request.user,
                request=request,
                strike=bool(request.POST.get("strike")),
            )
            struck = " The Buyer got a Strike." if strike else ""
            return f"Order #{order_id} is cancelled. No money moves.{struck}"
        if action == "close_unpaid" and order_id:
            close_unpaid(order_id, request.user, note, request=request)
            return f"Order #{order_id} is closed as Unpaid. Nobody is paid."
        if action == "no_show" and order_id:
            record_no_show(order_id, request.user, note, request=request)
            return f"No-show Strike recorded; Order #{order_id} is open again."
        if action == "payment_sorted":
            if not note:
                raise OrderFlowError("Say how the Payment was sorted out.")
            payment_id = int(request.POST.get("payment_id", 0))
            payment = mark_sorted(payment_id, request.user, note, request=request)
            if payment is None:
                raise OrderFlowError("That Payment has nothing to sort out.")
            return f"Payment #{payment.pk} for Order #{payment.order_id} is sorted out."
    except (OrderFlowError, ValueError) as error:
        raise OrderFlowError(getattr(error, "message", "Invalid request.")) from error
    raise OrderFlowError("Choose an Order and an action.")


@never_cache
@dashboard_permission_required(PERMISSION)
def marketplace_orders(request):
    if request.method == "POST":
        try:
            messages.success(request, handle_post(request))
        except OrderFlowError as error:
            messages.error(request, error.message)
        return redirect("dashboard_marketplace_orders")
    unchosen = [
        {"terms": terms, "crop": crop_label(terms)}
        for terms in long_unchosen().select_related("order__buyer", "farmer")
    ]
    return render(
        request,
        "dashboard/marketplace_orders.html",
        {
            "problems": problem_rows(),
            "overdue": [
                {
                    "terms": terms,
                    "crop": crop_label(terms),
                    "total": payment_total(terms),
                }
                for terms in overdue_orders()
            ],
            "requesters": Requester.CHOICES,
            "unchosen": unchosen,
            "flagged_payments": Payment.objects.filter(needs_attention=True)
            .select_related("payer")
            .order_by("payment_id"),
            "movers": Mover.objects.annotate(
                strike_count=Count("strikes"), last_strike=Max("strikes__created_at")
            )
            .filter(strike_count__gt=0)
            .order_by("-strike_count", "mover_name"),
            "strikes": Strike.objects.select_related("mover", "recorded_by")[:50],
            "buyers": buyer_strike_rows(),
            "buyer_strikes": BuyerStrike.objects.select_related("buyer", "recorded_by")[
                :50
            ],
            "sections": dashboard_navigation(request.user),
            "section": "marketplace_orders",
        },
    )
