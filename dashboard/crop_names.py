"""Staff page for the crop names Farmers may text (capstone ticket 17).

``LIST <crop> <kg> <price>`` by SMS finds the crop type by its own name or by
one of these other names ("kamatis" for Tomato). Names are kept lower case and
match without regard to case; a name may belong to one crop type only, and
never repeats a crop type's own name. Every change is in the audit log.
"""

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from farmers.models import CropAlias, CropType
from shared.audit import log_staff_audit_change

from .frame import staff_frame
from .permissions import dashboard_permission_required

PERMISSION = "farmers.manage_crop_aliases"


def audit(request, action, alias):
    log_staff_audit_change(
        request.user,
        None,
        action,
        "CROP_ALIASES",
        alias.pk,
        new_values={"alias": alias.alias, "crop_type_id": alias.crop_type_id},
        request=request,
    )


def add_name(request):
    name = " ".join(request.POST.get("alias", "").split()).lower()
    crop_type = (
        CropType.objects.approved()
        .filter(pk=request.POST.get("crop_type") or 0)
        .first()
    )
    if crop_type is None or not name:
        return "Choose a crop and type a name."
    if len(name) > CropAlias._meta.get_field("alias").max_length:
        return "That name is too long."
    if CropType.objects.approved().filter(crop_name__iexact=name).exists():
        return f"“{name}” is already a crop's own name."
    try:
        with transaction.atomic():
            alias = CropAlias.objects.create(alias=name, crop_type=crop_type)
            audit(request, "CROP_ALIAS_ADDED", alias)
    except IntegrityError:
        return f"“{name}” is already a name for a crop."
    messages.success(
        request, f"Farmers can now text “{name}” for {crop_type.crop_name}."
    )
    return None


@transaction.atomic
def remove_name(request):
    alias = CropAlias.objects.filter(pk=request.POST.get("delete") or 0).first()
    if alias is None:
        return "That name was already removed."
    audit(request, "CROP_ALIAS_REMOVED", alias)
    alias.delete()
    messages.success(request, f"Removed “{alias.alias}”.")
    return None


@never_cache
@dashboard_permission_required(PERMISSION)
def crop_names(request):
    if request.method == "POST":
        error = remove_name(request) if "delete" in request.POST else add_name(request)
        if error:
            messages.error(request, error)
        return redirect("dashboard_crop_names")
    # Only approved crop types: a Proposed one has no names yet (ticket 43).
    crop_types = (
        CropType.objects.approved()
        .prefetch_related("aliases")
        .order_by("crop_name", "pk")
    )
    return render(
        request,
        "dashboard/crop_names.html",
        {
            "crop_types": crop_types,
            "frame": staff_frame(request.user, "crop_names"),
            "section": "crop_names",
        },
    )
