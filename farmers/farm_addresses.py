"""A Farm's address and its crop calendars' pickup address (capstone ticket 30).

A crop calendar is made with its Farm's address as its pickup address, and
ordering reads the pickup address (its map pin gives the Delivery Fee). So
when a Farmer edits the Farm's address, every crop calendar still on the old
address follows the Farm to the new one, in the same transaction. A calendar
with a pickup address of its own (not the Farm's) is left alone.

The address row is changed where it is when nothing else uses it. When
something else does (an Order's reservation, which keeps where its produce
was collected, or another Farm or Account), the Farm gets a new address and
the old row stays as it was.
"""

from django.db.models import F

from shared.models import Address

from .models import CropCalendar, Farm

FARM_ADDRESS_TYPE = "farm"


def _reverse_relations():
    """Every foreign key to Address, hidden ones included (an Order
    reservation's addresses have no reverse name)."""
    return [
        field
        for field in Address._meta.get_fields(include_hidden=True)
        if field.auto_created and not field.concrete and field.is_relation
    ]


def used_elsewhere(address, farm):
    """Whether anything but ``farm`` and its own crop calendars uses
    ``address``."""
    for relation in _reverse_relations():
        users = relation.related_model._base_manager.filter(
            **{relation.field.name: address}
        )
        if relation.related_model is Farm:
            users = users.exclude(pk=farm.pk)
        elif relation.related_model is CropCalendar:
            users = users.exclude(crop__farm=farm)
        if users.exists():
            return True
    return False


def change_farm_address(farm, changes, fields):
    """Give ``farm`` its address with ``changes`` applied; sub-fields not in
    ``changes`` keep their old values. Call inside a transaction. The Farm is
    not saved here; its crop calendars on the old address are."""
    old = farm.address
    if old is not None and not used_elsewhere(old, farm):
        for field, value in changes.items():
            setattr(old, field, value)
        old.save(update_fields=list(changes))
        return
    values = {field: getattr(old, field) for field in fields} if old else {}
    values.update(changes)
    farm.address = Address.objects.create(**values, address_type=FARM_ADDRESS_TYPE)
    if old is not None:
        CropCalendar.objects.filter(crop__farm=farm, pickup_address=old).update(
            pickup_address=farm.address
        )


def calendars_left_behind():
    """Crop calendars of active Farms whose pickup address is a Farm address
    that is not their own Farm's current one: left behind by the address edit
    before ticket 30. A calendar's own pickup address (not a Farm address), a
    calendar with none, and Farms with no address are left out."""
    return (
        CropCalendar.objects.filter(
            crop__farm__deleted_at__isnull=True,
            crop__farm__address__isnull=False,
            pickup_address__isnull=False,
            pickup_address__address_type=FARM_ADDRESS_TYPE,
        )
        .exclude(pickup_address=F("crop__farm__address"))
        .select_related("crop__farm")
        .order_by("calendar_id")
    )
