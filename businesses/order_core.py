"""What every v3 Order module shares (ticket 51): the flow's error, money
and totals, locking an Order, recording an Order Status, notifying about an
Order, and the queries for Orders awaiting Payment and Unpaid blocks (which
the New Commitment gate asks, architecture ticket 02).

It imports none of the Order flow's modules, so ``order_flow`` and the
modules it builds on (``completion``, ``payments.payouts``) all import it at
the top, and the dependencies point one way:
order_core <- completion <- order_flow <- cancellation, problems, ...
"""

from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Q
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


def in_awaiting_status():
    """``order_policy.awaiting_status`` as a query: Picked Up Buyer Pickups
    and Arrived delivered Orders, leaving out soft-deleted Orders."""
    paying = Q()
    for fulfilment in OrderTerms.Fulfilment:
        paying |= Q(fulfilment=fulfilment, status=fulfilment.paid_at)
    return Q(paying, order__deleted_at__isnull=True)


def awaiting_payment():
    """Orders whose Payment is requested and not yet made, with no problem
    waiting for Staff (a reported problem pauses the window until Staff
    settle it, ticket 44). Overdue ones included; soft-deleted ones not."""
    return OrderTerms.objects.filter(
        in_awaiting_status(),
        Q(problem_reported_at__isnull=True) | Q(problem_settled_at__isnull=False),
        payment_requested_at__isnull=False,
    )


def unpaid_blocks():
    """Orders closed as Unpaid whose block on their Buyer Staff haven't
    lifted (decision of 2026-12-17); soft-deleted ones not."""
    return OrderTerms.objects.filter(
        status=OrderTerms.Status.UNPAID,
        unpaid_block_lifted_at__isnull=True,
        order__deleted_at__isnull=True,
    )
