"""The consolidation grouping rule (capstone ticket 10, ADR 0009).

Pure: it knows nothing of the database. ``movers.consolidation_groups``
builds the Candidates from the current Open Deliveries.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

WINDOW_DAYS = 3


@dataclass(frozen=True)
class Candidate:
    """One Open Delivery, as the grouping rule sees it."""

    order_id: int
    pickup_date: date
    shelf_life_days: int | None
    pickup_province: str | None
    pickup_place_id: int | None
    dropoff_municipality: str | None
    dropoff_province: str | None
    business_id: int | None
    weight_kg: Decimal
    delivery_fee: Decimal
    # Group pooling (capstone ticket 12): the pickup's town and Farm, and
    # whether the Farmer is open to a shared pickup.
    pickup_municipality: str | None = None
    farm_id: int | None = None
    open_to_share: bool = False


@dataclass(frozen=True)
class Group:
    """A Consolidation Group: its members in Pickup Date order."""

    members: tuple

    @property
    def order_ids(self):
        return [item.order_id for item in self.members]

    @property
    def total_kg(self):
        return sum((item.weight_kg for item in self.members), Decimal("0"))

    @property
    def total_delivery_fee(self):
        return sum((item.delivery_fee for item in self.members), Decimal("0"))

    @property
    def pickup_from(self):
        return min(item.pickup_date for item in self.members)

    @property
    def pickup_to(self):
        return max(item.pickup_date for item in self.members)

    @property
    def window_days(self):
        return window_days(self.members)


def name_key(name):
    """A place name compared without case or extra spaces."""
    return " ".join((name or "").split()).casefold()


def pickup_key(item):
    """Pickups group by province; without one, only the same pickup place
    groups, and with no pickup place at all a Delivery never groups."""
    province = name_key(item.pickup_province)
    if province:
        return ("province", province)
    if item.pickup_place_id is not None:
        return ("place", item.pickup_place_id)
    return None


def dropoff_key(item):
    """The drop-off area: the town and province, or the Business itself
    when its address names no town and province."""
    town = name_key(item.dropoff_municipality)
    province = name_key(item.dropoff_province)
    if town and province:
        return ("town", town, province)
    if item.business_id is not None:
        return ("business", item.business_id)
    return None


def window_days(candidates):
    """The days a group's Pickup Dates may span: 3, or the shortest shelf
    life among its Crops if shorter. An unknown shelf life doesn't count."""
    known = [item.shelf_life_days for item in candidates if item.shelf_life_days]
    return min([WINDOW_DAYS, *(days for days in known if days > 0)])


def fits(members):
    """True when every Pickup Date falls within the members' window."""
    dates = [item.pickup_date for item in members]
    return (max(dates) - min(dates)).days < window_days(members)


def consolidation_groups(candidates):
    """The Consolidation Groups among ``candidates``, soonest first: each at
    least two Deliveries sharing a pickup province and a drop-off area, with
    Pickup Dates within the group's window. A Delivery is in one group at
    most; one that fits none stays single."""
    areas = {}
    for item in candidates:
        key = (pickup_key(item), dropoff_key(item))
        if None not in key:
            areas.setdefault(key, []).append(item)
    groups = [group for members in areas.values() for group in windows(members)]
    # Groups with a Farmer open to a shared pickup come first (ticket 12).
    return sorted(
        groups,
        key=lambda group: (
            not any(item.open_to_share for item in group.members),
            soonest(group.members),
        ),
    )


def soonest(members):
    return min((item.pickup_date, item.order_id) for item in members)


def windows(candidates):
    """Candidates of one area, cut into groups: in Pickup Date order, each
    joins the open group while every date still fits its window, else
    starts the next one."""
    ordered = sorted(candidates, key=lambda item: (item.pickup_date, item.order_id))
    groups, current = [], []
    for item in ordered:
        if current and fits([*current, item]):
            current.append(item)
            continue
        if len(current) > 1:
            groups.append(Group(tuple(current)))
        current = [item]
    if len(current) > 1:
        groups.append(Group(tuple(current)))
    return groups


def one_group(members):
    """True when ``members`` could be one Consolidation Group: at least two,
    one pickup province and drop-off area, every Pickup Date within their
    window. What a Mover chooses as a group is checked with this."""
    if len(members) < 2:
        return False
    keys = {(pickup_key(item), dropoff_key(item)) for item in members}
    return len(keys) == 1 and None not in next(iter(keys)) and fits(members)


def threshold_for(province, thresholds):
    """The weight threshold (kg) for groups going to ``province``: its own,
    else the default (key ""). ``thresholds`` maps name_key(province) to kg
    (capstone ticket 11)."""
    return thresholds.get(name_key(province), thresholds[""])


def readiness(total_kg, threshold_kg):
    """(ready, kg_to_threshold): a group at or over its threshold is a Ready
    Load; under it, the kg it still needs."""
    if total_kg >= threshold_kg:
        return True, Decimal("0")
    return False, threshold_kg - total_kg


def pickup_town(item):
    """The pickup's town and province, or None when either is unknown."""
    town, province = name_key(item.pickup_municipality), name_key(item.pickup_province)
    return (town, province) if town and province else None


def pooling_partners(own, others):
    """Group pooling (capstone ticket 12): those of ``others`` from another
    Farm in the same town as ``own``'s pickup, going to the same drop-off
    area, with Pickup Dates within one window of ``own``'s."""
    town = pickup_town(own)
    if town is None or dropoff_key(own) is None:
        return []
    return [
        item
        for item in others
        if item.farm_id != own.farm_id
        and pickup_town(item) == town
        and dropoff_key(item) == dropoff_key(own)
        and fits([own, item])
    ]
