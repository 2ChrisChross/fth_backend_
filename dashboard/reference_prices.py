"""Staff page for Reference Prices (capstone ticket 03).

Staff record what a crop type sold for (low and high price per kg) at a
market or area on a day, and where they read it (for example the Department
of Agriculture's Bantay Presyo, entered by hand). Farmers see the latest one
for their Crop's type beside the cost-based suggestion. Staff may edit a
price or retire it; nothing is deleted, so the history stays. Every change
is written to the audit log.
"""

from datetime import date
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from farmers.models import CropType, ReferencePrice
from farmers.reference_prices import in_use, is_old
from shared.audit import log_staff_audit_change

from .frame import staff_frame
from .permissions import dashboard_permission_required

PERMISSION = "farmers.manage_reference_prices"
FIELDS = (
    "crop_type_id",
    "low_price_per_kg",
    "high_price_per_kg",
    "market",
    "observed_on",
    "source",
)
HISTORY_SIZE = 50
MAX_PRICE = Decimal("100000000")


def snapshot(price):
    values = {field: getattr(price, field) for field in FIELDS}
    values["low_price_per_kg"] = format(price.low_price_per_kg, ".2f")
    values["high_price_per_kg"] = format(price.high_price_per_kg, ".2f")
    values["observed_on"] = price.observed_on.isoformat()
    return values


def parse(post):
    """Cleaned values for one Reference Price, or (None, error)."""
    crop_type_id = (post.get("crop_type_id") or "").strip()
    if (
        not crop_type_id.isdigit()
        or not CropType.objects.approved().filter(pk=crop_type_id).exists()
    ):
        return None, "Choose a crop type."
    try:
        low = Decimal((post.get("low_price_per_kg") or "").strip())
        high = Decimal((post.get("high_price_per_kg") or "").strip())
    except InvalidOperation:
        return None, "Prices must be numbers."
    if not (low.is_finite() and high.is_finite()):
        return None, "Prices must be numbers."
    if low < 0 or high < 0:
        return None, "Prices cannot be negative."
    if low >= MAX_PRICE or high >= MAX_PRICE:
        return None, "A price is too large."
    low, high = low.quantize(Decimal("0.01")), high.quantize(Decimal("0.01"))
    if high < low:
        return None, "The high price cannot be below the low price."
    market = " ".join((post.get("market") or "").split())
    source = " ".join((post.get("source") or "").split())
    if not market:
        return None, "Enter the market or area the prices are from."
    if not source:
        return None, "Enter the source, for example DA Bantay Presyo."
    if len(market) > 255 or len(source) > 255:
        return None, "The market or source is too long."
    try:
        observed_on = date.fromisoformat((post.get("observed_on") or "").strip())
    except ValueError:
        return None, "Enter the date it was observed."
    if observed_on > timezone.localdate():
        return None, "The date it was observed cannot be in the future."
    return {
        "crop_type_id": int(crop_type_id),
        "low_price_per_kg": low,
        "high_price_per_kg": high,
        "market": market,
        "observed_on": observed_on,
        "source": source,
    }, None


@never_cache
@dashboard_permission_required(PERMISSION)
def reference_prices(request):
    if request.method == "POST":
        if request.POST.get("retire"):
            error, done = retire(request), "Reference Price retired."
        else:
            error, done = save(request), "Reference Price saved."
        if error:
            messages.error(request, error)
        else:
            messages.success(request, done)
        return redirect("dashboard_reference_prices")
    prices = list(in_use().select_related("crop_type"))
    latest = {}
    for price in prices:
        latest.setdefault(price.crop_type_id, price)
    current = sorted(
        latest.values(), key=lambda price: (price.crop_type.crop_name or "").lower()
    )
    shown = {price.pk for price in current}
    history = [price for price in prices if price.pk not in shown]
    history += list(
        ReferencePrice.objects.filter(retired_at__isnull=False)
        .select_related("crop_type", "retired_by")
        .order_by("-retired_at")[:HISTORY_SIZE]
    )
    history.sort(key=lambda price: (price.observed_on, price.pk), reverse=True)
    today = timezone.localdate()
    for price in current:
        price.old = is_old(price, today)
    editing = request.GET.get("edit", "")
    return render(
        request,
        "dashboard/reference_prices.html",
        {
            "current": current,
            "history": history[:HISTORY_SIZE],
            "editing": next(
                (price for price in prices if str(price.pk) == editing), None
            ),
            "crop_types": CropType.objects.approved().order_by(
                "crop_name", "crop_type_id"
            ),
            "old_after_days": settings.REFERENCE_PRICE_OLD_AFTER_DAYS,
            "today": today,
            "frame": staff_frame(request.user, "reference_prices"),
            "section": "reference_prices",
        },
    )


def audit(request, action, price, old_values=None):
    log_staff_audit_change(
        staff_user=request.user,
        user=None,
        action_type=action,
        target_table="REFERENCE_PRICES",
        target_id=price.pk,
        old_values=old_values,
        new_values=snapshot(price),
        request=request,
    )


@transaction.atomic
def save(request):
    """Record a new Reference Price or edit one in use (returns the error)."""
    price_id = (request.POST.get("reference_price_id") or "").strip()
    price = None
    if price_id:
        price = (
            ReferencePrice.objects.select_for_update()
            .filter(pk=price_id, retired_at__isnull=True)
            .first()
            if price_id.isdigit()
            else None
        )
        if price is None:
            return "That Reference Price is retired or no longer exists."
    values, error = parse(request.POST)
    if error:
        return error
    if price is None:
        price = ReferencePrice.objects.create(**values, created_by=request.user)
        audit(request, "REFERENCE_PRICE_CREATED", price)
        return None
    before = snapshot(price)
    for field, value in values.items():
        setattr(price, field, value)
    if snapshot(price) != before:
        price.save()
        audit(request, "REFERENCE_PRICE_UPDATED", price, old_values=before)
    return None


@transaction.atomic
def retire(request):
    price_id = (request.POST.get("retire") or "").strip()
    price = (
        ReferencePrice.objects.select_for_update()
        .filter(pk=price_id, retired_at__isnull=True)
        .first()
        if price_id.isdigit()
        else None
    )
    if price is None:
        return "That Reference Price is already retired or no longer exists."
    price.retired_at = timezone.now()
    price.retired_by = request.user
    price.save(update_fields=["retired_at", "retired_by"])
    audit(request, "REFERENCE_PRICE_RETIRED", price, old_values=snapshot(price))
    return None
