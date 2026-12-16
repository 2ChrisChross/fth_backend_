"""A Buyer Pickup never collected becomes Lapsed (ticket 45; GLOSSARY.md).

The Buyer has the Pickup Date and the 3 days after it to collect a Buyer
Pickup. If the Farmer hasn't marked it Picked Up by then, the deadlines
command makes it Lapsed: its stock goes back to the Crop, the Buyer gets an
``uncollected_pickup`` Strike, and the Buyer and the Farmer are told
(``order.lapsed``). Nothing has been paid (ADR 0005), so no money moves.

Safe to run twice at once: each Order is locked and re-checked before it
changes, so it lapses, returns its stock and gives its Strike exactly once.
Each lapse is audited as the system's doing (ticket 37).
"""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from shared.notifications import Kind

from .models import BuyerStrike, OrderStatusChange, OrderTerms
from .order_audit import BY_SYSTEM, audit_order_ended
from .order_flow import (
    OrderFlowError,
    crop_label,
    locked_terms,
    notify_order,
    record,
    release_stock,
)
from .strikes import strike_buyer

Status = OrderTerms.Status
# Days after the Pickup Date the Buyer still has to collect a Buyer Pickup.
COLLECT_WITHIN = timedelta(days=3)
NOT_COLLECTED = "Not collected within 3 days after the Pickup Date"


def uncollected(now=None):
    """Accepted Buyer Pickups whose last day to collect has passed."""
    last_pickup_date = timezone.localdate(now) - COLLECT_WITHIN - timedelta(days=1)
    return OrderTerms.objects.filter(
        status=Status.ACCEPTED,
        fulfilment=OrderTerms.Fulfilment.BUYER_PICKUP,
        pickup_date__lte=last_pickup_date,
        order__deleted_at__isnull=True,
    )


def lapse_uncollected_pickups(now=None):
    """Lapse each uncollected Buyer Pickup once. Returns how many lapsed."""
    lapsed = 0
    for order_id in list(uncollected(now).values_list("order_id", flat=True)):
        with transaction.atomic():
            try:
                terms = locked_terms(
                    order_id,
                    status=Status.ACCEPTED,
                    fulfilment=OrderTerms.Fulfilment.BUYER_PICKUP,
                )
            except OrderFlowError:
                continue  # Collected, withdrawn or cancelled since.
            _lapse(terms)
            lapsed += 1
    return lapsed


def _lapse(terms):
    before = terms.status
    release_stock(terms)
    record(terms, Status.LAPSED, None, OrderStatusChange.Role.SYSTEM, NOT_COLLECTED)
    terms.save(update_fields=["status", "stock_held"])
    strike = strike_buyer(terms, BuyerStrike.Reason.UNCOLLECTED_PICKUP)
    audit_order_ended(
        terms,
        "ORDER_LAPSED",
        before,
        BY_SYSTEM,
        reason=NOT_COLLECTED,
        strike=strike is not None,
    )
    title = f"Order #{terms.order_id} lapsed"
    what = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    notify_order(
        terms.order.buyer,
        Kind.ORDER_LAPSED,
        title,
        f"You didn't collect the {what} within 3 days after the Pickup Date, "
        "so the Order has lapsed and you have a Strike. Nothing was paid, so "
        "nothing is owed.",
        terms,
    )
    notify_order(
        terms.farmer,
        Kind.ORDER_LAPSED,
        title,
        f"The Buyer didn't collect the {what} within 3 days after the Pickup "
        "Date. The Order has lapsed and the stock is back on your Crop.",
        terms,
    )
