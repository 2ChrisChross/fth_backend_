"""An Order's active Delivery: finding it, locked, and releasing it.

The Order lifecycle's endings (``businesses.order_flow``: withdrawing,
cancelling) and Releases (``movers.releases``) all free a Mover's
Delivery. This module imports none of them, so each imports it at the top
(ticket 51).
"""

from .models import Delivery, TripManifestHistory
from .trips import mark_released


def active_delivery(order_id, **filters):
    """The Order's active Delivery, locked, or None. Lock the Order first."""
    return (
        Delivery.objects.active()
        .select_for_update(of=("self",))
        .select_related("mover__user")
        .filter(order_id=order_id, **filters)
        .first()
    )


def release_delivery(terms, now=None):
    """Free the Mover's Delivery at ``now``, as its Order ends; returns the
    Mover's user, or None."""
    delivery = active_delivery(terms.order_id)
    if delivery is None:
        return None
    mark_released(delivery, now, TripManifestHistory.Why.ORDER_ENDED)
    return delivery.mover.user
