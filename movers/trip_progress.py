"""How a v3 Trip follows its Deliveries (tickets 21 and 23).

A Trip is In transit from its first pickup and Completed once every Delivery
still on it has arrived. A Delivery that is released or cancelled leaves its
Trip; a Planned Trip left with nothing on it is removed (kept on record with
``deleted_at``, ticket 31), freeing its Carrier.
Call these inside the transaction that changed the Delivery, after locking
its Order (Order first, then Trip, everywhere).
"""

from django.utils import timezone

from businesses.models import OrderTerms

from .models import TRIP_COMPLETED as COMPLETED
from .models import TRIP_IN_TRANSIT as IN_TRANSIT
from .models import TRIP_PLANNED as PLANNED
from .models import DeliveryTrip, TripManifest
from .route_suggestion import clear_suggestion

DONE = (OrderTerms.Status.ARRIVED, OrderTerms.Status.COMPLETED)


def advance_trip(trip_id):
    """In transit at the first pickup; Completed when everything arrived."""
    trip = DeliveryTrip.objects.select_for_update().get(pk=trip_id)
    statuses = list(
        trip.deliveries.active().values_list("order__terms__status", flat=True)
    )
    if not statuses:
        if trip.trip_status == PLANNED:
            trip.deleted_at = timezone.now()
            trip.save(update_fields=["deleted_at"])
            return
        trip.trip_status = COMPLETED
    elif all(status in DONE for status in statuses):
        trip.trip_status = COMPLETED
    elif any(status != OrderTerms.Status.ACCEPTED for status in statuses):
        trip.trip_status = IN_TRANSIT
    trip.save(update_fields=["trip_status"])


def leave_trip(delivery):
    """Take a not-yet-picked-up Delivery off its Trip."""
    trip_id = delivery.trip_id
    if trip_id is None:
        return
    TripManifest.objects.filter(trip_id=trip_id, order_id=delivery.order_id).delete()
    # Its suggested stop order (ticket 13) no longer fits the Trip.
    clear_suggestion(trip_id)
    delivery.trip = None
    delivery.save(update_fields=["trip"])
    advance_trip(trip_id)


def mark_released(delivery):
    """Release a not-yet-picked-up Delivery: it leaves its Trip, and its Order
    is free for another Mover (or none, once cancelled)."""
    leave_trip(delivery)
    delivery.released_at = timezone.now()
    delivery.save(update_fields=["released_at"])
