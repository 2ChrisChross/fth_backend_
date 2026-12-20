"""Staff page for Crop Types (capstone tickets 05 and 01).

Staff name each crop type, choose its category: fruit, vegetable, grain or
legume (paper Delimitation 3), and set its shelf life in days, from which
each harvest's Freshness is estimated (blank: no Freshness). A crop type with
no category cannot be listed by Farmers; the page lists those first, with the
old free-text category the migration could not map. Every change is written
to the audit log.
"""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from farmers.models import CropType
from shared.audit import log_staff_audit_change
from shared.models import AuditLog

from .frame import staff_frame
from .permissions import dashboard_permission_required

PERMISSION = "farmers.manage_crop_types"
FIELDS = ("crop_name", "category", "base_shelf_life_days")
MAX_SHELF_LIFE_DAYS = 365
CATEGORY_LABELS = dict(CropType.Category.choices)


def snapshot(crop_type):
    return {field: getattr(crop_type, field) for field in FIELDS}


def parse(post, crop_type_id):
    """Cleaned values for one crop type, or (None, error)."""
    name = " ".join((post.get("crop_name") or "").split())
    category = (post.get("category") or "").strip() or None
    shelf_life = (post.get("base_shelf_life_days") or "").strip()
    if shelf_life and not (
        shelf_life.isdigit() and 1 <= int(shelf_life) <= MAX_SHELF_LIFE_DAYS
    ):
        return None, (
            f"Shelf life is a whole number of days from 1 to {MAX_SHELF_LIFE_DAYS}"
            ", or blank for no Freshness."
        )
    if not name:
        return None, "Enter the crop type's name."
    if len(name) > 255:
        return None, "The name is too long."
    if category is not None and category not in CATEGORY_LABELS:
        return None, "Choose fruit, vegetable, grain or legume."
    same_name = CropType.objects.filter(crop_name__iexact=name)
    if crop_type_id:
        same_name = same_name.exclude(pk=crop_type_id)
    if same_name.exists():
        return None, f"There is already a crop type called {name}."
    return {
        "crop_name": name,
        "category": category,
        "base_shelf_life_days": int(shelf_life) if shelf_life else None,
    }, None


@never_cache
@dashboard_permission_required(PERMISSION)
def crop_types(request):
    if request.method == "POST":
        error = save_crop_type(request)
        if error:
            messages.error(request, error)
        else:
            messages.success(request, "Crop type saved.")
        return redirect("dashboard_crop_types")
    rows = list(CropType.objects.order_by("crop_name", "crop_type_id"))
    for row in rows:
        row.category_label = CATEGORY_LABELS.get(row.category, "")
    editing = request.GET.get("edit", "")
    return render(
        request,
        "dashboard/crop_types.html",
        {
            "rows": rows,
            "needing": [row for row in rows if row.category is None],
            "editing": next((row for row in rows if str(row.pk) == editing), None),
            "categories": CropType.Category.choices,
            "last_change": AuditLog.objects.filter(target_table="CROP_TYPES")
            .select_related("staff_user")
            .order_by("-created_at", "-log_id")
            .first(),
            "frame": staff_frame(request.user, "crop_types"),
            "section": "crop_types",
        },
    )


@transaction.atomic
def save_crop_type(request):
    """Create or update one crop type (returns the error, if any)."""
    crop_type_id = (request.POST.get("crop_type_id") or "").strip()
    crop_type = None
    if crop_type_id:
        crop_type = (
            CropType.objects.select_for_update().filter(pk=crop_type_id).first()
            if crop_type_id.isdigit()
            else None
        )
        if crop_type is None:
            return "That crop type no longer exists."
    values, error = parse(request.POST, crop_type_id)
    if error:
        return error
    if crop_type is None:
        crop_type = CropType.objects.create(**values)
        log_staff_audit_change(
            staff_user=request.user,
            user=None,
            action_type="CROP_TYPE_CREATED",
            target_table="CROP_TYPES",
            target_id=crop_type.pk,
            new_values=snapshot(crop_type),
            request=request,
        )
        return None
    before = snapshot(crop_type)
    if before == values:
        return None
    for field, value in values.items():
        setattr(crop_type, field, value)
    if crop_type.category is not None:
        crop_type.unmapped_category = ""
    crop_type.save()
    log_staff_audit_change(
        staff_user=request.user,
        user=None,
        action_type="CROP_TYPE_UPDATED",
        target_table="CROP_TYPES",
        target_id=crop_type.pk,
        old_values=before,
        new_values=snapshot(crop_type),
        request=request,
    )
    return None
