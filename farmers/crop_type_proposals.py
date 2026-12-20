"""Proposed Crop Types (capstone ticket 43; GLOSSARY: Proposed Crop Type).

A Farmer proposes a name and an active Produce Category. It waits for Staff;
only its proposer sees it, and they may use it on their own Farm (a Crop, its
crop calendar and photos), but it can't be listed until Staff approve it.
Staff approve it (it becomes an ordinary Crop Type), reject it with a reason
(the Farmer's Crops keep it, never listable), or match it to an existing
Crop Type (the Crops move there and the name becomes a Crop Alias).
"""

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from shared.models import User

from .models import CropAlias, CropType
from .produce_categories import active_categories

MAX_WAITING = 5
REASON_LENGTH = 500
NAME_LENGTH = CropAlias._meta.get_field("alias").max_length


def clean_name(name):
    return " ".join(str(name or "").split())


class AlreadyNamed(Exception):
    """The name already means a Crop Type the Farmer sees; offer it."""

    def __init__(self, crop_type, message):
        super().__init__(message)
        self.crop_type = crop_type


def named(name, farmer):
    """The Crop Type ``name`` means to ``farmer`` (case and spaces ignored):
    one they see by that name, else one with that Crop Alias; or None."""
    name = clean_name(name)
    visible = CropType.objects.visible_to(farmer)
    found = visible.filter(crop_name__iexact=name).order_by("pk").first()
    if found is not None:
        return found
    alias = (
        CropAlias.objects.filter(alias__iexact=name, crop_type__in=visible)
        .select_related("crop_type")
        .first()
    )
    return alias.crop_type if alias else None


def refuse_known_name(name, farmer):
    crop_type = named(name, farmer)
    if crop_type is None:
        return
    if crop_type.proposal_status != CropType.Proposal.APPROVED:
        message = f"You already proposed {crop_type.crop_name}."
    elif (crop_type.crop_name or "").lower() == name.lower():
        message = f"{crop_type.crop_name} is already a crop type: use it."
    else:
        message = f"{name} is another name for {crop_type.crop_name}: use it."
    raise AlreadyNamed(crop_type, message)


class ProposalInput(serializers.Serializer):
    crop_name = serializers.CharField(max_length=255, trim_whitespace=True)
    category = serializers.CharField(max_length=40)

    def validate_crop_name(self, value):
        name = clean_name(value)
        if not name:
            raise serializers.ValidationError("Enter the crop type's name.")
        if len(name) > NAME_LENGTH:
            raise serializers.ValidationError(f"Use at most {NAME_LENGTH} characters.")
        return name

    def validate_category(self, value):
        category = active_categories().filter(slug=value.strip()).first()
        if category is None:
            raise serializers.ValidationError(
                "Choose one of the Produce Categories Farm to Home sells."
            )
        return category


@transaction.atomic
def propose(farmer, name, category):
    """A new Proposed Crop Type of ``farmer``'s, waiting for Staff. Raises
    AlreadyNamed, or ValidationError at the waiting limit."""
    # One proposal at a time per Farmer, so the limit and the name hold.
    User.objects.select_for_update().filter(pk=farmer.pk).first()
    refuse_known_name(name, farmer)
    waiting = CropType.objects.filter(
        proposed_by=farmer, proposal_status=CropType.Proposal.WAITING
    ).count()
    if waiting >= MAX_WAITING:
        raise serializers.ValidationError(
            {
                "detail": (
                    f"You have {MAX_WAITING} crop types waiting for Staff. "
                    "Propose more once Staff decide on one."
                )
            }
        )
    return CropType.objects.create(
        crop_name=name,
        proposed_name=name,
        category=category,
        proposal_status=CropType.Proposal.WAITING,
        proposed_by=farmer,
        proposed_at=timezone.now(),
    )


def crop_type_data(crop_type):
    """The Crop Type as ``GET crop-types/`` gives it, without its price."""
    category = crop_type.category
    return {
        "crop_type_id": crop_type.pk,
        "crop_name": crop_type.crop_name,
        "category": crop_type.category_id,
        "category_name": category.name if category else None,
        "proposal_status": crop_type.proposal_status,
    }


def proposal_data(crop_type):
    category = crop_type.category
    matched = crop_type.matched_to
    return {
        "crop_type_id": crop_type.pk,
        "crop_name": crop_type.crop_name,
        "proposed_name": crop_type.proposed_name,
        "category": crop_type.category_id,
        "category_name": category.name if category else None,
        "status": crop_type.proposal_status,
        "rejection_reason": crop_type.rejection_reason,
        "matched_to": {"crop_type_id": matched.pk, "crop_name": matched.crop_name}
        if matched
        else None,
        "proposed_at": crop_type.proposed_at,
        "decided_at": crop_type.decided_at,
    }


def proposals_of(farmer):
    """Every Crop Type ``farmer`` proposed, newest first, whatever its state."""
    return (
        CropType.objects.filter(proposed_by=farmer)
        .select_related("category", "matched_to")
        .order_by("-proposed_at", "-pk")
    )


# Staff decide (the Crop types page, dashboard/crop_types.py).


class Refused(Exception):
    """A Staff decision that can't be made; the message says why."""


def waiting_proposal(crop_type_id):
    """The Proposed Crop Type still waiting, locked; or Refused."""
    crop_type = (
        CropType.objects.select_for_update()
        .filter(pk=crop_type_id if str(crop_type_id).isdigit() else 0)
        .first()
    )
    if crop_type is None:
        raise Refused("That proposed crop type no longer exists.")
    if crop_type.proposal_status != CropType.Proposal.WAITING:
        raise Refused("Staff already decided on that proposed crop type.")
    return crop_type


def decision_snapshot(crop_type):
    return {
        "crop_name": crop_type.crop_name,
        "category": crop_type.category_id,
        "base_shelf_life_days": crop_type.base_shelf_life_days,
        "proposal_status": crop_type.proposal_status,
    }


def audit(staff, crop_type, action, old, new, request):
    from shared.audit import log_staff_audit_change

    log_staff_audit_change(
        staff_user=staff,
        user=crop_type.proposed_by,
        action_type=action,
        target_table="CROP_TYPES",
        target_id=crop_type.pk,
        old_values=old,
        new_values=new,
        request=request,
    )


def decided(crop_type, staff, status):
    crop_type.proposal_status = status
    crop_type.decided_by = staff
    crop_type.decided_at = timezone.now()


def refuse_taken_name(name, crop_type):
    """Refused if an approved Crop Type or a Crop Alias has ``name``."""
    same = (
        CropType.objects.approved()
        .filter(crop_name__iexact=name)
        .exclude(pk=crop_type.pk)
    )
    if same.exists():
        raise Refused(f"There is already a crop type called {name}: match it instead.")
    alias = (
        CropAlias.objects.filter(alias__iexact=name).select_related("crop_type").first()
    )
    if alias is not None:
        raise Refused(
            f"“{alias.alias}” is a crop name of {alias.crop_type.crop_name}: match it "
            "instead."
        )


@transaction.atomic
def approve(crop_type_id, staff, *, name, category, shelf_life_days, request=None):
    """Staff approve a Proposed Crop Type, confirming or changing its name
    and Produce Category and setting its shelf life (None: no Freshness).
    It becomes an ordinary Crop Type. ``category`` is a key; ``name`` is
    already cleaned."""
    crop_type = waiting_proposal(crop_type_id)
    if not name:
        raise Refused("Enter the crop type's name.")
    if len(name) > CropType._meta.get_field("crop_name").max_length:
        raise Refused("The name is too long.")
    if not category or not active_categories().filter(slug=category).exists():
        raise Refused("Choose an active Produce Category.")
    refuse_taken_name(name, crop_type)
    before = decision_snapshot(crop_type)
    crop_type.crop_name = name
    crop_type.category = category
    crop_type.base_shelf_life_days = shelf_life_days
    decided(crop_type, staff, CropType.Proposal.APPROVED)
    crop_type.save()
    audit(
        staff,
        crop_type,
        "CROP_TYPE_APPROVED",
        before,
        decision_snapshot(crop_type),
        request,
    )
    notify_decision(crop_type)
    return crop_type


@transaction.atomic
def reject(crop_type_id, staff, *, reason, request=None):
    """Staff reject a Proposed Crop Type with a reason the Farmer sees. The
    Farmer's Crops keep it; it can never be listed."""
    crop_type = waiting_proposal(crop_type_id)
    reason = " ".join(str(reason or "").split())
    if not reason:
        raise Refused("Give the Farmer a reason.")
    if len(reason) > REASON_LENGTH:
        raise Refused(f"Keep the reason to {REASON_LENGTH} characters.")
    before = {"proposal_status": crop_type.proposal_status}
    crop_type.rejection_reason = reason
    decided(crop_type, staff, CropType.Proposal.REJECTED)
    crop_type.save()
    audit(
        staff,
        crop_type,
        "CROP_TYPE_REJECTED",
        before,
        {"proposal_status": crop_type.proposal_status, "rejection_reason": reason},
        request,
    )
    notify_decision(crop_type)
    return crop_type


def alias_for(crop_type, target):
    """A Crop Alias of ``target`` for the proposed name, unless it is too
    long or would clash with a Crop Type's own name or another alias."""
    alias = clean_name(crop_type.proposed_name or crop_type.crop_name).lower()
    if not alias or len(alias) > NAME_LENGTH:
        return None
    if CropType.objects.approved().filter(crop_name__iexact=alias).exists():
        return None
    if CropAlias.objects.filter(alias__iexact=alias).exists():
        return None
    return CropAlias.objects.create(alias=alias, crop_type=target)


@transaction.atomic
def match(crop_type_id, staff, *, matched_to, request=None):
    """Staff match a Proposed Crop Type to an existing one: the Farmer's
    Crops move there and the proposed name becomes a Crop Alias of it
    (unless that would clash). The proposal is closed."""
    from .models import Crop

    crop_type = waiting_proposal(crop_type_id)
    target = (
        CropType.objects.approved()
        .filter(pk=matched_to if str(matched_to).isdigit() else 0)
        .first()
    )
    if target is None:
        raise Refused("Choose the crop type it is.")
    before = {"proposal_status": crop_type.proposal_status}
    moved = Crop.objects.filter(crop_type=crop_type).update(crop_type=target)
    alias = alias_for(crop_type, target)
    crop_type.matched_to = target
    decided(crop_type, staff, CropType.Proposal.MATCHED)
    crop_type.save()
    audit(
        staff,
        crop_type,
        "CROP_TYPE_MATCHED",
        before,
        {
            "proposal_status": crop_type.proposal_status,
            "matched_to": target.pk,
            "crop_alias": alias.alias if alias else None,
            "crops_moved": moved,
        },
        request,
    )
    notify_decision(crop_type)
    return crop_type


def notify_decision(crop_type):
    """Tell the proposer: in the app, and by SMS where they chose it (an
    SMS-only Farmer has every kind on; shared/sms_notifications.py)."""
    from shared.notifications import Kind, notify

    name = crop_type.crop_name
    data = {"crop_type_id": crop_type.pk}
    if crop_type.proposal_status == CropType.Proposal.APPROVED:
        return notify(
            crop_type.proposed_by,
            Kind.CROP_TYPE_APPROVED,
            f"{name} is approved",
            "Staff approved the crop type you proposed. Every Farmer can now "
            "list it, and Buyers see it.",
            data,
        )
    if crop_type.proposal_status == CropType.Proposal.REJECTED:
        return notify(
            crop_type.proposed_by,
            Kind.CROP_TYPE_REJECTED,
            f"{name} was not approved",
            f"Reason: {crop_type.rejection_reason} Your Crops keep it, but it "
            "can't be listed: change their crop type to list them.",
            data,
        )
    target = crop_type.matched_to.crop_name
    return notify(
        crop_type.proposed_by,
        Kind.CROP_TYPE_MATCHED,
        f"{name} is now {target}",
        f"Staff found that the crop type you proposed is {target}. Your Crops "
        f"now use {target}.",
        {**data, "matched_to": crop_type.matched_to_id},
    )
