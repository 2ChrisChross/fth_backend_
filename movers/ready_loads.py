"""Ready Loads (capstone ticket 11).

A Consolidation Group at or over the weight threshold of the province it
goes to is a Ready Load (``consolidation_groups.load_status``). Every Mover
whose saved Open Delivery filters (ticket 09) the whole group passes gets
one ``load.ready`` notification for it. A Mover with no saved filters hears
of every Ready Load. The same group (the same Orders) is never announced to a
Mover twice (``READY_LOAD_NOTICES``); one that gains or loses a Delivery is a
new group. The threshold is a signal, not a lock: any group can be chosen.

Each Mover's groups are formed from only the Open Deliveries they may
choose (``open_deliveries_for``, business blocks ticket 02): a Mover blocked
with an Order's Farmer or Buyer, either way, is told of the groups the rest
make, and never of one that needs the hidden Order. Movers with no such
block share the groups of every Open Delivery, worked out once.

``announce_after_commit()`` is called wherever a group can grow or the
threshold drop: a Farmer accepting an Order a Mover carries (the
``delivery_opened`` signal from ``businesses.order_flow.accept``, connected
in ``movers.apps``), a Delivery given back (``movers.releases``) and Staff
changing a threshold.
"""

import logging

from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from businesses.buyer_record import with_buyer_record
from businesses.order_core import money
from shared.blocks import blocked_with, blocks_involving
from shared.notifications import Kind, notify

from .consolidation_groups import groups_of, load_status, weight_thresholds
from .models import Mover, ReadyLoadNotice
from .open_deliveries import open_deliveries, open_deliveries_for, parties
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
    kept = arranged(
        open_deliveries_for(mover).filter(order_id__in=order_ids), filters, mover
    )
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


def hidden_orders(movers, terms, pairs):
    """{mover_id: frozenset of the Order ids among ``terms`` hidden from that
    Mover by a Block}, for the Movers with any; ``pairs`` are the live
    blocks of the Orders' people (``blocks_involving``)."""
    hidden = {}
    for mover in movers:
        others = blocked_with(pairs, mover.user_id)
        if others:
            orders = frozenset(
                item.order_id for item in terms if others & set(parties(item))
            )
            if orders:
                hidden[mover.pk] = orders
    return hidden


def audiences(terms, thresholds, pairs):
    """[(ready [(Group, members)], [Mover])]: first the Ready Loads of every
    Open Delivery with the Movers no Block hides one from, then, for each
    set of hidden Orders, the Ready Loads of the rest with the Movers it is
    hidden from. Movers are loaded only when there is something to tell."""

    def ready(items):
        return [
            (group, members)
            for group, members in groups_of(items)
            if load_status(group, thresholds)["ready"]
        ]

    everyone = ready(terms)
    if not everyone and not pairs:
        return []
    movers = list(
        Mover.objects.filter(
            date_time_deleted__isnull=True,
            user__is_verified=1,
            user__deleted_at__isnull=True,
        ).select_related("user", "address")
    )
    hidden = hidden_orders(movers, terms, pairs)
    found = [(everyone, [mover for mover in movers if mover.pk not in hidden])]
    for orders in dict.fromkeys(hidden.values()):
        found.append(
            (
                ready([item for item in terms if item.order_id not in orders]),
                [mover for mover in movers if hidden.get(mover.pk) == orders],
            )
        )
    return found


def announce_ready_loads():
    """Tell each matching Mover about every Ready Load they haven't heard of.
    Returns how many notifications were sent."""
    thresholds = weight_thresholds()
    terms = list(with_buyer_record(open_deliveries()))
    pairs = blocks_involving({person for item in terms for person in parties(item)})
    sent = 0
    for ready, movers in audiences(terms, thresholds, pairs):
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
