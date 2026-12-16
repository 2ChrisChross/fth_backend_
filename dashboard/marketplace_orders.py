"""Staff view of v3 marketplace Orders.

- Tickets 22 and 44: Orders whose Buyer reported a problem instead of paying
  wait here until Staff settle them (what the Buyer owes, and which Payout
  bears the shortfall) or cancel them.
- Ticket 23: Open Deliveries nobody chose for 48 hours; Movers' Strikes, and
  recording a no-show.
- Ticket 42: Buyers' Strikes.
- Ticket 43: Orders whose Buyer did not pay within 24 hours, to chase or
  close as Unpaid.
- Ticket 46: cancelling any Order before it is Completed, at the Buyer's or
  Farmer's request, with or without a Buyer Strike. It moves no money.
- Ticket 24: Refunds (retry failed ones, refund money that arrived too late)
  and amounts Farmers owe, until ticket 47 removes them.
"""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db.models import Count, F, Max, OuterRef, Subquery
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from businesses.cancellation import Requester, cancel
from businesses.completion import who_carried
from businesses.models import BulkBuyer, BuyerStrike, OrderTerms
from businesses.order_flow import (
    OrderFlowError,
    crop_label,
    full_total,
    payment_total,
    produce_total,
)
from businesses.payment_window import close_unpaid, overdue_orders
from businesses.problems import settle_problem
from farmers import r2
from movers.models import Mover, Strike
from movers.releases import long_unchosen, record_no_show
from payments.models import OwedAmount, Payment, Refund
from payments.refunds import request_refund, retry_refund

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


def open_problems():
    """Orders whose Buyer reported a problem that Staff haven't settled yet."""
    return OrderTerms.objects.filter(
        status__in=(OrderTerms.Status.ARRIVED, OrderTerms.Status.PICKED_UP),
        problem_reported_at__isnull=False,
        problem_settled_at__isnull=True,
    )


def problem_rows():
    terms = open_problems().select_related(
        "order__buyer", "farmer", "crop__crop_type", "listing"
    )
    return [
        {
            "terms": item,
            "crop": crop_label(item),
            "carried_by": who_carried(item),
            "full_total": full_total(item),
            "produce_total": produce_total(item),
            "photo_url": r2.safe_view_url(item.arrival_photo_key)
            if item.arrival_photo_key
            else None,
        }
        for item in terms.order_by("problem_reported_at")
    ]


def pesos(request, field):
    try:
        value = Decimal(request.POST.get(field, "").strip().replace(",", ""))
    except InvalidOperation:
        value = None
    if value is None or not value.is_finite():
        raise OrderFlowError("Enter the amounts in pesos, such as 479.50.")
    return value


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
        if action == "settle" and order_id:
            terms = settle_problem(
                order_id,
                pesos(request, "amount"),
                pesos(request, "farmer_shortfall"),
                request.user,
                note,
                request=request,
            )
            if terms.settled_amount == 0:
                return (
                    f"Order #{order_id} is settled at nothing and completed. No "
                    "Payouts go out."
                )
            return (
                f"Order #{order_id} is settled: the Buyer is asked to pay "
                f"₱{terms.settled_amount} within 24 hours."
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
        if action == "retry_refund":
            refund = retry_refund(int(request.POST.get("refund_id", 0)), request.user)
            if refund is None:
                raise OrderFlowError("Only a failed Refund can be retried.")
            return f"Refund #{refund.pk} is being sent again."
        if action == "refund_payment":
            payment = Payment.objects.filter(
                pk=int(request.POST.get("payment_id", 0)), needs_refund=True
            ).first()
            if payment is None:
                raise OrderFlowError("That Payment has nothing to refund.")
            refund = request_refund(
                payment,
                payment.amount,
                f"Order #{payment.order_id}: paid after it could no longer be paid",
                staff_user=request.user,
            )
            if refund is None:
                raise OrderFlowError("That Payment was already refunded.")
            return f"₱{refund.amount} is being refunded for Order #{payment.order_id}."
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
    refunds = Refund.objects.select_related("payment__payer").order_by("-refund_id")
    owed = (
        OwedAmount.objects.filter(settled__lt=F("amount"))
        .select_related("user")
        .order_by("owed_id")
    )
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
            "refunds_attention": refunds.filter(status=Refund.Status.FAILED),
            "refunds_recent": refunds.exclude(status=Refund.Status.FAILED)[:50],
            "late_payments": Payment.objects.filter(needs_refund=True)
            .select_related("payer")
            .order_by("payment_id"),
            "owed": owed,
            "owed_total": sum((item.remaining for item in owed), Decimal("0")),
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
