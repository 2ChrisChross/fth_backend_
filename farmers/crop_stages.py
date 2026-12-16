"""Crop Stage: where the Farmer plans or reports a Crop to be.

The stage is always what the Farmer set; nothing works it out from dates. It
is stored as CROP_CALENDARS.calendar_status, the ordering of a
``calendar_status`` row in ENUMERATED_VALUES (Land_Preparation ... Delivered).
"""

from shared.enums import enum_rows

# (API key, label), in life-cycle order.
CROP_STAGES = (
    ("land_preparation", "Land preparation"),
    ("planting", "Planting"),
    ("growing", "Growing"),
    ("harvesting", "Harvesting"),
    ("packing", "Packing"),
    ("ready_for_delivery", "Ready for delivery"),
    ("delivered", "Delivered"),
)
STAGE_KEYS = tuple(key for key, _ in CROP_STAGES)
NOT_REPORTED = "Not reported"


def stage_orderings():
    """{stage key: stored calendar_status} for the stages configured in the DB."""
    return {
        value.lower(): ordering
        for ordering, value in enum_rows("calendar_status")
        if value.lower() in STAGE_KEYS
    }


def stage_key(calendar_status, orderings=None):
    """The stage key for a stored calendar_status, or None if unset/unknown."""
    if calendar_status is None:
        return None
    orderings = stage_orderings() if orderings is None else orderings
    for key, ordering in orderings.items():
        if ordering == calendar_status:
            return key
    return None


READY_STAGES = ("ready_for_delivery", "delivered")


def crop_is_ready(crop_id):
    """True once the Farmer has reported the Crop Ready for Delivery (or later)."""
    from .models import CropCalendar

    orderings = stage_orderings()
    ready = [orderings[key] for key in READY_STAGES if key in orderings]
    return (
        bool(ready)
        and CropCalendar.objects.filter(
            crop_id=crop_id, calendar_status__in=ready
        ).exists()
    )
