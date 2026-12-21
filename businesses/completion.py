"""Who carried an Order (tickets 22, 39-41).

Every v3 Order is paid on receipt (ADR 0005). On Completed, the Delivery Fee
Payout goes to whoever carried the Order: the Mover, or the Farmer; a Buyer
Pickup has no carrier. Completing an Order, and marking a Buyer Pickup
collected, are steps of the Order lifecycle (``order_flow.complete`` and
``order_flow.collect_buyer_pickup``, architecture ticket 03); the lifecycle,
the Payment window, Problems and the Staff pages ask this module who carried
it, and whom to tell besides the Buyer.
"""

from movers.models import Delivery

from .models import OrderTerms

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
