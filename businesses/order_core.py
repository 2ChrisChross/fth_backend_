"""What every v3 Order module shares (ticket 51): the flow's error, money
and totals, locking an Order, and the queries
for Orders awaiting Payment and Unpaid blocks (which the New Commitment
gate asks, architecture ticket 02).

It imports none of the Order flow's modules, so ``order_flow`` and the
modules it builds on (``completion``, ``payments.payouts``) all import it at
the top, and the dependencies point one way:
order_core <- completion <- order_flow <- cancellation, problems, ...

Recording an Order Status is the Order lifecycle's alone (``order_flow``,
architecture ticket 03); telling the parties is the Order notices'
(``order_notices``, architecture ticket 06).
"""

from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Q

from .models import OrderTerms

CENT = Decimal("0.01")


class OrderFlowError(Exception):
    """A request the Order's current state does not allow. ``code``, when
    set, is answered beside the message for the app (mobile-app-asks ticket
    04); most refusals have none."""

    def __init__(self, message, status_code=409, field=None, code=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.field = field
        self.code = code


# An idempotency key sent again with other terms (v2 and v3 proposals). The
# mobile app finds "request key" in the words and makes a new key, so they
# stay word for word; the code is beside them (mobile-app-asks ticket 04).
REQUEST_KEY_REUSED_TEXT = "This request key was already used for a different order."
REQUEST_KEY_REUSED = "request_key_reused"


def money(value):
    """A Decimal (or int) rounded half-up to 0.01, like every money field."""
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def produce_total(terms):
    return money(terms.quantity_kg * terms.agreed_price_per_kg)


def crop_label(terms):
    crop = terms.crop
    if crop.crop_type_id and crop.crop_type:
        return crop.crop_type.crop_name or "produce"
    return terms.listing.listing_title or "produce"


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
