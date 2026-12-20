"""The server suggests a Planned v3 Trip's stop order (capstone ticket 13).

The Trip's Farms and Businesses go to the road router for a travel-time
matrix (shared/routing.travel_matrix), and movers/stop_order.py picks the
order: every pickup first, then the drop-offs. The suggestion is stored on
the Trip's manifests (pickup and drop-off sequence, minutes from the first
pickup) and the Trip (km, minutes). It is a suggestion (Delimitation 6): when
no router answers, or a stop has no map pin, the Mover's own order is kept and
the answer says why. Nothing is ever guessed.

The router is asked outside any transaction; the result is written under the
Trip's lock only if the Trip is still Planned with the same Deliveries.
"""

import math
from decimal import ROUND_HALF_UP, Decimal
from typing import NamedTuple

from django.db import transaction
from django.utils import timezone

from businesses.delivery_fees import business_gps, pickup_gps
from businesses.order_core import OrderFlowError
from shared.routing import RoutingError, RoutingUnavailable, parse_gps, travel_matrix

from .models import TRIP_PLANNED as PLANNED
from .models import DeliveryTrip, TripManifest
from .stop_order import StopOrderError, suggest_stop_order

KEPT = "Your stop order was kept."
UNAVAILABLE = (
    "Road travel times are unavailable right now, so your stop order was kept."
)
CHANGED = "The Trip changed while its stop order was worked out. Try again."
NOT_PLANNED = "Only a Planned Trip's stop order can be suggested."


class Suggestion(NamedTuple):
    optimized: bool
    detail: str | None


def _deliveries(trip):
    """(order_id, pickup pin, drop-off pin) in the Trip's drop-off order."""
    manifests = trip.manifests.order_by(
        "dropoff_sequence", "manifest_id"
    ).select_related(
        "order__terms__listing__calendar__pickup_address",
        "order__terms__crop__farm__address",
        "order__buyer",
    )
    return [
        (
            manifest.order_id,
            pickup_gps(manifest.order.terms.listing),
            business_gps(manifest.order.buyer),
        )
        for manifest in manifests
    ]


def _minutes(seconds):
    return math.ceil(seconds / 60 - 1e-9)


def _plan(deliveries):
    """{order_id: (pickup_sequence, pickup_minutes, dropoff_sequence,
    dropoff_minutes)}, km and minutes; or a Suggestion saying why not."""
    places, index = [], {}

    def place(kind, pin):
        key = (kind, parse_gps(pin))
        if key not in index:
            index[key] = len(places)
            places.append(pin)
        return index[key]

    try:
        stops = [
            (order_id, place("pickup", farm), place("dropoff", business))
            for order_id, farm, business in deliveries
        ]
    except RoutingError as error:
        return Suggestion(False, f"{error} {KEPT}")
    pickups = list(dict.fromkeys(pickup for _, pickup, _ in stops))
    dropoffs = list(dict.fromkeys(dropoff for _, _, dropoff in stops))
    try:
        matrix = travel_matrix(places)
        plan = suggest_stop_order(pickups, dropoffs, matrix.seconds)
    except RoutingUnavailable:
        return Suggestion(False, UNAVAILABLE)
    except (RoutingError, StopOrderError) as error:
        return Suggestion(False, f"{error} {KEPT}")
    path = plan.pickups + plan.dropoffs
    at, metres, elapsed = {path[0]: 0}, 0.0, 0.0
    for a, b in zip(path, path[1:]):
        elapsed += matrix.seconds[a][b]
        at[b] = _minutes(elapsed)
        leg = matrix.metres[a][b]
        metres = None if metres is None or leg is None else metres + leg
    pickup_rank = {stop: rank for rank, stop in enumerate(plan.pickups)}
    dropoff_rank = {stop: rank for rank, stop in enumerate(plan.dropoffs)}
    # Several Orders at one place keep the Mover's order among themselves.
    by_pickup = sorted(stops, key=lambda stop: pickup_rank[stop[1]])
    by_dropoff = sorted(stops, key=lambda stop: dropoff_rank[stop[2]])
    sequences = {
        order_id: [
            by_pickup.index((order_id, pickup, dropoff)) + 1,
            at[pickup],
            by_dropoff.index((order_id, pickup, dropoff)) + 1,
            at[dropoff],
        ]
        for order_id, pickup, dropoff in stops
    }
    km = (
        None
        if metres is None
        else (Decimal(str(metres)) / 1000).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    )
    return sequences, km, _minutes(plan.seconds)


def suggest(trip_id):
    """Suggest and store the stop order of a Planned Trip. Returns a
    Suggestion; raises OrderFlowError (409) if the Trip is not Planned or
    changed meanwhile."""
    trip = DeliveryTrip.objects.get(pk=trip_id)
    if trip.trip_status != PLANNED or trip.deleted_at is not None:
        raise OrderFlowError(NOT_PLANNED)
    deliveries = _deliveries(trip)
    result = _plan(deliveries)
    if isinstance(result, Suggestion):
        return result
    sequences, km, minutes = result
    with transaction.atomic():
        trip = DeliveryTrip.objects.select_for_update().get(pk=trip_id)
        if trip.trip_status != PLANNED or trip.deleted_at is not None:
            raise OrderFlowError(NOT_PLANNED)
        manifests = list(trip.manifests.select_for_update())
        if sorted(m.order_id for m in manifests) != sorted(sequences):
            raise OrderFlowError(CHANGED)
        for manifest in manifests:
            (
                manifest.pickup_sequence,
                manifest.pickup_minutes,
                manifest.dropoff_sequence,
                manifest.dropoff_minutes,
            ) = sequences[manifest.order_id]
        TripManifest.objects.bulk_update(
            manifests,
            [
                "pickup_sequence",
                "pickup_minutes",
                "dropoff_sequence",
                "dropoff_minutes",
            ],
        )
        trip.route_km, trip.route_minutes = km, minutes
        trip.route_suggested_at = timezone.now()
        trip.save(update_fields=["route_km", "route_minutes", "route_suggested_at"])
    return Suggestion(True, None)


def clear_suggestion(trip_id):
    """The Trip's Deliveries changed: its suggested route no longer fits.
    The drop-off order stays; the Mover can ask for a new suggestion."""
    TripManifest.objects.filter(trip_id=trip_id).update(
        pickup_sequence=None, pickup_minutes=None, dropoff_minutes=None
    )
    DeliveryTrip.objects.filter(pk=trip_id).update(
        route_km=None, route_minutes=None, route_suggested_at=None
    )
