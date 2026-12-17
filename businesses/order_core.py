"""What every v3 Order module shares (ticket 51): the flow's error, money
and totals, locking an Order, recording an Order Status and notifying about
an Order.

It imports none of the Order flow's modules, so ``order_flow`` and the
modules it builds on (``completion``, ``payments.payouts``) all import it at
the top, and the dependencies point one way:
order_core <- completion <- order_flow <- cancellation, problems, ...
"""

from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from shared.models import Order
from shared.notifications import notify

from .models import OrderStatusChange, OrderTerms

CENT = Decimal("0.01")


class OrderFlowError(Exception):
    """A request the Order's current state does not allow."""

    def __init__(self, message, status_code=409, field=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.field = field


def money(value):
    """A Decimal (or int) rounded half-up to 0.01, like every money field."""
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def produce_total(terms):
    return money(terms.quantity_kg * terms.agreed_price_per_kg)


def record(terms, status, by, role, note=""):
    """Set the Order Status and write it to the Order's history."""
    terms.status = status
    OrderStatusChange.objects.create(
        order_id=terms.order_id,
        status=status,
        changed_by=by,
        changed_by_role=role,
        note=note[:255],
    )
    Order.objects.filter(pk=terms.order_id).update(updated_at=timezone.now())


def crop_label(terms):
    crop = terms.crop
    if crop.crop_type_id and crop.crop_type:
        return crop.crop_type.crop_name or "produce"
    return terms.listing.listing_title or "produce"


def notify_order(user, kind, title, body, terms):
    """Notify a user about a v3 Order."""
    notify(user, kind, title, body, {"order_id": terms.order_id, "version": 3})


def locked_terms(order_id, **filters):
    terms = (
        OrderTerms.objects.select_for_update(of=("self",))
        .select_related("crop__crop_type", "listing", "order__buyer", "farmer")
        .filter(order_id=order_id, **filters)
        .first()
    )
    if terms is None:
        raise OrderFlowError("Order not found.", status_code=404)
    return terms


def full_total(terms):
    """Produce at the Agreed Price plus the Delivery Fee. A Buyer Pickup has
    no Delivery Fee, so it is the produce only."""
    if terms.fulfilment_rules.delivered:
        return produce_total(terms) + terms.delivery_fee
    return produce_total(terms)


def payment_total(terms):
    """What the Buyer pays: the full total, or what Staff settled a reported
    problem at (ticket 44)."""
    if terms.settled_amount is not None:
        return terms.settled_amount
    return full_total(terms)
