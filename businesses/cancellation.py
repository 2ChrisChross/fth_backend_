"""Cancelling an Accepted v3 Order, or one on its way (tickets 23-24).

Once accepted, only Staff cancel an Order (at the Buyer's or Farmer's
request), except that the Buyer of an Open Delivery nobody chose by its
Pickup Date may cancel it. Since ticket 40 nothing is paid before arrival, so
most cancellations have nothing to refund (ticket 46 reworks this); for an
Order with a Payment, the refund follows the agreed rules:

- The Farmer can't supply (or no Mover came): the Buyer gets everything back.
  What the Farmer was already paid becomes an amount owed, taken out of their
  next Payouts; a Payout not yet sent is simply cancelled.
- The Buyer changed their mind: only the Delivery Fee comes back, and only if
  nobody has picked the produce up yet. The Farmer keeps their Payout.

Stock held for the Order is returned when it is cancelled before pickup. A
Mover's Delivery is released, and any Trip it was on moves on without it.
"""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from movers.models import Delivery
from movers.trip_progress import leave_trip
from payments.models import OwedAmount, Payout
from payments.refunds import paid_payment, request_refund
from shared.audit import log_staff_audit_change
from shared.notifications import Kind

from .models import OrderStatusChange, OrderTerms
from .order_flow import OrderFlowError, _notify, crop_label, locked_terms, record
from .order_flow import release_stock as return_stock

Status = OrderTerms.Status
Role = OrderStatusChange.Role
CANCELLABLE = (Status.ACCEPTED, Status.PICKED_UP, Status.ARRIVED)


class Requester:
    FARMER = "farmer"  # The Farmer can't supply.
    BUYER = "buyer"  # The Buyer changed their mind.
    UNCHOSEN = "unchosen"  # No Mover chose the Delivery (ticket 23).
    CHOICES = (
        (FARMER, "The Farmer can't supply"),
        (BUYER, "The Buyer changed their mind"),
    )


def refund_amount(terms, requested_by, payment):
    if requested_by == Requester.BUYER:
        # Before pickup (only an Order paid first under the old flow has a
        # Payment then; tickets 46-47 remove refunds).
        if terms.status == Status.ACCEPTED:
            return terms.delivery_fee
        return Decimal("0")
    return payment.amount if payment else Decimal("0")


def settle_farmer_payout(terms):
    """The Farmer gives their share back: cancel it if unsent, else owe it."""
    payout = (
        Payout.objects.select_for_update()
        .filter(order_id=terms.order_id, kind=Payout.Kind.FARMER)
        .first()
    )
    if payout is None:
        return
    out = (Payout.Status.SENDING, Payout.Status.SENT, Payout.Status.SUCCEEDED)
    if payout.status in out:
        owed = payout.amount + payout.deducted
    else:
        # Not paid out: cancel it. Any amount owed it already settled (a
        # failed attempt) was never really collected, so it is owed again.
        owed = payout.deducted
        payout.status = Payout.Status.CANCELLED
        payout.save(update_fields=["status", "updated_at"])
    if owed > 0:
        OwedAmount.objects.create(
            user_id=payout.recipient_id, order_id=terms.order_id, amount=owed
        )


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
    **filters,
):
    """Cancel an Accepted, Picked Up or Arrived Order and refund per the
    rules. Returns (terms, refund or None)."""
    terms = locked_terms(order_id, **filters)
    if terms.status not in CANCELLABLE:
        raise OrderFlowError(
            "Only an Accepted, Picked Up or Arrived Order can be cancelled."
        )
    payment = paid_payment(order_id)
    amount = refund_amount(terms, requested_by, payment)
    before = terms.status
    if before == Status.ACCEPTED:
        return_stock(terms)
    if requested_by != Requester.BUYER:
        settle_farmer_payout(terms)
    mover_user = release_delivery(terms)
    record(terms, Status.CANCELLED, by, role, note)
    terms.save(update_fields=["status", "stock_held"])
    refund = None
    if payment and amount > 0:
        refund = request_refund(
            payment,
            amount,
            f"Order #{order_id} cancelled: {note}",
            staff_user=staff_user,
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
                "refund": str(amount),
                "note": note,
            },
            request=request,
        )
    title = f"Order #{order_id} cancelled"
    body = f"The order of {terms.quantity_kg} kg of {crop_label(terms)} was cancelled."
    if refund:
        buyer_body = body + f" ₱{amount} will be refunded to your GCash."
    elif payment:
        buyer_body = body + " No refund is due under the cancellation rules."
    else:
        buyer_body = body + " Nothing was paid, so nothing is owed."
    _notify(terms.order.buyer, Kind.ORDER_CANCELLED, title, buyer_body, terms)
    farmer_body = body
    if requested_by != Requester.BUYER and payment:
        farmer_body += (
            " Any Payout you received for it will be taken out of your next Payouts."
        )
    _notify(terms.farmer, Kind.ORDER_CANCELLED, title, farmer_body, terms)
    if mover_user is not None:
        _notify(
            mover_user,
            Kind.ORDER_CANCELLED,
            title,
            body + " You no longer carry it.",
            terms,
        )
    return terms, refund
