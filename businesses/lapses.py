"""A Buyer Pickup never collected becomes Lapsed (ticket 45; GLOSSARY.md).

The Buyer has the Pickup Date and the 3 days after it to collect a Buyer
Pickup. A Buyer who switched to Buyer Pickup because no Mover chose the
Delivery (``movers.releases``) has the day of the switch and the 3 days
after it instead, however late the switch came, so it never lapses at once.
If the Farmer hasn't marked it Picked Up by then, the deadlines
command makes it Lapsed: its stock goes back to the Crop, the Buyer gets an
``uncollected_pickup`` Strike, and the Buyer and the Farmer are told
(``order.lapsed``). Nothing has been paid (ADR 0005), so no money moves.

Safe to run twice at once: each Order is locked and re-checked before it
changes, so it lapses, returns its stock and gives its Strike exactly once.
Each lapse is audited as the system's doing (ticket 37).
"""

from datetime import datetime, time, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from shared.notifications import Kind

from .models import BuyerStrike, OrderStatusChange, OrderTerms
from .order_audit import CausedBy, audit_order_ended
from .order_core import OrderFlowError, crop_label, locked_terms, notify_order, record
from .order_flow import release_stock
from .order_policy import COLLECT_WITHIN
from .party_names import OrderNames, cap
from .strike_review import strike_notice
from .strikes import strike_buyer

Status = OrderTerms.Status
# COLLECT_WITHIN, the days after the Pickup Date the Buyer still has to
# collect a Buyer Pickup, is the Order policy's (architecture ticket 01): the
# same constant gives the collect action its collect-by deadline.
NOT_COLLECTED = "Not collected within 3 days after the Pickup Date"
NOT_COLLECTED_SWITCHED = "Not collected within 3 days after switching to Buyer Pickup"


def uncollected(now=None):
    """Accepted Buyer Pickups whose last day to collect has passed: 3 days
    after the Pickup Date, or after the switch to Buyer Pickup if later."""
    last_start = timezone.localdate(now) - COLLECT_WITHIN - timedelta(days=1)
    # A switch made before this moment was on ``last_start`` or earlier.
    switched_before = timezone.make_aware(
        datetime.combine(last_start + timedelta(days=1), time.min)
    )
    return OrderTerms.objects.filter(
        Q(switched_to_pickup_at__isnull=True)
        | Q(switched_to_pickup_at__lt=switched_before),
        status=Status.ACCEPTED,
        fulfilment=OrderTerms.Fulfilment.BUYER_PICKUP,
        pickup_date__lte=last_start,
        order__deleted_at__isnull=True,
    )


def lapse_uncollected_pickups(now=None):
    """Lapse each uncollected Buyer Pickup once. Returns how many lapsed."""
    lapsed = 0
    for order_id in list(uncollected(now).values_list("order_id", flat=True)):
        with transaction.atomic():
            try:
                terms = locked_terms(order_id)
            except OrderFlowError:
                continue
            if not uncollected(now).filter(order_id=order_id).exists():
                continue  # Collected, withdrawn or cancelled since.
            _lapse(terms)
            lapsed += 1
    return lapsed


def _lapse(terms):
    before = terms.status
    switched = terms.switched_to_pickup_at is not None
    reason = NOT_COLLECTED_SWITCHED if switched else NOT_COLLECTED
    since = "switching to Buyer Pickup" if switched else "the Pickup Date"
    release_stock(terms)
    record(terms, Status.LAPSED, None, OrderStatusChange.Role.SYSTEM, reason)
    terms.save(update_fields=["status", "stock_held"])
    strike_buyer(terms, BuyerStrike.Reason.UNCOLLECTED_PICKUP)
    audit_order_ended(
        terms,
        "ORDER_LAPSED",
        before,
        CausedBy.SYSTEM,
        reason=reason,
        strike=True,
    )
    title = f"Order #{terms.order_id} lapsed"
    what = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    names = OrderNames(terms)
    farm = names.farm_name or "the Farm"
    notify_order(
        terms.order.buyer,
        Kind.ORDER_LAPSED,
        title,
        f"You didn't collect the {what} at {farm} within 3 days after {since}, "
        "so the "
        "Order has lapsed and you have a Strike. Nothing was paid, so nothing "
        "is owed." + strike_notice(BuyerStrike.Reason.UNCOLLECTED_PICKUP),
        terms,
    )
    notify_order(
        terms.farmer,
        Kind.ORDER_LAPSED,
        title,
        f"{cap(names.buyer)} didn't collect the {what} within 3 days after "
        f"{since}. The "
        "Order has lapsed and the stock is back on your Crop.",
        terms,
    )
