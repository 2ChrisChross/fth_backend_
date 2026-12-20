"""Staff page for Crop Types and Produce Categories (capstone tickets 05, 01,
24 and 25).

Staff name each crop type, choose its Produce Category and set its shelf life
in days, from which each harvest's Freshness is estimated (blank: no
Freshness). Beside the shelf life they see a suggestion from published
trials, with its source (farmers/shelf_life_reference.py, ticket 24); it is
never filled in for them. A crop type with no category cannot be listed by
Farmers; the page lists those first, with the old free-text category the
migration could not map.

The same page keeps the Produce Categories (ticket 25): fruit, vegetable,
grain and legume are seeded, and Staff may add more, rename one or retire it.
A retired category takes no new Listings and is no longer offered for a crop
type; the crop types already in it keep it, and Listings already up stay. A
category in use is never deleted. Every change is written to the audit log.

Farmers' Proposed Crop Types (ticket 43) wait in a queue on the same page.
Staff approve one (confirming or changing its name and category, and setting
its shelf life beside the suggestion), reject it with a reason, or match it
to an existing crop type. Only approved crop types are listed and edited
here; the rules are in farmers/crop_type_proposals.py.
"""

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.cache import never_cache

from farmers import crop_type_proposals
from farmers.models import CropType, ProduceCategory
from farmers.produce_categories import active_choices
from farmers.shelf_life_reference import crop_type_suggestion
from shared.audit import log_staff_audit_change
from shared.models import AuditLog

from .frame import staff_frame
from .people import display_name
from .permissions import dashboard_permission_required

PERMISSION = "farmers.manage_crop_types"
MAX_SHELF_LIFE_DAYS = 365
AUDITED_TABLES = ("CROP_TYPES", "PRODUCE_CATEGORIES")


def snapshot(crop_type):
    return {
        "crop_name": crop_type.crop_name,
        "category": crop_type.category_id,
        "base_shelf_life_days": crop_type.base_shelf_life_days,
    }


def shelf_life_days(post):
    """The shelf life typed (None when blank), or ValueError with the error."""
    shelf_life = (post.get("base_shelf_life_days") or "").strip()
    if not shelf_life:
        return None
    if not (shelf_life.isdigit() and 1 <= int(shelf_life) <= MAX_SHELF_LIFE_DAYS):
        raise ValueError(
            f"Shelf life is a whole number of days from 1 to {MAX_SHELF_LIFE_DAYS}"
            ", or blank for no Freshness."
        )
    return int(shelf_life)


def parse(post, crop_type):
    """Cleaned values for one crop type (None when new), or (None, error)."""
    name = " ".join((post.get("crop_name") or "").split())
    key = (post.get("category") or "").strip() or None
    try:
        shelf_life = shelf_life_days(post)
    except ValueError as error:
        return None, str(error)
    if not name:
        return None, "Enter the crop type's name."
    if len(name) > 255:
        return None, "The name is too long."
    if key is not None:
        category = ProduceCategory.objects.filter(slug=key).first()
        if category is None:
            return None, "Choose a Produce Category, or none."
        # A retired one is kept by the crop types already in it, never given.
        kept = crop_type is not None and crop_type.category_id == key
        if category.is_retired and not kept:
            return None, f"{category} is retired: choose an active Produce Category."
    same_name = CropType.objects.approved().filter(crop_name__iexact=name)
    if crop_type is not None:
        same_name = same_name.exclude(pk=crop_type.pk)
    if same_name.exists():
        return None, f"There is already a crop type called {name}."
    return {
        "crop_name": name,
        "category": key,
        "base_shelf_life_days": shelf_life,
    }, None


@never_cache
@dashboard_permission_required(PERMISSION)
def crop_types(request):
    if request.method == "POST":
        if "category_action" in request.POST:
            error, done = change_category(request)
        elif "proposal_action" in request.POST:
            error, done = decide_proposal(request)
        else:
            error, done = save_crop_type(request), "Crop type saved."
        if error:
            messages.error(request, error)
        elif done:
            messages.success(request, done)
        return redirect("dashboard_crop_types")
    rows = list(
        CropType.objects.approved()
        .select_related("category")
        .prefetch_related("aliases")
        .order_by("crop_name", "crop_type_id")
    )
    for row in rows:
        row.shelf_life_suggestion = crop_type_suggestion(row)
    proposals = waiting_proposals()
    deciding = request.GET.get("decide", "")
    editing = request.GET.get("edit", "")
    return render(
        request,
        "dashboard/crop_types.html",
        {
            "rows": rows,
            "needing": [row for row in rows if row.category_id is None],
            "editing": next((row for row in rows if str(row.pk) == editing), None),
            "proposals": proposals,
            "deciding": next(
                (row for row in proposals if str(row.pk) == deciding), None
            ),
            "categories": active_choices(),
            "produce_categories": ProduceCategory.objects.annotate(
                crop_type_count=Count("crop_types")
            ).order_by("retired_at", "name", "slug"),
            "last_change": AuditLog.objects.filter(target_table__in=AUDITED_TABLES)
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
            CropType.objects.approved()
            .select_for_update()
            .filter(pk=crop_type_id)
            .first()
            if crop_type_id.isdigit()
            else None
        )
        if crop_type is None:
            return "That crop type no longer exists."
    values, error = parse(request.POST, crop_type)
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
    if crop_type.category_id is not None:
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


# Produce Categories (ticket 25)


def category_snapshot(category):
    return {
        "slug": category.slug,
        "name": category.name,
        "retired": category.is_retired,
    }


def audit_category(request, action, category, before=None, target_id=None):
    """``target_id`` only for a deleted category (it has no key left)."""
    log_staff_audit_change(
        staff_user=request.user,
        user=None,
        action_type=action,
        target_table="PRODUCE_CATEGORIES",
        target_id=target_id or category.pk,
        old_values=before,
        new_values=None if target_id else category_snapshot(category),
        request=request,
    )


def category_name(post, category=None):
    """The cleaned name for a new or renamed category, or (None, error)."""
    name = " ".join((post.get("name") or "").split())
    if not name:
        return None, "Enter the Produce Category's name."
    if len(name) > ProduceCategory._meta.get_field("name").max_length:
        return None, "The name is too long."
    same = ProduceCategory.objects.filter(name__iexact=name)
    if category is not None:
        same = same.exclude(pk=category.pk)
    if same.exists():
        return None, f"There is already a Produce Category called {name}."
    return name, None


def add_category(request):
    name, error = category_name(request.POST)
    if error:
        return error, None
    key = slugify(name)[: ProduceCategory._meta.get_field("slug").max_length]
    key = key.strip("-")
    if not key:
        return "Use letters or numbers in the name.", None
    taken = ProduceCategory.objects.filter(slug=key).first()
    if taken is not None:
        return (
            f"That name's key, {key}, is already used by {taken}. Choose another name."
        ), None
    try:
        with transaction.atomic():
            category = ProduceCategory.objects.create(slug=key, name=name)
            audit_category(request, "PRODUCE_CATEGORY_ADDED", category)
    except IntegrityError:
        return f"There is already a Produce Category called {name}.", None
    return None, f"{name} added."


def rename_category(request, category):
    name, error = category_name(request.POST, category)
    if error:
        return error, None
    if name == category.name:
        return None, None
    before, old_name = category_snapshot(category), category.name
    category.name = name
    category.save(update_fields=["name"])
    audit_category(request, "PRODUCE_CATEGORY_RENAMED", category, before)
    return None, f"Renamed {old_name} to {name}."


def retire_category(request, category, retire):
    if category.is_retired == retire:
        return None, None
    before = category_snapshot(category)
    category.retired_at = timezone.now() if retire else None
    category.save(update_fields=["retired_at"])
    action = "PRODUCE_CATEGORY_RETIRED" if retire else "PRODUCE_CATEGORY_RESTORED"
    audit_category(request, action, category, before)
    if retire:
        return None, f"{category} retired: it takes no new Listings."
    return None, f"{category} takes new Listings again."


def delete_category(request, category):
    in_use = category.crop_types.count()
    if in_use:
        return (
            f"{category} can't be deleted: {in_use} crop "
            f"type{'s use' if in_use != 1 else ' uses'} it. Retire it instead."
        ), None
    before, target_id = category_snapshot(category), category.pk
    try:
        with transaction.atomic():
            category.delete()
    except ProtectedError:
        return f"{category} can't be deleted: a crop type uses it.", None
    audit_category(
        request, "PRODUCE_CATEGORY_DELETED", category, before, target_id=target_id
    )
    return None, f"{before['name']} deleted."


@transaction.atomic
def change_category(request):
    """Add, rename, retire, bring back or delete a Produce Category; returns
    (error, done)."""
    action = request.POST.get("category_action")
    if action == "add":
        return add_category(request)
    category = (
        ProduceCategory.objects.select_for_update()
        .filter(slug=(request.POST.get("category") or "").strip())
        .first()
    )
    if category is None:
        return "That Produce Category no longer exists.", None
    if action == "rename":
        return rename_category(request, category)
    if action in ("retire", "restore"):
        return retire_category(request, category, action == "retire")
    if action == "delete":
        return delete_category(request, category)
    return "Choose what to do with the Produce Category.", None


# Proposed Crop Types (ticket 43)


def waiting_proposals():
    """The Proposed Crop Types waiting for Staff, oldest first, each with
    its proposer's name, how many Crops use it and its suggested shelf life."""
    rows = list(
        CropType.objects.filter(proposal_status=CropType.Proposal.WAITING)
        .select_related("category", "proposed_by")
        .prefetch_related("aliases")
        .annotate(crop_count=Count("crops", filter=Q(crops__deleted_at__isnull=True)))
        .order_by("proposed_at", "crop_type_id")
    )
    for row in rows:
        row.proposer_name = (
            display_name(row.proposed_by) if row.proposed_by else "A deleted Account"
        )
        row.shelf_life_suggestion = crop_type_suggestion(row)
    return rows


def decide_proposal(request):
    """Approve, reject or match one Proposed Crop Type; returns (error, done)."""
    post = request.POST
    action = post.get("proposal_action")
    crop_type_id = (post.get("crop_type_id") or "").strip()
    try:
        if action == "approve":
            shelf_life = shelf_life_days(post)
            crop_type = crop_type_proposals.approve(
                crop_type_id,
                request.user,
                name=" ".join((post.get("crop_name") or "").split()),
                category=(post.get("category") or "").strip(),
                shelf_life_days=shelf_life,
                request=request,
            )
            return None, f"{crop_type.crop_name} approved."
        if action == "reject":
            crop_type = crop_type_proposals.reject(
                crop_type_id, request.user, reason=post.get("reason"), request=request
            )
            return None, f"{crop_type.crop_name} rejected."
        if action == "match":
            crop_type = crop_type_proposals.match(
                crop_type_id,
                request.user,
                matched_to=(post.get("matched_to") or "").strip(),
                request=request,
            )
            return None, (
                f"{crop_type.crop_name} matched to {crop_type.matched_to.crop_name}."
            )
    except (ValueError, crop_type_proposals.Refused) as error:
        return str(error), None
    return "Choose what to do with the proposed crop type.", None
