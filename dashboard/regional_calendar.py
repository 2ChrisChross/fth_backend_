"""Staff page for a crop type's regional crop calendar (capstone ticket 08).

Each season: the area of Central Luzon, the months the crop type is usually
planted (optional), harvested and available (optional: the harvest months
otherwise), a note and a source. Farmers read it when planning; Buyers see
the season of a Preorder's harvest. Informational only. Every change is
written to the audit log.
"""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache

from farmers.models import CropType, RegionalSeason
from farmers.regional_calendar import (
    DISCLAIMER,
    MONTHS,
    season_data,
    seasons_of,
)
from shared.audit import log_staff_audit_change

from .frame import staff_frame
from .permissions import dashboard_permission_required

PERMISSION = "farmers.manage_crop_types"
MONTH_PAIRS = (
    ("planting", "planting", False),
    ("harvest", "harvest", True),
    ("available", "availability", False),
)
FIELDS = (
    "crop_type_id",
    "area",
    "planting_from_month",
    "planting_to_month",
    "harvest_from_month",
    "harvest_to_month",
    "available_from_month",
    "available_to_month",
    "note",
    "source",
)


def snapshot(season):
    return {field: getattr(season, field) for field in FIELDS}


def month(post, name):
    value = (post.get(name) or "").strip()
    if value.isdigit() and 1 <= int(value) <= 12:
        return int(value)
    return None if not value else "bad"


def parse(post):
    """Cleaned values for one season, or (None, error)."""
    values = {"area": " ".join((post.get("area") or "").split())}
    if not values["area"]:
        return None, "Enter the area, for example Pampanga or Central Luzon."
    for prefix, words, required in MONTH_PAIRS:
        first = month(post, f"{prefix}_from_month")
        last = month(post, f"{prefix}_to_month")
        if "bad" in (first, last) or (required and (first is None or last is None)):
            return None, f"Choose the {words} months."
        if (first is None) != (last is None):
            return None, f"Choose both {words} months, or neither."
        values[f"{prefix}_from_month"] = first
        values[f"{prefix}_to_month"] = last
    values["note"] = (post.get("note") or "").strip()
    values["source"] = " ".join((post.get("source") or "").split())
    if not values["source"]:
        return None, "Enter the source, for example DA Region III."
    if len(values["area"]) > 255 or len(values["source"]) > 255:
        return None, "The area or source is too long."
    if len(values["note"]) > 1000:
        return None, "The note is too long."
    return values, None


@never_cache
@dashboard_permission_required(PERMISSION)
def regional_calendar(request, crop_type_id):
    crop_type = get_object_or_404(CropType.objects.approved(), pk=crop_type_id)
    if request.method == "POST":
        if request.POST.get("delete"):
            error, done = delete(request, crop_type), "Season deleted."
        else:
            error, done = save(request, crop_type), "Season saved."
        if error:
            messages.error(request, error)
        else:
            messages.success(request, done)
        return redirect("dashboard_regional_calendar", crop_type_id=crop_type.pk)
    seasons = list(seasons_of(crop_type.pk))
    rows = [(season, season_data(season, crop_type.crop_name)) for season in seasons]
    editing = request.GET.get("edit", "")
    return render(
        request,
        "dashboard/regional_calendar.html",
        {
            "crop_type": crop_type,
            "rows": rows,
            "editing": next((s for s in seasons if str(s.pk) == editing), None),
            "months": list(enumerate(MONTHS, start=1)),
            "disclaimer": DISCLAIMER,
            "frame": staff_frame(request.user, "crop_types"),
            "section": "crop_types",
        },
    )


def audit(request, action, season, old_values=None, new_values=None):
    log_staff_audit_change(
        staff_user=request.user,
        user=None,
        action_type=action,
        target_table="REGIONAL_CROP_SEASONS",
        target_id=season.pk,
        old_values=old_values,
        new_values=new_values,
        request=request,
    )


def own_season(crop_type, raw_id):
    raw_id = (raw_id or "").strip()
    if not raw_id.isdigit():
        return None
    return (
        RegionalSeason.objects.select_for_update()
        .filter(pk=raw_id, crop_type=crop_type)
        .first()
    )


@transaction.atomic
def save(request, crop_type):
    season = None
    if request.POST.get("season_id"):
        season = own_season(crop_type, request.POST.get("season_id"))
        if season is None:
            return "That season no longer exists."
    values, error = parse(request.POST)
    if error:
        return error
    if season is None:
        season = RegionalSeason.objects.create(crop_type=crop_type, **values)
        audit(request, "REGIONAL_SEASON_CREATED", season, new_values=snapshot(season))
        return None
    before = snapshot(season)
    for field, value in values.items():
        setattr(season, field, value)
    if snapshot(season) != before:
        season.save()
        audit(
            request,
            "REGIONAL_SEASON_UPDATED",
            season,
            old_values=before,
            new_values=snapshot(season),
        )
    return None


@transaction.atomic
def delete(request, crop_type):
    season = own_season(crop_type, request.POST.get("delete"))
    if season is None:
        return "That season no longer exists."
    before = snapshot(season)
    audit(request, "REGIONAL_SEASON_DELETED", season, old_values=before)
    season.delete()
    return None
