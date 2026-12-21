"""Staff view of v3 marketplace Orders.

- Tickets 22 and 44: Orders whose Buyer reported a problem instead of paying
  wait here until Staff settle them (what the Buyer owes, and which Payout
  bears the shortfall) or cancel them.
- Ticket 23: Open Deliveries nobody chose for 48 hours; Movers' Strikes, and
  recording a no-show.
- Ticket 42: Buyers' Strikes. Both parties' Strikes are read through the
  Strike module, ``businesses.strikes`` (architecture ticket 07).
- Ticket 43: Orders whose Buyer did not pay within 24 hours, to chase or
  close as Unpaid. An Unpaid Order keeps its Buyer from proposing until
  Staff with ``businesses.lift_unpaid_block`` lift the block with a note
  (decision of 2026-12-17).
- Ticket 46: cancelling any Order before it is Completed, at the Buyer's or
  Farmer's request, with or without a Buyer Strike. It moves no money.
- Ticket 47: v3 has no refunds and no amounts owed. A Payment that cleared
  on a closed Order is flagged here; Staff sort it out by hand and clear the
  flag with a note.
"""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db.models import F, OuterRef, Subquery
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from businesses import strikes as strike_module
from businesses.cancellation import Requester, cancel
from businesses.completion import who_carried
from businesses.models import BulkBuyer, OrderTerms
from businesses.order_core import (
    OrderFlowError,
    crop_label,
    full_total,
    payment_total,
    produce_total,
)
from businesses.order_flow import in_awaiting_status
from businesses.order_policy import staff_viewer
from businesses.payment_window import close_unpaid, lift_unpaid_block, overdue_orders
from businesses.problems import settle_problem
from farmers import r2
from movers.models import Mover
from movers.releases import long_unchosen, record_no_show
from payments.models import Payment
from payments.service import mark_sorted
from shared.models import User

from .frame import staff_frame
from .people import people
from .permissions import (
    dashboard_permission_required,
    has_dashboard_permission,
)

PERMISSION = "businesses.manage_orders"
# Letting a Buyer whose Order was closed as Unpaid propose again is a trust
# decision, so it needs this as well as PERMISSION.
LIFT_BLOCK_PERMISSION = "businesses.lift_unpaid_block"
REQUESTERS = dict(Requester.CHOICES)


def buyer_strike_rows():
    """Each Buyer with a Strike that counts (not removed after a Strike
    Review): how many, the latest, and their Business."""
    business = (
        BulkBuyer.objects.filter(
            user_id=OuterRef("buyer_id"), date_time_deleted__isnull=True
        )
        .order_by("business_id")
        .values("business_name")[:1]
    )
    rows = list(
        strike_module.struck_people(strike_module.BUYER)
        .annotate(business_name=Subquery(business), username=F("buyer__username"))
        .order_by("-strike_count", "username")
    )
    for row in rows:
        row["buyer_id"] = row.pop("who_id")
        row["buyer__username"] = row.pop("username")
    return rows


def mover_strike_rows():
    """Each Mover with a Strike that counts: the Mover, with ``strike_count``
    and ``last_strike``, most Strikes first."""
    rows = list(strike_module.struck_people(strike_module.MOVER))
    movers = Mover.objects.select_related("user").in_bulk(
        [row["who_id"] for row in rows]
    )
    found = []
    for row in rows:
        mover = movers[row["who_id"]]
        mover.strike_count, mover.last_strike = row["strike_count"], row["last_strike"]
        found.append(mover)
    return sorted(found, key=lambda mover: (-mover.strike_count, mover.mover_name))


def open_problems():
    """Orders whose Buyer reported a Problem that Staff haven't settled yet,
    in the status in which they are asked to pay; soft-deleted ones not."""
    return OrderTerms.objects.filter(
        in_awaiting_status(),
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


# What the Orders list still offers; every other action is on the Order's own
# page, with the Order in view (code review P8).
LIST_ACTIONS = frozenset({"payment_sorted"})


def handle_post(request, page_order_id=None, allowed=None):
    """Do the Staff action the form posted; return what to tell Staff.

    On an Order's own page, ``page_order_id`` is the Order in the URL: the
    action applies to it alone, and a hidden ``order_id`` naming another
    Order is refused. ``allowed`` limits the actions a page takes.
    """
    action = request.POST.get("action")
    note = request.POST.get("note", "").strip()[:255]
    if allowed is not None and action not in allowed:
        raise OrderFlowError(
            "Open the Order to do that: settle, cancel, no-show and Close as "
            "Unpaid are on the Order's own page."
        )
    order_id = order_id_from(request)
    if page_order_id is not None:
        if "order_id" in request.POST and order_id != page_order_id:
            raise OrderFlowError(
                f"This page acts only on its own Order, #{page_order_id}. "
                "Nothing was changed."
            )
        order_id = page_order_id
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
        if action == "lift_block" and order_id:
            may_lift = has_dashboard_permission(request.user, LIFT_BLOCK_PERMISSION)
            if not may_lift:
                raise OrderFlowError("You may not lift a Buyer's Unpaid block.")
            terms = lift_unpaid_block(
                order_id,
                request.user,
                note,
                request=request,
                viewer=staff_viewer(can_lift_block=may_lift),
            )
            return (
                f"{terms.order.buyer.username} can propose new Orders again. "
                f"Order #{order_id} stays Unpaid."
            )
        if action == "no_show" and order_id:
            record_no_show(order_id, request.user, note, request=request)
            return f"No-show Strike recorded; Order #{order_id} is open again."
        if action == "payment_sorted":
            if not note:
                raise OrderFlowError("Say how the Payment was sorted out.")
            payment_id = int(request.POST.get("payment_id", 0))
            if (
                page_order_id is not None
                and not Payment.objects.filter(
                    pk=payment_id, order_id=page_order_id
                ).exists()
            ):
                raise OrderFlowError("That Payment is not this Order's.")
            payment = mark_sorted(payment_id, request.user, note, request=request)
            if payment is None:
                raise OrderFlowError("That Payment has nothing to sort out.")
            return f"Payment #{payment.pk} for Order #{payment.order_id} is sorted out."
    except (OrderFlowError, ValueError) as error:
        raise OrderFlowError(getattr(error, "message", "Invalid request.")) from error
    raise OrderFlowError("Choose an Order and an action.")


def blocked_buyers(buyer_ids):
    """{buyer_id: order_id} of the Unpaid Order that still keeps each Buyer
    from proposing (Staff lift it on that Order's page)."""
    return dict(
        OrderTerms.objects.filter(
            status=OrderTerms.Status.UNPAID,
            unpaid_block_lifted_at__isnull=True,
            order__buyer_id__in=buyer_ids,
        )
        .order_by("order_id")
        .values_list("order__buyer_id", "order_id")
    )


@never_cache
@dashboard_permission_required(PERMISSION)
def marketplace_orders(request):
    if request.method == "POST":
        try:
            messages.success(request, handle_post(request, allowed=LIST_ACTIONS))
        except OrderFlowError as error:
            messages.error(request, error.message)
        return redirect("dashboard_marketplace_orders")
    problems = problem_rows()
    overdue = [
        {"terms": terms, "crop": crop_label(terms), "total": payment_total(terms)}
        for terms in overdue_orders().select_related("order__buyer", "farmer")
    ]
    unchosen = [
        {"terms": terms, "crop": crop_label(terms)}
        for terms in long_unchosen().select_related(
            "order__buyer", "farmer", "crop__crop_type", "listing"
        )
    ]
    flagged = list(
        Payment.objects.filter(needs_attention=True)
        .select_related("payer")
        .order_by("payment_id")
    )
    movers = mover_strike_rows()
    strikes = list(strike_module.recent(strike_module.MOVER))
    buyers = buyer_strike_rows()
    buyer_strikes = list(strike_module.recent(strike_module.BUYER))
    blocks = blocked_buyers([row["buyer_id"] for row in buyers])
    for row in buyers:
        row["blocked_by"] = blocks.get(row["buyer_id"])
    accounts = [row["terms"].order.buyer for row in problems + overdue + unchosen]
    accounts += [row["terms"].farmer for row in problems + overdue + unchosen]
    accounts += [payment.payer for payment in flagged]
    accounts += [mover.user for mover in movers]
    accounts += [strike.mover.user for strike in strikes]
    accounts += [strike.buyer for strike in buyer_strikes]
    buyer_accounts = User.objects.in_bulk([row["buyer_id"] for row in buyers])
    for row in buyers:
        row["buyer"] = buyer_accounts.get(row["buyer_id"])
    accounts += list(buyer_accounts.values())
    return render(
        request,
        "dashboard/marketplace_orders.html",
        {
            "problems": problems,
            "overdue": overdue,
            "unchosen": unchosen,
            "flagged_payments": flagged,
            "movers": movers,
            "strikes": strikes,
            "buyers": buyers,
            "buyer_strikes": buyer_strikes,
            "people": people(request.user, accounts),
            "frame": staff_frame(request.user, "marketplace_orders"),
            "section": "marketplace_orders",
        },
    )
