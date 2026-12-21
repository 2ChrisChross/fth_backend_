"""Which of a Mover's Vehicles a load fits (capstone ticket 34).

A Vehicle's weight cap is set by its Mover Manager, never a Driver. ``fits``
is the one weight rule (architecture ticket 04): a load fits a Vehicle when
its kg are at or under the cap. The Trip module (``movers.trips``) holds
every Trip, v1 and v3, to it, and the "Fits your ..." hints show the Mover
which Open Deliveries and Consolidation Groups fit their Vehicles by it.
Only weight counts (ARCHITECTURE §20 item 13). Staff's Weight Threshold
(ticket 11) is a different thing and is unchanged.
"""

from .models import Vehicle


def mover_vehicles(mover):
    """The Mover's Vehicles that can carry anything: not deleted, with a cap."""
    return Vehicle.objects.filter(
        mover=mover,
        deleted_at__isnull=True,
        max_weight_capacity_kg__gt=0,
    ).order_by("max_weight_capacity_kg", "vehicle_id")


def vehicle_name(vehicle):
    return vehicle.truck_model or vehicle.plate_number or f"Vehicle {vehicle.pk}"


def fits(load_kg, vehicle):
    """True when ``load_kg`` is at or under the Vehicle's weight cap; a
    removed Vehicle, or one without a cap, fits nothing."""
    cap = vehicle.max_weight_capacity_kg
    return vehicle.deleted_at is None and bool(cap) and cap > 0 and load_kg <= cap


def fits_vehicles(load_kg, vehicles):
    """The Vehicles among ``vehicles`` that a load of ``load_kg`` fits, the
    snuggest (smallest cap) first: "Fits your Elf: 820 of 1,000 kg"."""
    fitting = sorted(
        (vehicle for vehicle in vehicles if fits(load_kg, vehicle)),
        key=lambda vehicle: (vehicle.max_weight_capacity_kg, vehicle.pk),
    )
    return [
        {
            "vehicle_id": vehicle.pk,
            "name": vehicle_name(vehicle),
            "plate_number": vehicle.plate_number,
            "max_weight_capacity_kg": vehicle.max_weight_capacity_kg,
            "load_kg": load_kg,
        }
        for vehicle in fitting
    ]


def largest_cap(vehicles):
    """The biggest cap among the Vehicles, or None when there is none: a load
    fits one of them exactly when it is at or under this."""
    caps = [
        vehicle.max_weight_capacity_kg
        for vehicle in vehicles
        if vehicle.deleted_at is None and (vehicle.max_weight_capacity_kg or 0) > 0
    ]
    return max(caps, default=None)
