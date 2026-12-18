"""Cancelling a v3 Order before it is Completed (tickets 23, 24, 37, 46, 47).

Staff cancel an Order at the Buyer's or the Farmer's request. (The Buyer of
an Open Delivery nobody chose by its Pickup Date cancels it themselves in
``movers.releases``, ticket 45.)
Buyers pay on receipt (ADR 0005), and paying completes the Order, so nothing
has been paid for an Order that can still be cancelled: cancelling moves no
money. No refund is made, nothing is recorded against the Farmer's future
Payouts, and whoever already carried the Order earns nothing for it.

- Staff decide whether the cancellation gives the Buyer a Strike.
- Cancelling is refused while the Buyer's Payment is in progress at the
  gateway (started in the last hour, ``payment_window.payment_in_progress``);
  it waits until the Payment clears (which completes the Order) or fails.
- Stock held for the Order is returned when it is cancelled before pickup. A
  Mover's Delivery is released, and any Trip it was on moves on without it.
- The Buyer, the Farmer and any Mover are told.
- Every cancellation is audited, naming the Staff member (ticket 37).
"""

from django.db import transaction

from movers.deliveries import release_delivery
from payments.models import Payment
from shared.notifications import Kind

from .models import BuyerStrike, OrderStatusChange, OrderTerms
from .order_audit import CausedBy, audit_order_ended
from .order_core import OrderFlowError, crop_label, locked_terms, notify_order, record
from .order_flow import release_stock
from .party_names import OrderNames, cap, possessive
from .payment_window import payment_in_progress
from .strike_review import strike_notice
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
    """Refuse while the Buyer's Payment is in progress (``payment_in_progress``,
    the rule closing as Unpaid and reporting a Problem use too): it may still
    clear, which completes the Order, and cancelling must move no money. A
    checkout abandoned for over an hour doesn't stop Staff."""
    if payment_in_progress(order_id):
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
    # Locks in the documented order (docs/ARCHITECTURE.md "Lock order"): the
    # Order's terms, its Payments, its Crop, its Delivery, then the Trip.
    terms = locked_terms(order_id, **filters)
    if terms.status not in CANCELLABLE:
        raise OrderFlowError("Only an Order not yet Completed can be cancelled.")
    check_no_payment_in_progress(order_id)
    flag_cleared_payments(order_id)
    before = terms.status
    if before in BEFORE_PICKUP:
        release_stock(terms)
    mover_user = release_delivery(terms)
    record(terms, Status.CANCELLED, by, role, note)
    terms.save(update_fields=["status", "stock_held"])
    buyer_strike = None
    if strike:
        buyer_strike = strike_buyer(
            terms, BuyerStrike.Reason.STAFF_CANCELLATION, note, staff_user=staff_user
        )
    audit_order_ended(
        terms,
        "ORDER_CANCELLED_BY_STAFF",
        before,
        CausedBy.STAFF,
        staff_user=staff_user,
        request=request,
        requested_by=requested_by,
        strike=buyer_strike is not None,
        note=note,
    )
    title = f"Order #{order_id} cancelled"
    names = OrderNames(terms)
    produce = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    body = f"{cap(possessive(names.buyer))} order of {produce} was cancelled."
    buyer_body = (
        f"Your order of {produce} from {names.farmer} was cancelled. Nothing was "
        "paid, so nothing is owed."
    )
    if buyer_strike is not None:
        buyer_body += " Staff recorded a Strike against you for this cancellation."
        buyer_body += strike_notice(buyer_strike.reason)
    notify_order(terms.order.buyer, Kind.ORDER_CANCELLED, title, buyer_body, terms)
    notify_order(terms.farmer, Kind.ORDER_CANCELLED, title, body, terms)
    if mover_user is not None:
        mover_body = body + " You no longer carry it."
        if before not in BEFORE_PICKUP:
            mover_body = body + " You no longer carry it, and no Delivery Fee is paid."
        notify_order(mover_user, Kind.ORDER_CANCELLED, title, mover_body, terms)
    return terms, buyer_strike
