"""Cancelling a v3 Order before it is Completed (tickets 23, 24, 46 and 47).

Staff cancel an Order at the Buyer's or the Farmer's request. (The Buyer of
an Open Delivery nobody chose by its Pickup Date cancels it themselves in
``movers.releases``, ticket 45.)
Buyers pay on receipt (ADR 0005), and paying completes the Order, so nothing
has been paid for an Order that can still be cancelled: cancelling moves no
money. No refund is made, nothing is recorded against the Farmer's future
Payouts, and whoever already carried the Order earns nothing for it.

- Staff decide whether the cancellation gives the Buyer a Strike.
- Cancelling is refused while the Buyer's Payment is in progress at the
  gateway; it waits until the Payment clears (which completes the Order) or
  fails.
- Stock held for the Order is returned when it is cancelled before pickup. A
  Mover's Delivery is released, and any Trip it was on moves on without it.
- The Buyer, the Farmer and any Mover are told.
"""

from django.db import transaction
from django.utils import timezone

from movers.models import Delivery
from movers.trip_progress import leave_trip
from payments.models import Payment
from shared.audit import log_staff_audit_change
from shared.notifications import Kind

from .models import BuyerStrike, OrderStatusChange, OrderTerms
from .order_flow import OrderFlowError, _notify, crop_label, locked_terms, record
from .order_flow import release_stock as return_stock
from .strikes import strike_buyer

Status = OrderTerms.Status
Role = OrderStatusChange.Role
CANCELLABLE = (Status.PROPOSED, Status.ACCEPTED, Status.PICKED_UP, Status.ARRIVED)
# Before pickup the stock is still the Farmer's to sell again.
BEFORE_PICKUP = (Status.PROPOSED, Status.ACCEPTED)


class Requester:
    FARMER = "farmer"
    BUYER = "buyer"
    CHOICES = (
        (FARMER, "The Farmer asked"),
        (BUYER, "The Buyer asked"),
    )


def check_no_payment_in_progress(order_id):
    """Refuse while the Buyer's Payment is at the gateway: it may still clear,
    which completes the Order, and cancelling must move no money."""
    if Payment.objects.filter(
        order_id=order_id, status=Payment.Status.PENDING
    ).exists():
        raise OrderFlowError(
            "The Buyer's Payment is in progress at the gateway. Cancel once it "
            "has failed; if it clears, the Order is Completed."
        )


def flag_cleared_payments(order_id):
    """Paying completes the Order, so an Order that can still be cancelled
    should have no cleared Payment; only one paid before ticket 41's migration
    can. Should one turn up, cancelling still moves no money: the Payment is
    flagged for Staff to sort out by hand, like one that clears on a closed
    Order (ADR 0005)."""
    Payment.objects.filter(
        order_id=order_id, status=Payment.Status.SUCCEEDED, needs_attention=False
    ).update(needs_attention=True)


def release_delivery(terms):
    """Free the Mover's Delivery; returns the Mover's user, or None."""
    delivery = (
        Delivery.objects.select_for_update(of=("self",))
        .select_related("mover__user")
        .filter(order_id=terms.order_id, released_at__isnull=True)
        .first()
    )
    if delivery is None:
        return None
    leave_trip(delivery)
    delivery.released_at = timezone.now()
    delivery.save(update_fields=["released_at"])
    return delivery.mover.user


@transaction.atomic
def cancel(
    order_id,
    requested_by,
    note,
    by=None,
    role=Role.STAFF,
    staff_user=None,
    request=None,
    strike=False,
    **filters,
):
    """Cancel an Order that is not yet Completed. Moves no money. With
    ``strike``, the Buyer gets a Strike recorded by ``staff_user``. Returns
    (terms, the Buyer's Strike or None)."""
    terms = locked_terms(order_id, **filters)
    if terms.status not in CANCELLABLE:
        raise OrderFlowError("Only an Order not yet Completed can be cancelled.")
    check_no_payment_in_progress(order_id)
    flag_cleared_payments(order_id)
    before = terms.status
    if before in BEFORE_PICKUP:
        return_stock(terms)
    mover_user = release_delivery(terms)
    record(terms, Status.CANCELLED, by, role, note)
    terms.save(update_fields=["status", "stock_held"])
    buyer_strike = None
    if strike:
        buyer_strike = strike_buyer(
            terms, BuyerStrike.Reason.STAFF_CANCELLATION, note, staff_user=staff_user
        )
    if staff_user is not None:
        log_staff_audit_change(
            staff_user=staff_user,
            user=terms.order.buyer,
            action_type="ORDER_CANCELLED_BY_STAFF",
            target_table="ORDER_TERMS",
            target_id=order_id,
            old_values={"status": before},
            new_values={
                "status": Status.CANCELLED,
                "requested_by": requested_by,
                "strike": buyer_strike is not None,
                "note": note,
            },
            request=request,
        )
    title = f"Order #{order_id} cancelled"
    body = f"The order of {terms.quantity_kg} kg of {crop_label(terms)} was cancelled."
    buyer_body = body + " Nothing was paid, so nothing is owed."
    if buyer_strike is not None:
        buyer_body += " Staff recorded a Strike against you for this cancellation."
    _notify(terms.order.buyer, Kind.ORDER_CANCELLED, title, buyer_body, terms)
    _notify(terms.farmer, Kind.ORDER_CANCELLED, title, body, terms)
    if mover_user is not None:
        mover_body = body + " You no longer carry it."
        if before not in BEFORE_PICKUP:
            mover_body = body + " You no longer carry it, and no Delivery Fee is paid."
        _notify(mover_user, Kind.ORDER_CANCELLED, title, mover_body, terms)
    return terms, buyer_strike
