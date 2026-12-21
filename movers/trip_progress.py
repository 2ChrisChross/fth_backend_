"""How a v3 Trip follows its Deliveries (tickets 21 and 23).

A Trip is In transit from its first pickup and Completed once every Delivery
still on it has arrived. A Delivery that is released or cancelled leaves its
Trip; a Planned Trip left with nothing on it is removed (kept on record with
``deleted_at``, ticket 31), freeing its Carrier.

The Order lifecycle (``businesses.order_flow``) calls these inside the
transaction that changed the Delivery, after locking its Order (Order first,
then Delivery, then Trip, everywhere): marking a Delivery Picked Up or
Arrived advances its Trip in the same step, wherever it is marked from
(architecture ticket 03), and freeing a Delivery takes it off its Trip. Each
takes the action's ``now`` and reads no clock of its own.
"""

from django.utils import timezone

from businesses.models import OrderTerms

from .models import TRIP_COMPLETED as COMPLETED
from .models import TRIP_IN_TRANSIT as IN_TRANSIT
from .models import TRIP_PLANNED as PLANNED
from .models import Delivery, DeliveryTrip, TripManifest
from .route_suggestion import clear_suggestion

DONE = (OrderTerms.Status.ARRIVED, OrderTerms.Status.COMPLETED)


def advance_trip(trip_id, now=None):
    """In transit at the first pickup; Completed when everything arrived."""
    trip = DeliveryTrip.objects.select_for_update().get(pk=trip_id)
    statuses = list(
        trip.deliveries.active().values_list("order__terms__status", flat=True)
    )
    if not statuses:
        if trip.trip_status == PLANNED:
            trip.deleted_at = now or timezone.now()
            trip.save(update_fields=["deleted_at"])
            return
        trip.trip_status = COMPLETED
    elif all(status in DONE for status in statuses):
        trip.trip_status = COMPLETED
    elif any(status != OrderTerms.Status.ACCEPTED for status in statuses):
        trip.trip_status = IN_TRANSIT
    trip.save(update_fields=["trip_status"])


def advance_trip_of(order_id, now=None):
    """Advance the Trip the Order's active Delivery is on, if it is on one:
    the Order's own step (Picked Up, Arrived) moves its Trip along."""
    trip_id = (
        Delivery.objects.active()
        .filter(order_id=order_id, trip__isnull=False)
        .values_list("trip_id", flat=True)
        .first()
    )
    if trip_id is not None:
        advance_trip(trip_id, now)


def leave_trip(delivery, now=None):
    """Take a not-yet-picked-up Delivery off its Trip."""
    trip_id = delivery.trip_id
    if trip_id is None:
        return
    TripManifest.objects.filter(trip_id=trip_id, order_id=delivery.order_id).delete()
    # Its suggested stop order (ticket 13) no longer fits the Trip.
    clear_suggestion(trip_id)
    delivery.trip = None
    delivery.save(update_fields=["trip"])
    advance_trip(trip_id, now)


def mark_released(delivery, now=None):
    """Release a not-yet-picked-up Delivery: it leaves its Trip, and its Order
    is free for another Mover (or none, once cancelled)."""
    now = now or timezone.now()
    leave_trip(delivery, now)
    delivery.released_at = now
    delivery.save(update_fields=["released_at"])
