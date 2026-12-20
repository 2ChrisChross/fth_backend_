"""Completion (tickets 22, 39-41).

Every v3 Order is paid on receipt (ADR 0005): a delivered Order completes
when the Buyer's Payment clears after it Arrived (ticket 40), and a Buyer
Pickup when it clears after the Farmer marks it Picked Up (ticket 39). On
Completed, the Delivery Fee Payout goes to whoever carried the Order: the
Mover, or the Farmer. Paying is the Buyer's only confirmation: there is no
separate confirm step and nothing completes by itself (ticket 41).

A reported problem pauses the Payment until Staff settle it or cancel the
Order (ticket 44, ``problems.py``). However it completes, each party is
asked to rate the others (capstone ticket 37, ``ratings.py``).
"""

from django.db import transaction
from django.utils import timezone

from movers.models import Delivery
from payments.payouts import schedule_delivery_fee_payout
from shared.notifications import Kind

from .models import OrderStatusChange, OrderTerms
from .order_core import (
    OrderFlowError,
    crop_label,
    locked_terms,
    notify_order,
    payment_total,
    record,
)
from .party_names import OrderNames, cap, possessive
from .ratings import ask_to_rate

Status = OrderTerms.Status
Role = OrderStatusChange.Role
Fulfilment = OrderTerms.Fulfilment


def who_carried(terms):
    """The user who carried the Order and earns its Delivery Fee, or None."""
    if terms.fulfilment == Fulfilment.FARMER_DELIVERS:
        return terms.farmer
    if terms.fulfilment == Fulfilment.MOVER:
        delivery = (
            Delivery.objects.active()
            .select_related("mover__user")
            .filter(order_id=terms.order_id)
            .first()
        )
        return delivery.mover.user if delivery else None
    return None


def farmer_and_carrier(terms, carried_by=None):
    """The Farmer, plus whoever carried the Order if that is someone else
    (a Mover's user). Pass ``carried_by`` if it is already known."""
    if carried_by is None:
        carried_by = who_carried(terms)
    recipients = [terms.farmer]
    if carried_by is not None and carried_by.pk != terms.farmer_id:
        recipients.append(carried_by)
    return recipients


def complete(terms, by, role, note="", paid=True):
    """Make a locked Order Completed and pay whoever carried it, if the Buyer
    paid (ADR 0005: Payouts come only from what the Buyer paid). Call in a
    transaction."""
    record(terms, Status.COMPLETED, by, role, note)
    terms.completed_at = timezone.now()
    terms.save(update_fields=["status", "completed_at"])
    carried_by = who_carried(terms)
    if paid:
        schedule_delivery_fee_payout(terms, carried_by)
    title = f"Order #{terms.order_id} completed"
    names = OrderNames(terms)
    produce = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    notify_order(
        terms.order.buyer,
        Kind.ORDER_COMPLETED,
        title,
        f"Your order of {produce} from {names.farmer} is complete.",
        terms,
    )
    for user in farmer_and_carrier(terms, carried_by):
        source = "" if user.pk == terms.farmer_id else f" from {names.farmer}"
        body = f"{cap(possessive(names.buyer))} order of {produce}{source} is complete."
        notify_order(user, Kind.ORDER_COMPLETED, title, body, terms)
    # Each party rates the others within 7 days (capstone ticket 37).
    ask_to_rate(terms)
    return terms


@transaction.atomic
def collect_buyer_pickup(farmer, order_id):
    """The Buyer collected a Buyer Pickup Order, as the Farmer marks it.

    Paid on receipt (ticket 39, ADR 0005): an Accepted Order becomes Picked
    Up and its Payment is requested; it completes when the Payment clears.
    """
    terms = locked_terms(order_id, farmer=farmer, fulfilment=Fulfilment.BUYER_PICKUP)
    if terms.status != Status.ACCEPTED:
        raise OrderFlowError("Only an Accepted Buyer Pickup can be marked Picked Up.")
    record(terms, Status.PICKED_UP, farmer, Role.FARMER, "Collected by the Buyer")
    terms.picked_up_at = terms.payment_requested_at = timezone.now()
    terms.save(update_fields=["status", "picked_up_at", "payment_requested_at"])
    notify_order(
        terms.order.buyer,
        Kind.ORDER_PAYMENT_REQUESTED,
        f"Pay for Order #{terms.order_id}",
        f"You collected {terms.quantity_kg} kg of {crop_label(terms)} from "
        f"{OrderNames(terms).farmer}. "
        f"Pay ₱{payment_total(terms)} with GCash from your Orders.",
        terms,
    )
    return terms
