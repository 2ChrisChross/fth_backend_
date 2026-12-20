"""Display tags for the Staff Orders and Money pages (UI refresh ticket 14).

``{% load staff_look %}``, then:

- ``{{ amount|peso }}``: "₱16,000.00" ("-₱50.00" when negative);
- ``{{ quantity|kg }}``: "20 kg", "20.5 kg", "1,200 kg";
- ``{{ moment|when }}``: a ``<time>`` reading "Dec 18, 2026, 8:43 PM" in
  Philippine time; ``{{ day|when }}`` for a date reads "Dec 18, 2026".
  dashboard/when.js turns it into "Today, 8:43 PM" or "Thu, Dec 17" with the
  shared format helper (fthFormat), the one place relative words live;
- ``{{ number|phone }}``: "0917 123 4567" from a stored "+639171234567"
  (any other number as given); keep the stored form in ``tel:`` links;
- ``{{ terms.get_status_display|status }}``: an Order Status as the portals
  write it, "Picked up" (ticket 18);
- ``{% person people user %}``: the Account's name, linked to its Account
  page when there is one (dashboard/people.py). ``label=`` shows another
  name, such as a Mover's, for the same link;
- ``{{ address|place }}``: an address in one line from the parts that are
  set, "12 Rizal St, San Jose, Arayat, Pampanga" or, with no house number
  or street (capstone ticket 46), "San Jose, Arayat, Pampanga";
- ``address|has_map_pin``, ``account|needs_map_pin`` and
  ``request.user|can_add_map_pin`` for the "No map pin" marker and Staff's
  Add map pin form (capstone ticket 48, dashboard/_map_pin.html).

They give the same text as the shared format helper's absolute forms.
"""

import datetime
import re
from decimal import Decimal, InvalidOperation
from functools import partial
from zoneinfo import ZoneInfo

from django import template
from django.utils.html import format_html

from shared import map_pins

register = template.Library()

MANILA = ZoneInfo("Asia/Manila")


def _decimal(value):
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


@register.filter
def status(label):
    """An Order Status as the portals write it: "Picked up", not the
    model's "Picked Up" (ticket 18)."""
    label = str(label)
    return label[:1] + label[1:].lower()


@register.filter
def peso(value):
    number = _decimal(value)
    if number is None:
        return ""
    sign = "-" if number < 0 else ""
    return f"{sign}₱{abs(number):,.2f}"


@register.filter
def kg(value):
    number = _decimal(value)
    if number is None:
        return ""
    text = f"{number:,.2f}"
    if text.endswith(".00"):
        text = text[:-3]
    elif text.endswith("0"):
        text = text[:-1]
    return f"{text} kg"


_MOBILE = re.compile(r"^(?:\+63|0)(9\d{2})(\d{3})(\d{4})$")


@register.filter
def phone(value):
    if value is None or value == "":
        return ""
    found = _MOBILE.match(re.sub(r"[\s-]", "", str(value)))
    return f"0{found[1]} {found[2]} {found[3]}" if found else str(value)


def _clock(moment):
    hour = moment.hour % 12 or 12
    return f"{hour}:{moment.minute:02d} {'AM' if moment.hour < 12 else 'PM'}"


def _day(day):
    return f"{day:%b} {day.day}, {day.year}"


@register.filter
def when(value):
    if not value:
        return ""
    if isinstance(value, datetime.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=datetime.timezone.utc)
        local = value.astimezone(MANILA)
        return format_html(
            '<time datetime="{}" data-format="dateTime">{}, {}</time>',
            value.isoformat(),
            _day(local),
            _clock(local),
        )
    if isinstance(value, datetime.date):
        return format_html(
            '<time datetime="{}" data-format="date">{}</time>',
            value.isoformat(),
            _day(value),
        )
    return value


@register.simple_tag
def person(people, user, label=""):
    if user is None:
        return format_html("{}", label or "-")
    found = people.get(user.pk) if people else None
    name = label or (found.name if found else user.username or f"Account #{user.pk}")
    if found and found.url:
        return format_html('<a href="{}">{}</a>', found.url, name)
    return format_html("{}", name)


PLACE_PARTS = ("street_address", "barangay", "municipality_city", "province")


@register.filter
def place(address):
    if not address:
        return ""
    read = address.get if isinstance(address, dict) else partial(getattr, address)
    parts = (str(read(name, None) or "").strip() for name in PLACE_PARTS)
    return ", ".join(part for part in parts if part)


@register.filter
def lookup(mapping, key):
    """``{% with found=people|lookup:user_id %}``: one entry of a dict."""
    return mapping.get(key) if mapping else None


@register.filter
def has_map_pin(address):
    """``{% if address|has_map_pin %}``: the address has a map pin that reads
    as a point (capstone ticket 48)."""
    return map_pins.has_pin(address)


@register.filter
def needs_map_pin(user):
    """``{% if account|needs_map_pin %}``: a Farm, Business or company of the
    Account still waits for its map pin (capstone ticket 48)."""
    return bool(user) and bool(map_pins.needed_pins(user))


@register.filter
def can_add_map_pin(staff_user):
    """``{% if request.user|can_add_map_pin %}``: may add a missing pin."""
    from dashboard.map_pins import PERMISSIONS
    from dashboard.permissions import has_dashboard_permission

    return has_dashboard_permission(staff_user, PERMISSIONS)
