"""Map pins (capstone ticket 48): registering without one, adding it later,
and what waits for it.

An address's map pin is ``ADDRESSES.gps_coordinates``, "lat, lng". An
address has a pin when that text reads as a point (``has_pin``); anything
else (empty, NULL, or the region text the oldest registrations stored) is no
pin. Nothing ever guesses a point for an address without one.

**Skipping it.** A registration may leave a pin out only by saying so: next
to every pin field, ``no_pin: true`` (``personal_no_pin`` / ``farm_no_pin``
for the Farmer's flat fields). The province, town and barangay are still
checked against Region III. Leaving the pin out without ``no_pin`` is refused
as before, and so is sending both.

**What waits for a pin.** Only what needs a distance (the owner, 2026-12-20):
a Farm without one can't be listed (``farmers.marketplace``); a Business
without one gets no Delivery quote, while Buyer Pickup works
(``businesses.delivery_fees``); a Mover without one can't filter Open
Deliveries by the straight-line distance from its address
(``movers.open_delivery_filters``). ``needed_pins`` lists the addresses an
Account still has to pin.

**Adding it later.** ``add_pin`` puts a pin on an address that has none: the
Account holder through ``map-pins/`` (``shared.map_pin_api``), or Staff from
the Farmer and Account pages, with a reason, audited.
"""

from typing import NamedTuple

from django.db import transaction

from dashboard.region3 import locate_point, parse_coordinates

from .audit import log_staff_audit_change
from .models import Address
from .routing import RoutingError, parse_gps

NO_PIN = "no_pin"
TRUE_WORDS = {"true", "1", "on", "yes"}
BOTH = "Send a map pin or no_pin, not both."
ALREADY_PINNED = "This address already has a map pin."
FARM_HOLD = "Add a map pin to this Farm before listing it."


def skipped(value):
    """True only for an explicit yes: JSON true, or "true", "1", "on" or
    "yes" from a form. Anything else (missing, false, blank) is no skip."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().casefold() in TRUE_WORDS
    return value == 1 and not isinstance(value, float)


def blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def has_pin(address):
    """True when the address's map pin reads as a point."""
    if address is None:
        return False
    try:
        parse_gps(address.gps_coordinates)
    except RoutingError:
        return False
    return True


class NeededPin(NamedTuple):
    """An address that needs a pin for something and has none."""

    kind: str  # "farm", "business" or "company"
    address: Address
    label: str  # how the holder knows it
    farm_id: int | None = None

    def data(self):
        return {
            "kind": self.kind,
            "address_id": self.address.pk,
            "label": self.label,
            "farm_id": self.farm_id,
            "needed_for": NEEDED_FOR[self.kind],
        }


NEEDED_FOR = {
    "farm": "listing this Farm",
    "business": "a Delivery Fee to your Business",
    "company": "filtering Open Deliveries by distance",
}


def farm_label(farm):
    return farm.farm_name or f"Farm {farm.pk}"


def needed_pins(user):
    """The addresses of ``user``'s Account that need a map pin and have
    none: each Farm (Farmer), the Business (Buyer), the company (Mover)."""
    from businesses.delivery_fees import business_address
    from farmers.models import Farm
    from movers.models import Mover

    needed = [
        NeededPin("farm", farm.address, farm_label(farm), farm.pk)
        for farm in Farm.objects.filter(user=user, deleted_at__isnull=True)
        .select_related("address")
        .order_by("farm_id")
        if farm.address is not None and not has_pin(farm.address)
    ]
    business = business_address(user)
    if business is not None and not has_pin(business):
        needed.append(NeededPin("business", business, "Your Business address"))
    mover = (
        Mover.objects.filter(user=user, date_time_deleted__isnull=True)
        .select_related("address")
        .first()
    )
    if mover is not None and mover.address is not None and not has_pin(mover.address):
        needed.append(NeededPin("company", mover.address, "Your company address"))
    return needed


def account_addresses(user):
    """Every address of the Account a pin can be added to, with what it is:
    the home address and the ones ``needed_pins`` looks at."""
    from businesses.models import BulkBuyer
    from farmers.models import Farm
    from movers.models import Mover

    rows = []
    if user.personal_address is not None:
        rows.append(("home", user.personal_address, "Your home address", None))
    for farm in (
        Farm.objects.filter(user=user, deleted_at__isnull=True, address__isnull=False)
        .select_related("address")
        .order_by("farm_id")
    ):
        rows.append(("farm", farm.address, farm_label(farm), farm.pk))
    for business in (
        BulkBuyer.objects.filter(
            user=user, date_time_deleted__isnull=True, address__isnull=False
        )
        .select_related("address")
        .order_by("business_id")
    ):
        rows.append(("business", business.address, "Your Business address", None))
    for mover in Mover.objects.filter(
        user=user, date_time_deleted__isnull=True, address__isnull=False
    ).select_related("address"):
        rows.append(("company", mover.address, "Your company address", None))
    needed = {item.address.pk for item in needed_pins(user)}
    seen = set()
    addresses = []
    for kind, address, label, farm_id in rows:
        if address.pk in seen:
            continue
        seen.add(address.pk)
        addresses.append(
            {
                "kind": kind,
                "address_id": address.pk,
                "label": label,
                "farm_id": farm_id,
                "place": ", ".join(
                    part
                    for part in (
                        address.barangay,
                        address.municipality_city,
                        address.province,
                    )
                    if part
                ),
                "has_pin": has_pin(address),
                "needed": address.pk in needed,
            }
        )
    return addresses


class PinError(Exception):
    """The pin can't be added; the message says why and is safe to show."""


def pin_problem(address, gps):
    """Why ``gps`` ("lat, lng") can't be this address's pin, or None. The
    pin must fall in the address's own barangay, town and province."""
    try:
        parts = str(gps or "").split(",")
        if len(parts) != 2:
            raise ValueError
        latitude, longitude = parse_coordinates(*(part.strip() for part in parts))
    except ValueError:
        return "Give the pin as latitude, longitude, like 15.75999, 121.56087."
    result = locate_point(latitude, longitude)
    if result["status"] == "outside":
        return "The pin is outside Region III."
    if result["status"] != "matched":
        return "The pin's barangay cannot be determined reliably. Choose another pin."
    stored = (address.barangay, address.municipality_city, address.province)
    found = (result["barangay"], result["municipality_city"], result["province"])
    if tuple((part or "").strip() for part in stored) != found:
        return (
            f"The pin is in {', '.join(found)}, but this address is in "
            f"{', '.join(part or '?' for part in stored)}. Put the pin at the "
            "address, or ask Farm to Home to correct the address."
        )
    return None


@transaction.atomic
def add_pin(address, gps, staff_user=None, reason="", request=None):
    """Put the pin ``gps`` on ``address``, which has none. Staff give a
    reason, and the change is audited on the Account. Raises PinError."""
    address = Address.objects.select_for_update().get(pk=address.pk)
    if has_pin(address):
        raise PinError(ALREADY_PINNED)
    if problem := pin_problem(address, gps):
        raise PinError(problem)
    parts = [part.strip() for part in str(gps).split(",")]
    latitude, longitude = parse_coordinates(*parts)
    old = address.gps_coordinates
    address.gps_coordinates = f"{latitude:.7f}, {longitude:.7f}"
    address.save(update_fields=["gps_coordinates"])
    if staff_user is not None:
        log_staff_audit_change(
            staff_user=staff_user,
            user=owner_of(address),
            action_type="MAP_PIN_ADDED",
            target_table="ADDRESSES",
            target_id=address.pk,
            old_values={"gps_coordinates": old},
            new_values={"gps_coordinates": address.gps_coordinates, "reason": reason},
            request=request,
        )
    return address


def owner_of(address):
    """The Account whose address this is, or None."""
    from businesses.models import BulkBuyer
    from farmers.models import Farm
    from movers.models import Mover
    from shared.models import User

    user = User.objects.filter(personal_address=address).first()
    if user is not None:
        return user
    for model in (Farm, BulkBuyer, Mover):
        row = model.objects.filter(address=address).select_related("user").first()
        if row is not None:
            return row.user
    return None


def reminder_body(needed):
    """What the "Add your map pin" notification says, from ``needed_pins``."""
    farms = [item.label for item in needed if item.kind == "farm"]
    lines = []
    if farms:
        names = ", ".join(farms)
        verb, it = ("has", "it") if len(farms) == 1 else ("have", "they")
        lines.append(
            f"{names} {verb} no map pin yet, so {it} can't be listed. Add it with "
            '"Add map pin" in the app when your signal is better, or call Farm to '
            "Home and Staff will add it."
        )
    if any(item.kind == "business" for item in needed):
        lines.append(
            "Your Business address has no map pin yet, so you can only use Buyer "
            'Pickup. Add it with "Add map pin" in the app to get Delivery Fees.'
        )
    if any(item.kind == "company" for item in needed):
        lines.append(
            "Your company address has no map pin yet, so Open Deliveries can't be "
            'filtered by the distance from it. Add it with "Add map pin" in the app.'
        )
    return " ".join(lines)


def remind_missing_pins(user):
    """Tell ``user`` once, in the app (and by text for an SMS-only Farmer's
    Farm), which needed map pins are still missing. Called when the Account
    becomes Verified. Returns the notification, or None."""
    from .models import Notification
    from .notifications import Kind, notify

    needed = needed_pins(user)
    if not needed:
        return None
    if Notification.objects.filter(user=user, kind=Kind.MAP_PIN_MISSING).exists():
        return None
    return notify(
        user,
        Kind.MAP_PIN_MISSING,
        "Add your map pin",
        reminder_body(needed),
        {"needed": [item.data() for item in needed]},
    )
