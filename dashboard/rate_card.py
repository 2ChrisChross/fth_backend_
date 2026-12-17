"""Staff page for the Delivery Fee Rate Card (ticket 15, ADR 0004).

Each band: an Order up to its maximum weight costs base fee + per-km rate x
road distance. Every change is written to the audit log. Changes apply to new
quotes and to Orders the Farmer has not accepted yet; accepted Orders keep the
fee fixed at acceptance.
"""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from businesses.models import RateCardBand
from businesses.order_core import money
from shared.audit import log_staff_audit_change

from .frame import staff_frame
from .permissions import dashboard_permission_required

FIELDS = ("max_weight_kg", "base_fee", "per_km_rate")
PERMISSION = "businesses.manage_rate_card"
MAX_BAND_WEIGHT = 1_000_000
# Bands whose weight changes are parked here during a save, above any real
# weight, so swapping two weights never trips the unique constraint.
PARKING_WEIGHT = 90_000_000


def snapshot(band):
    return {field: str(getattr(band, field)) for field in FIELDS}


def parse_band(post, prefix):
    """Decimal values for one row, or (None, error). Blank row -> (None, None)."""
    raw = {field: (post.get(f"{prefix}{field}") or "").strip() for field in FIELDS}
    if not any(raw.values()):
        return None, None
    try:
        values = {field: Decimal(raw[field]) for field in FIELDS}
    except InvalidOperation:
        return None, "Every value must be a number."
    if not all(value.is_finite() for value in values.values()):
        return None, "Every value must be a number."
    if values["max_weight_kg"] <= 0:
        return None, "Maximum weight must be more than 0 kg."
    if values["max_weight_kg"] >= MAX_BAND_WEIGHT:
        return None, f"Maximum weight must be under {MAX_BAND_WEIGHT:,} kg."
    if values["base_fee"] < 0 or values["per_km_rate"] < 0:
        return None, "Fees cannot be negative."
    if any(abs(value) >= Decimal("100000000") for value in values.values()):
        return None, "A value is too large."
    # Rounded half-up to centavos, like every money field.
    return {k: money(v) for k, v in values.items()}, None


@never_cache
@dashboard_permission_required(PERMISSION)
def rate_card(request):
    if request.method == "POST":
        error = save_rate_card(request)
        if error:
            messages.error(request, error)
        else:
            messages.success(request, "Rate Card saved.")
        return redirect("dashboard_rate_card")
    return render(
        request,
        "dashboard/rate_card.html",
        {
            "bands": RateCardBand.objects.order_by("max_weight_kg"),
            "frame": staff_frame(request.user, "rate_card"),
            "section": "rate_card",
        },
    )


@transaction.atomic
def save_rate_card(request):
    """Validate and save the whole Rate Card, or nothing (returns the error).

    The bands are read with a row lock inside the transaction, so two Staff
    saving at once take turns, and each audit entry's "before" values are
    the ones this save actually replaced (ticket 27).
    """
    bands = list(RateCardBand.objects.select_for_update().order_by("max_weight_kg"))
    post = request.POST
    updates, deletions = [], []
    for band in bands:
        if post.get(f"delete_{band.pk}"):
            deletions.append(band)
            continue
        values, error = parse_band(post, f"band_{band.pk}_")
        if error:
            return f"Band up to {band.max_weight_kg} kg: {error}"
        if values is None:
            return "Every band needs a weight, base fee and per-km rate."
        updates.append((band, values))
    new_values, error = parse_band(post, "new_")
    if error:
        return f"New band: {error}"
    weights = [values["max_weight_kg"] for _, values in updates]
    if new_values:
        weights.append(new_values["max_weight_kg"])
    if len(weights) != len(set(weights)):
        return "Two bands cannot have the same maximum weight."
    if not weights:
        return "The Rate Card needs at least one band."

    for band in deletions:
        log_staff_audit_change(
            staff_user=request.user,
            user=None,
            action_type="RATE_CARD_BAND_DELETED",
            target_table="RATE_CARD_BANDS",
            target_id=band.pk,
            old_values=snapshot(band),
            request=request,
        )
        band.delete()
    changed = [
        (band, values)
        for band, values in updates
        if any(getattr(band, f) != values[f] for f in FIELDS)
    ]
    for band, values in changed:
        if band.max_weight_kg != values["max_weight_kg"]:
            RateCardBand.objects.filter(pk=band.pk).update(
                max_weight_kg=PARKING_WEIGHT + band.pk
            )
    for band, values in changed:
        before = snapshot(band)
        for field, value in values.items():
            setattr(band, field, value)
        band.save()
        log_staff_audit_change(
            staff_user=request.user,
            user=None,
            action_type="RATE_CARD_BAND_UPDATED",
            target_table="RATE_CARD_BANDS",
            target_id=band.pk,
            old_values=before,
            new_values=snapshot(band),
            request=request,
        )
    if new_values:
        band = RateCardBand.objects.create(**new_values)
        log_staff_audit_change(
            staff_user=request.user,
            user=None,
            action_type="RATE_CARD_BAND_CREATED",
            target_table="RATE_CARD_BANDS",
            target_id=band.pk,
            new_values=snapshot(band),
            request=request,
        )
    return None
