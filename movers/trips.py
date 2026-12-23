"""The Trip module (architecture ticket 04; GLOSSARY: Trip, Carrier).

It plans a Trip and follows its Deliveries. Both Trip routes are thin fronts
to it: ``POST v3/trips/`` (``trips_v3.TripsV3View``, chosen Deliveries) and
the older ``POST trips/`` (``operations.TripsView``, v1 Deliveries a Buyer
gave the Mover; retired later, ticket 09).

**Planning** (``plan_trip``, ``plan_v1_trip``), in one transaction that
first asks the New Commitment gate (``PLAN_TRIP``, architecture ticket 02):

1. the Carrier is the Mover's own: one of its Drivers with one of its
   Vehicles, neither removed (``carrier_not_yours``, 404 as before), and
   neither on a Trip in progress (``carrier_busy``, 409). The Driver is
   locked before the Vehicle, always, so two Trips can't book one Carrier;
2. each Delivery is this Mover's (``not_your_delivery``) and not picked up
   or on a Trip yet (``already_on_trip``), 400 on ``order_ids``. A v3
   Delivery asks the Order policy's ``add_to_trip`` at the action's ``now``;
3. the load fits the Vehicle: ``vehicle_fit.fits``, at or under its weight
   cap, the one weight rule (the "Fits your …" hints use it too;
   ARCHITECTURE §20 item 13: weight only), else ``over_weight``, 400.

Each refusal is a ``TripRefused`` with its code, today's English, status and
field; ``refusal_body`` is the answer both routes have always given, with
the ``code`` added. The Trip is then saved with the Deliveries in the
Mover's order (manifests' ``dropoff_sequence``). A v3 Trip may then have its
stop order suggested (ADR 0007), only once its locks are freed.

**Following its Deliveries** (tickets 21 and 23): a Trip is In transit from
its first pickup and Completed once every Delivery still on it has arrived.
A Delivery that is released or cancelled leaves its Trip; a Planned Trip
left with nothing on it is removed (kept on record with ``deleted_at``,
ticket 31), freeing its Carrier. The Order lifecycle
(``businesses.order_flow``) calls these inside the transaction that changed
the Delivery, after locking its Order (Order first, then Delivery, then
Trip, everywhere): marking a Delivery Picked Up or Arrived advances its Trip
in the same step, wherever it is marked from (architecture ticket 03), and
freeing a Delivery takes it off its Trip. Each takes the action's ``now``
and reads no clock of its own.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import NamedTuple

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from businesses.models import OrderReservation, OrderTerms
from businesses.new_commitments import PLAN_TRIP, gate
from businesses.order_core import OrderFlowError
from businesses.order_policy import MOVER as MOVER_VIEWER
from businesses.order_policy import NOT_FOR_A_TRIP, Facts, Viewer, require
from shared.notifications import notify_trip

from .models import TRIP_COMPLETED as COMPLETED
from .models import TRIP_IN_TRANSIT as IN_TRANSIT
from .models import TRIP_PLANNED as PLANNED
from .models import (
    Delivery,
    DeliveryAssignment,
    DeliveryTrip,
    Driver,
    TripManifest,
    TripManifestHistory,
    Vehicle,
)
from .route_suggestion import Suggestion, clear_suggestion, suggest
from .vehicle_fit import fits

DONE = (OrderTerms.Status.ARRIVED, OrderTerms.Status.COMPLETED)

# ---- Planning ----

# The refusals' codes (decision Q27), added to today's answers.
OVER_WEIGHT = "over_weight"
NOT_YOUR_DELIVERY = "not_your_delivery"
ALREADY_ON_TRIP = "already_on_trip"
CARRIER_NOT_YOURS = "carrier_not_yours"
CARRIER_BUSY = "carrier_busy"

# Today's English on each route. The v3 route's Delivery message is the
# Order policy's (``add_to_trip``); the v1 route's are its own.
V3_OVER_WEIGHT = "These Deliveries exceed the vehicle's weight cap."
V1_OVER_WEIGHT = "Orders exceed vehicle weight capacity."
V1_NOT_AVAILABLE = "Orders are not available to this company."
DRIVER_BUSY = "Driver has an active trip."
VEHICLE_BUSY = "Vehicle has an active trip."


class TripRefused(Exception):
    """A Trip the Mover can't plan: a code, the English the route has always
    answered, its HTTP status and the field it is about (None: ``detail``)."""

    def __init__(self, code, message, status_code=400, field="order_ids"):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.field = field


def refusal_body(refused):
    """The answer both routes give: today's body with the ``code`` added."""
    if refused.field:
        return {refused.field: [refused.message], "code": refused.code}
    return {"detail": refused.message, "code": refused.code}


@dataclass(frozen=True)
class TripPlan:
    """What the Mover Manager asks for: one Carrier and the Deliveries (by
    Order) in drop-off order."""

    driver_id: int
    vehicle_id: int
    order_ids: list
    eta: datetime | None = None
    # v3 only: have the server suggest the stop order (ADR 0007).
    optimize: bool = False


class Planned(NamedTuple):
    trip: DeliveryTrip
    # Whether the stop order was suggested, and why not (ADR 0007).
    suggestion: Suggestion


def _not_found(model):
    # The words Django's get_object_or_404 gave before (ticket 08).
    return TripRefused(
        CARRIER_NOT_YOURS,
        f"No {model._meta.object_name} matches the given query.",
        404,
        None,
    )


def lock_carrier(mover, driver_id, vehicle_id):
    """The Trip's Carrier: lock the Mover's Driver, then its Vehicle (always
    in this order). Call inside a transaction."""
    driver = (
        Driver.objects.select_for_update()
        .filter(pk=driver_id, mover=mover, deleted_at__isnull=True)
        .first()
    )
    if driver is None:
        raise _not_found(Driver)
    vehicle = (
        Vehicle.objects.select_for_update()
        .filter(pk=vehicle_id, mover=mover, deleted_at__isnull=True)
        .first()
    )
    if vehicle is None:
        raise _not_found(Vehicle)
    if driver.trips.in_progress().exists():
        raise TripRefused(CARRIER_BUSY, DRIVER_BUSY, 409, None)
    if vehicle.delivery_trips.in_progress().exists():
        raise TripRefused(CARRIER_BUSY, VEHICLE_BUSY, 409, None)
    return driver, vehicle


def _check_load(load_kg, vehicle, message):
    if not fits(load_kg, vehicle):
        raise TripRefused(OVER_WEIGHT, message)


def _save_trip(planner, driver, vehicle, plan, load_kg, by_order, now):
    """The Trip, with each Delivery (v3 ``Delivery`` or v1
    ``DeliveryAssignment``, by Order) on it in the Mover's order."""
    trip = DeliveryTrip.objects.create(
        planned_by=planner,
        driver=driver,
        vehicle=vehicle,
        trip_status=PLANNED,
        eta=plan.eta,
        weight_utilization_pct=(
            load_kg / vehicle.max_weight_capacity_kg * 100
        ).quantize(Decimal("0.01")),
    )
    for sequence, order_id in enumerate(plan.order_ids, start=1):
        delivery = by_order[order_id]
        delivery.trip = trip
        delivery.save(update_fields=["trip"])
        TripManifest.objects.create(
            trip=trip, order_id=order_id, dropoff_sequence=sequence, added_at=now
        )
    return trip


def _may_add_to_trip(mover, delivery, now):
    """The Order policy's ``add_to_trip`` for one of the Mover's locked
    Deliveries. The New Commitment gate was asked first, for the whole
    Trip."""
    facts = Facts(
        delivery_mover_id=delivery.mover_id, delivery_trip_id=delivery.trip_id
    )
    try:
        require(
            delivery.order.terms,
            Viewer(MOVER_VIEWER, mover_id=mover.pk),
            "add_to_trip",
            now,
            facts,
        )
    except OrderFlowError:
        return False
    return True


def plan_trip(planner, mover, plan, now):
    """Put the Mover's chosen Deliveries (v3) on a Trip, and with
    ``plan.optimize`` suggest their stop order. Raises ``TripRefused`` (or
    the gate's ``NewCommitmentRefused``); nothing is saved then."""
    with transaction.atomic():
        gate(planner, PLAN_TRIP, now)
        driver, vehicle = lock_carrier(mover, plan.driver_id, plan.vehicle_id)
        deliveries = list(
            Delivery.objects.active()
            .select_for_update(of=("self",))
            .filter(mover=mover, order_id__in=plan.order_ids)
            .select_related("order__terms")
        )
        if len(deliveries) != len(plan.order_ids):
            raise TripRefused(NOT_YOUR_DELIVERY, NOT_FOR_A_TRIP)
        if any(delivery.trip_id is not None for delivery in deliveries):
            raise TripRefused(ALREADY_ON_TRIP, NOT_FOR_A_TRIP)
        if not all(_may_add_to_trip(mover, d, now) for d in deliveries):
            raise TripRefused(NOT_YOUR_DELIVERY, NOT_FOR_A_TRIP)
        load_kg = sum(
            (delivery.order.terms.quantity_kg for delivery in deliveries),
            Decimal("0"),
        )
        _check_load(load_kg, vehicle, V3_OVER_WEIGHT)
        trip = _save_trip(
            planner,
            driver,
            vehicle,
            plan,
            load_kg,
            {delivery.order_id: delivery for delivery in deliveries},
            now,
        )
    # The router is asked only once the Trip is saved and its locks freed.
    suggestion = suggest(trip.pk) if plan.optimize else Suggestion(False, None)
    return Planned(trip, suggestion)


def plan_v1_trip(planner, mover, plan, now):
    """Put v1 Deliveries (Reserved Orders a Buyer gave this Mover) on a
    Trip; their Buyers and Farmers are told it is planned. Raises like
    ``plan_trip``."""
    with transaction.atomic():
        gate(planner, PLAN_TRIP, now)
        driver, vehicle = lock_carrier(mover, plan.driver_id, plan.vehicle_id)
        assignments = list(
            DeliveryAssignment.objects.select_for_update(of=("self",))
            .filter(
                mover=mover,
                order_id__in=plan.order_ids,
                order__reservation__status=OrderReservation.Status.RESERVED,
            )
            .select_related("order", "order__reservation")
            .order_by("order_id")
        )
        if len(assignments) != len(plan.order_ids) or any(
            assignment.order.deleted_at is not None for assignment in assignments
        ):
            raise TripRefused(NOT_YOUR_DELIVERY, V1_NOT_AVAILABLE)
        if any(assignment.trip_id is not None for assignment in assignments):
            raise TripRefused(ALREADY_ON_TRIP, V1_NOT_AVAILABLE)
        # Read again under the locks: each Order is still Reserved.
        if OrderReservation.objects.filter(
            order_id__in=plan.order_ids, status=OrderReservation.Status.RESERVED
        ).count() != len(plan.order_ids):
            raise TripRefused(NOT_YOUR_DELIVERY, V1_NOT_AVAILABLE)
        load_kg = sum(
            (
                assignment.order.items.aggregate(total=Sum("quantity_ordered_kg"))[
                    "total"
                ]
                or Decimal("0")
            )
            for assignment in assignments
        )
        _check_load(load_kg, vehicle, V1_OVER_WEIGHT)
        trip = _save_trip(
            planner,
            driver,
            vehicle,
            plan,
            load_kg,
            {assignment.order_id: assignment for assignment in assignments},
            now,
        )
        notify_trip(trip)
    return trip


# ---- Following its Deliveries ----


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


def leave_trip(delivery, now=None, why=""):
    """Take a not-yet-picked-up Delivery off its Trip. Its place on the Trip
    is kept in ``TripManifestHistory`` first, with ``why`` (a
    ``TripManifestHistory.Why``), in the same transaction (soft deletes
    ticket 02): the live ``TripManifest`` is only what is on the Trip now."""
    trip_id = delivery.trip_id
    if trip_id is None:
        return
    now = now or timezone.now()
    with transaction.atomic():
        for manifest in TripManifest.objects.select_for_update().filter(
            trip_id=trip_id, order_id=delivery.order_id
        ):
            _keep_history(manifest, now, why)
            manifest.delete()
    # Its suggested stop order (ticket 13) no longer fits the Trip.
    clear_suggestion(trip_id)
    delivery.trip = None
    delivery.save(update_fields=["trip"])
    advance_trip(trip_id, now)


def _keep_history(manifest, now, why):
    TripManifestHistory.objects.create(
        manifest_id=manifest.manifest_id,
        trip_id=manifest.trip_id,
        order_id=manifest.order_id,
        dropoff_sequence=manifest.dropoff_sequence,
        pickup_sequence=manifest.pickup_sequence,
        pickup_minutes=manifest.pickup_minutes,
        dropoff_minutes=manifest.dropoff_minutes,
        added_at=manifest.added_at,
        left_at=now,
        why=why,
    )


def mark_released(delivery, now=None, why=""):
    """Release a not-yet-picked-up Delivery: it leaves its Trip (``why``, a
    ``TripManifestHistory.Why``, is kept with it), and its Order is free for
    another Mover (or none, once cancelled)."""
    now = now or timezone.now()
    leave_trip(delivery, now, why)
    delivery.released_at = now
    delivery.save(update_fields=["released_at"])
