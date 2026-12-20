"""Staff page for weight thresholds (capstone ticket 11).

The kg at which a Consolidation Group is a Ready Load, per destination
province, with a default for every other province. Staff set the default,
add or change a province's threshold, or remove one (that province then
uses the default). Every change is written to the audit log, and lowering a
threshold may make groups ready, so Movers are told at once.
"""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from movers.models import WeightThreshold
from movers.ready_loads import announce_after_commit
from shared.audit import log_staff_audit_change
from shared.models import Province

from .frame import staff_frame
from .permissions import dashboard_permission_required

PERMISSION = "logistics.manage_weight_thresholds"
MAX_KG = Decimal("1000000")


def snapshot(threshold):
    return {
        "province": threshold.province or None,
        "threshold_kg": format(threshold.threshold_kg, ".2f"),
    }


def parse_kg(raw):
    try:
        kg = Decimal((raw or "").strip())
    except InvalidOperation:
        return None, "Enter the threshold in kg."
    if not kg.is_finite() or kg <= 0:
        return None, "The threshold must be more than 0 kg."
    if kg >= MAX_KG:
        return None, f"The threshold must be under {MAX_KG:,} kg."
    return kg.quantize(Decimal("0.01")), None


def province_named(raw):
    """The Region III province ``raw`` names, as the catalogue writes it;
    "" for the default; None when it is none of them."""
    name = " ".join((raw or "").split())
    if not name:
        return ""
    return (
        Province.objects.filter(name__iexact=name)
        .values_list("name", flat=True)
        .first()
    )


def audit(request, action, threshold, old_values=None, new_values=None):
    log_staff_audit_change(
        staff_user=request.user,
        user=None,
        action_type=action,
        target_table="WEIGHT_THRESHOLDS",
        target_id=threshold.pk,
        old_values=old_values,
        new_values=new_values,
        request=request,
    )


@transaction.atomic
def save(request):
    """Set the default's or a province's threshold (returns the error)."""
    province = province_named(request.POST.get("province"))
    if province is None:
        return "Choose a Region III province, or leave it empty for the default."
    kg, error = parse_kg(request.POST.get("threshold_kg"))
    if error:
        return error
    threshold = (
        WeightThreshold.objects.select_for_update().filter(province=province).first()
    )
    if threshold is None:
        threshold = WeightThreshold.objects.create(
            province=province, threshold_kg=kg, updated_by=request.user
        )
        audit(
            request,
            "WEIGHT_THRESHOLD_CREATED",
            threshold,
            new_values=snapshot(threshold),
        )
    elif threshold.threshold_kg != kg:
        before = snapshot(threshold)
        threshold.threshold_kg = kg
        threshold.updated_by = request.user
        threshold.save(update_fields=["threshold_kg", "updated_by", "updated_at"])
        audit(
            request,
            "WEIGHT_THRESHOLD_UPDATED",
            threshold,
            old_values=before,
            new_values=snapshot(threshold),
        )
    # A lower threshold may make groups Ready Loads now.
    announce_after_commit()
    return None


@transaction.atomic
def remove(request):
    raw = (request.POST.get("remove") or "").strip()
    threshold = (
        WeightThreshold.objects.select_for_update().filter(pk=raw).first()
        if raw.isdigit()
        else None
    )
    if threshold is None:
        return "That weight threshold no longer exists."
    if not threshold.province:
        return "The default cannot be removed; change it instead."
    audit(
        request, "WEIGHT_THRESHOLD_DELETED", threshold, old_values=snapshot(threshold)
    )
    threshold.delete()
    announce_after_commit()
    return None


@never_cache
@dashboard_permission_required(PERMISSION)
def weight_thresholds(request):
    if request.method == "POST":
        if request.POST.get("remove"):
            error, done = remove(request), "Weight threshold removed."
        else:
            error, done = save(request), "Weight threshold saved."
        if error:
            messages.error(request, error)
        else:
            messages.success(request, done)
        return redirect("dashboard_weight_thresholds")
    rows = list(WeightThreshold.objects.select_related("updated_by"))
    default = next((row for row in rows if not row.province), None)
    editing = request.GET.get("edit", "")
    return render(
        request,
        "dashboard/weight_thresholds.html",
        {
            "default": default,
            "provinces": [row for row in rows if row.province],
            "editing": next((row for row in rows if str(row.pk) == editing), None),
            "province_names": Province.objects.order_by("name").values_list(
                "name", flat=True
            ),
            "frame": staff_frame(request.user, "weight_thresholds"),
            "section": "weight_thresholds",
        },
    )
