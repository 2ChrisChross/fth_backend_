"""Ready Loads (capstone ticket 11).

A Consolidation Group at or over the weight threshold of the province it
goes to is a Ready Load (``consolidation_groups.load_status``). Every Mover
whose saved Open Delivery filters (ticket 09) the whole group passes gets
one ``load.ready`` notification for it. A Mover with no saved filters hears
of every Ready Load. The same group (the same Orders) is never announced to a
Mover twice (``READY_LOAD_NOTICES``); one that gains or loses a Delivery is a
new group. The threshold is a signal, not a lock: any group can be chosen.

``announce_after_commit()`` is called wherever a group can grow or the
threshold drop: a Farmer accepting an Order a Mover carries (the
``delivery_opened`` signal from ``businesses.order_flow.accept``, connected
in ``movers.apps``), a Delivery given back (``movers.releases``) and Staff
changing a threshold.
"""

import logging

from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from businesses.order_core import money
from shared.notifications import Kind, notify

from .consolidation_groups import current_groups, load_status, weight_thresholds
from .models import Mover, ReadyLoadNotice
from .open_deliveries import open_deliveries
from .open_delivery_filters import arranged, clean
from .vehicle_fit import fits_vehicles, mover_vehicles

logger = logging.getLogger(__name__)


def signature(group):
    return ",".join(str(order_id) for order_id in sorted(group.order_ids))


def place(municipality, province):
    return ", ".join(part for part in (municipality, province) if part) or "one area"


def matches(mover, group):
    """True when every Delivery in the group passes the Mover's saved
    filters, and, with "fits one of my vehicles" saved (capstone ticket 34),
    the whole group fits one of their Vehicles as one load. Filters that no
    longer check out (say, a distance filter without a company pin) match
    nothing."""
    try:
        filters = clean(mover.open_delivery_filters or {}, mover)
    except ValidationError:
        return False
    if filters.get("fits_my_vehicles") and not fits_vehicles(
        group.total_kg, mover_vehicles(mover)
    ):
        return False
    order_ids = group.order_ids
    kept = arranged(open_deliveries().filter(order_id__in=order_ids), filters, mover)
    return kept.count() == len(order_ids)


def announce(mover, group, members):
    first = group.members[0]
    where = place(first.dropoff_municipality, first.dropoff_province)
    kg = group.total_kg.normalize()
    title = f"Ready Load: {kg:f} kg to {where}"
    body = (
        f"{len(members)} Open Deliveries, Pickup Dates {group.pickup_from:%Y-%m-%d} "
        f"to {group.pickup_to:%Y-%m-%d}, ₱{money(group.total_delivery_fee)} in "
        "Delivery Fees. Choose them all under Open Deliveries."
    )
    notify(
        mover.user,
        Kind.LOAD_READY,
        title,
        body,
        {"order_ids": group.order_ids, "version": 3},
    )


def announce_ready_loads():
    """Tell each matching Mover about every Ready Load they haven't heard of.
    Returns how many notifications were sent."""
    thresholds = weight_thresholds()
    ready = [
        (group, members)
        for group, members in current_groups()
        if load_status(group, thresholds)["ready"]
    ]
    if not ready:
        return 0
    movers = list(
        Mover.objects.filter(
            date_time_deleted__isnull=True,
            user__is_verified=1,
            user__deleted_at__isnull=True,
        ).select_related("user", "address")
    )
    sent = 0
    for group, members in ready:
        key = signature(group)
        for mover in movers:
            if not matches(mover, group):
                continue
            try:
                with transaction.atomic():
                    ReadyLoadNotice.objects.create(mover=mover, order_ids=key)
                    announce(mover, group, members)
            except IntegrityError:
                continue  # Already told.
            sent += 1
    return sent


def announce_safely():
    try:
        announce_ready_loads()
    except Exception:
        # A failed announcement never undoes what caused it.
        logger.exception("Announcing Ready Loads failed")


def announce_after_commit():
    """Announce Ready Loads once the current transaction has committed."""
    transaction.on_commit(announce_safely)
