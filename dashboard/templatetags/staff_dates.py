"""Dates on the server-rendered Staff pages, in the shared format
(shared/static/shared/format.js): "Today", "Tomorrow", "Yesterday",
"Sat, Dec 19" within a week either way, otherwise "Dec 19, 2026"; times
"2:30 PM". Shown in Philippine time whatever the server's zone.

{% load staff_dates %}{{ value|day }} · {{ value|when }}
"""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from django import template
from django.utils import timezone

register = template.Library()
MANILA = ZoneInfo("Asia/Manila")


def _local(value):
    if isinstance(value, datetime):
        if timezone.is_naive(value):
            # Like staff_look.when: a naive value is UTC, as stored.
            value = timezone.make_aware(value, UTC)
        return value.astimezone(MANILA)
    return value


def _today():
    return timezone.now().astimezone(MANILA).date()


@register.filter
def day(value, today=None):
    if value in (None, ""):
        return ""
    value = _local(value)
    the_day = value.date() if isinstance(value, datetime) else value
    if not isinstance(the_day, date):
        return str(value)
    today = today or _today()
    offset = (the_day - today).days
    if offset == 0:
        return "Today"
    if offset == 1:
        return "Tomorrow"
    if offset == -1:
        return "Yesterday"
    if -7 < offset < 7:
        return f"{the_day:%a}, {the_day:%b} {the_day.day}"
    return f"{the_day:%b} {the_day.day}, {the_day.year}"


@register.filter
def clock(value):
    if not isinstance(value, datetime):
        return ""
    value = _local(value)
    hour = value.hour % 12 or 12
    return f"{hour}:{value:%M} {'AM' if value.hour < 12 else 'PM'}"


@register.filter
def when(value, today=None):
    """A date-time as "Today, 2:30 PM" or "Dec 1, 2026, 9:00 AM"."""
    if not isinstance(value, datetime):
        return day(value, today)
    return f"{day(value, today)}, {clock(value)}"
