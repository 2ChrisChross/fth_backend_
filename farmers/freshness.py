"""Freshness: how fresh a Crop's harvest is likely to be (capstone ticket 01).

An estimate from the harvest time and the crop type's shelf life, never proof
of quality (paper Delimitation 6). Days are Philippine days, whatever the
server's or the device's zone.

- The best-before day is the harvest's Philippine day plus the shelf life in
  days; the Crop's ``expires_at`` is the start of that day (00:00 in Manila).
  From then the harvest is ``past``, and the Buyer's v3 feed no longer
  offers it.
- A harvest starts when the Farmer enters stock for a Crop that has none,
  or reports the Crop Stage harvesting or ready for delivery
  (``record_harvest``). It starts once per harvest: entering stock after
  reporting the stage keeps the harvest time, and only stock entered after
  the last harvest's stock ran out starts a new one.
- ``days_left`` counts the days from today to the best-before day (0 once
  past). A harvest is ``use_soon`` in the last third of its shelf life
  (``days_left`` at most a third of the shelf life), ``fresh`` before that.
"""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

MANILA = ZoneInfo("Asia/Manila")
FRESH = "fresh"
USE_SOON = "use_soon"
PAST = "past"


def manila_day(moment):
    return timezone.localtime(moment, MANILA).date()


def best_before_for(harvested_at, shelf_life_days):
    """The Crop's ``expires_at``: 00:00 in Manila on the best-before day, or
    None without a harvest time or a shelf life."""
    if harvested_at is None or not shelf_life_days or shelf_life_days <= 0:
        return None
    day = manila_day(harvested_at) + timedelta(days=shelf_life_days)
    return datetime.combine(day, time.min, tzinfo=MANILA)


def freshness(harvested_at, expires_at, now=None):
    """``{harvested_at, best_before, days_left, level}``, or None when there
    is no harvest time or no best-before day."""
    if harvested_at is None or expires_at is None:
        return None
    today = manila_day(now or timezone.now())
    best_before = manila_day(expires_at)
    shelf_life = (best_before - manila_day(harvested_at)).days
    days_left = (best_before - today).days
    if days_left <= 0:
        level = PAST
    elif days_left * 3 <= shelf_life:
        level = USE_SOON
    else:
        level = FRESH
    return {
        "harvested_at": harvested_at,
        "best_before": best_before,
        "days_left": max(days_left, 0),
        "level": level,
    }


def record_harvest(crop, *, stock_entered, now=None):
    """Start the Crop's harvest, or keep the one under way; the caller saves
    ``harvested_at``, ``expires_at`` and ``stock_entered_at``.

    ``stock_entered``: the Farmer entered stock for a Crop with none (rather
    than reporting the Crop Stage).
    """
    now = now or timezone.now()
    has_stock = bool(crop.available_stock_kg and crop.available_stock_kg > 0)
    sold_out = crop.stock_entered_at is not None and (stock_entered or not has_stock)
    if crop.harvested_at is None or sold_out:
        crop.harvested_at = now
        crop.stock_entered_at = None
    if stock_entered:
        crop.stock_entered_at = now
    shelf_life = crop.crop_type.base_shelf_life_days if crop.crop_type else None
    crop.expires_at = best_before_for(crop.harvested_at, shelf_life)


def crop_freshness(crop, now=None):
    return freshness(crop.harvested_at, crop.expires_at, now=now)
