"""A Problem at arrival (ticket 44; reworks ticket 22's report; see
GLOSSARY.md: Problem).

Instead of paying, the Buyer reports a Problem (short, damaged or wrong
produce) while they are asked to pay: an Arrived Order, or a Picked Up Buyer
Pickup, whose Payment is requested and unpaid, even once the 24 hours to pay
have run out (a late-payment Strike already given stays). That pauses the
payment window (``payment_window.py``). A Payment that clears while the
Problem is open completes nothing; it is flagged for Staff
(``payments/service.py``).

Staff settle the Problem on the dashboard: what the Buyer owes, from the
full amount to nothing, and how the shortfall (what the Buyer no longer
pays) is shared between the Farmer's Payout (short or wrong produce) and the
Delivery Fee Payout of whoever carried the Order (damage in transit); either
may bear all of it. The Payment is then requested for that amount with a
fresh 24 hours, and each Payout is paid less its share of the shortfall
(``payments/payouts.py``). Settling a Problem at nothing completes the Order
with no Payment and no Payouts (ADR 0005: Payouts come only from what the
Buyer pays).
"""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from shared.audit import log_staff_audit_change
from shared.models import Order
from shared.notifications import Kind

from .completion import complete, farmer_and_carrier, who_carried
from .models import OrderStatusChange, OrderTerms
from .order_audit import CausedBy
from .order_core import (
    OrderFlowError,
    crop_label,
    full_total,
    locked_terms,
    money,
    notify_order,
    produce_total,
)
from .order_flow import awaiting_status, pay_by, problem_open
from .party_names import OrderNames, cap
from .payment_window import payment_in_progress

Status = OrderTerms.Status
Role = OrderStatusChange.Role
ZERO = Decimal("0.00")
Problem = OrderTerms.Problem
REPORTED = {
    Problem.SHORT: "short",
    Problem.DAMAGED: "damaged",
    Problem.WRONG: "the wrong",
}


@transaction.atomic
def report_problem(buyer, order_id, kind, note):
    """The Buyer reports a problem instead of paying. The Order keeps its
    status and waits for Staff; the Farmer and whoever carried it are told."""
    terms = locked_terms(order_id, order__buyer=buyer)
    if terms.problem_reported_at:
        raise OrderFlowError("A problem was already reported for this Order.")
    if terms.status != awaiting_status(terms) or not terms.payment_requested_at:
        raise OrderFlowError(
            "You can report a problem once you are asked to pay for the Order."
        )
    # Open even once the 24 hours ran out (decision of 2026-12-17): a late
    # Payment Strike already given stays.
    if payment_in_progress(order_id):
        raise OrderFlowError(
            "Your Payment for this Order is in progress. Report a problem only "
            "if it fails."
        )
    terms.problem_kind = kind
    terms.problem_reported_at = timezone.now()
    terms.problem_note = note
    terms.save(update_fields=["problem_kind", "problem_reported_at", "problem_note"])
    title = f"Problem reported on Order #{terms.order_id}"
    body = (
        f"{cap(OrderNames(terms).buyer)} reported {REPORTED[kind]} produce. "
        "Farm to Home Staff will review it and settle what they pay."
    )
    for user in farmer_and_carrier(terms):
        notify_order(user, Kind.ORDER_PROBLEM, title, body, terms)
    return terms


def _check_split(terms, amount, farmer_shortfall):
    """Return (amount, farmer_shortfall, delivery_fee_shortfall), rounded
    half-up to centavos, or raise OrderFlowError unless the two Payouts'
    shares add up to the shortfall."""
    full = full_total(terms)
    produce = produce_total(terms)
    fee = full - produce  # A Buyer Pickup has none.
    amount, farmer_shortfall = money(amount), money(farmer_shortfall)
    if not ZERO <= amount <= full:
        raise OrderFlowError(f"The Buyer owes from ₱0.00 to the full ₱{full}.", 400)
    if not ZERO <= farmer_shortfall <= produce:
        raise OrderFlowError(
            f"The Farmer's Payout can bear from ₱0.00 to ₱{produce}.", 400
        )
    fee_shortfall = full - amount - farmer_shortfall
    if not ZERO <= fee_shortfall <= fee:
        raise OrderFlowError(
            f"The shortfall is ₱{full - amount}: the Farmer's Payout and the "
            f"Delivery Fee Payout (at most ₱{fee}) must bear exactly that "
            "between them.",
            400,
        )
    return amount, farmer_shortfall, fee_shortfall


@transaction.atomic
def settle_problem(
    order_id, amount, farmer_shortfall, staff_user, note="", request=None
):
    """Staff settle a reported Problem: the Buyer owes ``amount``, and the
    Farmer's Payout bears ``farmer_shortfall`` of what they no longer pay;
    the Delivery Fee Payout bears the rest. Audited. Returns the Order."""
    terms = locked_terms(order_id)
    if terms.status != awaiting_status(terms) or not problem_open(terms):
        raise OrderFlowError(
            "Only an Order with a reported problem waiting for Staff can be settled."
        )
    full = full_total(terms)
    amount, farmer_shortfall, fee_shortfall = _check_split(
        terms, amount, farmer_shortfall
    )
    note = (note or "").strip()[:255]
    now = timezone.now()
    log_staff_audit_change(
        staff_user=staff_user,
        user=terms.order.buyer,
        action_type="ORDER_PROBLEM_SETTLED_BY_STAFF",
        target_table="ORDER_TERMS",
        target_id=order_id,
        old_values={
            "total": str(full),
            "problem_kind": terms.problem_kind,
            "problem_note": terms.problem_note,
        },
        new_values={
            "amount": str(amount),
            "farmer_shortfall": str(farmer_shortfall),
            "delivery_fee_shortfall": str(fee_shortfall),
            "caused_by": CausedBy.STAFF,
            "note": note,
        },
        request=request,
    )
    terms.problem_settled_at = now
    terms.settled_amount = amount
    terms.farmer_shortfall = farmer_shortfall
    terms.delivery_fee_shortfall = fee_shortfall
    fields = [
        "problem_settled_at",
        "settled_amount",
        "farmer_shortfall",
        "delivery_fee_shortfall",
    ]
    if amount > 0:
        # A fresh 24 hours to pay the settled amount (ticket 43's window).
        terms.payment_requested_at = now
        terms.payment_reminded_at = terms.payment_overdue_at = None
        fields += ["payment_requested_at", "payment_reminded_at", "payment_overdue_at"]
    terms.save(update_fields=fields)
    Order.objects.filter(pk=order_id).update(total_payment=amount)
    _tell_settled(terms, full)
    if amount == 0:
        complete(
            terms,
            None,
            Role.STAFF,
            note or "Problem settled: the Buyer owes nothing",
            paid=False,
        )
    return terms


def _tell_settled(terms, full):
    """Tell the Buyer what they now pay, and the Farmer and whoever carried
    the Order what their Payout is."""
    title = f"Problem on Order #{terms.order_id} settled"
    produce = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    if terms.settled_amount > 0:
        deadline = timezone.localtime(pay_by(terms))
        to_buyer = (
            f"Farm to Home settled the problem you reported with your {produce}: "
            f"you pay ₱{terms.settled_amount} instead of ₱{full}. Pay with GCash "
            f"from your Orders by {deadline:%Y-%m-%d %H:%M}."
        )
    else:
        to_buyer = (
            f"Farm to Home settled the problem you reported with your {produce}: "
            "you pay nothing, and the Order is completed."
        )
    notify_order(terms.order.buyer, Kind.ORDER_PROBLEM_SETTLED, title, to_buyer, terms)
    lines = {}
    farmer_payout = produce_total(terms) - terms.farmer_shortfall
    lines[terms.farmer] = [
        f"Your Payout for the produce is ₱{farmer_payout} "
        f"(₱{terms.farmer_shortfall} less)"
    ]
    carried_by = who_carried(terms)
    if carried_by is not None and full - produce_total(terms) > 0:
        fee_payout = terms.delivery_fee - terms.delivery_fee_shortfall
        line = (
            f"Your Delivery Fee Payout is ₱{fee_payout} "
            f"(₱{terms.delivery_fee_shortfall} less)"
        )
        if carried_by.pk == terms.farmer_id:
            lines[terms.farmer].append(line.replace("Your", "your", 1))
        else:
            lines[carried_by] = [line]
    buyer = OrderNames(terms).buyer
    for user, parts in lines.items():
        body = (
            f"Farm to Home settled the problem {buyer} reported. "
            f"{' and '.join(parts)}, once they pay."
        )
        if terms.settled_amount == 0:
            body = (
                f"Farm to Home settled the problem {buyer} reported: they pay "
                "nothing, so no Payout is made for this Order."
            )
        notify_order(user, Kind.ORDER_PROBLEM_SETTLED, title, body, terms)
