"""A Buyer's and a Mover's own page for Staff (UI refresh ticket 15): the
Accounts lists link each name here. Read-only, except a Vehicle's
condition, which posts to the Movers list's handler and comes back."""

from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from businesses.models import BulkBuyer, BuyerStrike
from businesses.order_flow import unpaid_blocks
from businesses.ratings import staff_ratings
from businesses.strike_review import review_of
from movers.models import Driver, Mover, Strike, Vehicle
from shared.enums import enum_rows
from shared.models import AccountCodeRequest, EmailAddress, PhoneNumber

from .frame import staff_frame
from .lists import (
    CONDITION_TONES,
    VEHICLE_CONDITIONS,
    condition_label,
    verified_label,
    verified_tone,
)
from .permissions import dashboard_permission_required, has_dashboard_permission
from .services import full_name

RECORDS = "farmers.manage_dashboard_records"


def _account_facts(request, user, kind):
    """What every Account page shows about the Account itself."""
    if user is None:
        return None
    phone = (
        PhoneNumber.objects.filter(user=user).order_by("phone_id").first()
        if user
        else None
    )
    email = (
        EmailAddress.objects.filter(user=user, deleted_at__isnull=True)
        .order_by("email_id")
        .first()
    )
    code_request = (
        AccountCodeRequest.objects.filter(user=user, kind=kind)
        .order_by("-requested_at", "-request_id")
        .first()
    )
    can_open_request = has_dashboard_permission(
        request.user, "farmers.review_farmer_code_requests"
    ) and has_dashboard_permission(request.user, "farmers.view_farmer_applications")
    return {
        "user": user,
        "name": full_name(user),
        "phone": phone.mobile_number if phone else "",
        "email": email.email_address if email else "",
        "verified": verified_label(user.is_verified),
        "verified_tone": verified_tone(user.is_verified),
        "code_request": code_request,
        "code_request_url": (
            reverse(
                "dashboard_account_code_request_detail",
                args=[kind, code_request.request_id],
            )
            if code_request and can_open_request
            else ""
        ),
    }


@dashboard_permission_required(RECORDS)
def buyer_detail(request, business_id):
    business = get_object_or_404(
        BulkBuyer.objects.select_related("user", "address"), business_id=business_id
    )
    buyer = business.user
    strikes = (
        list(
            BuyerStrike.objects.filter(buyer=buyer).select_related(
                "removed_by", "review__decided_by"
            )[:20]
        )
        if buyer
        else []
    )
    for strike in strikes:
        strike.strike_review = review_of(strike)
    blocks = (
        list(unpaid_blocks().filter(order__buyer=buyer).order_by("order_id"))
        if buyer
        else []
    )
    return render(
        request,
        "dashboard/buyer_detail.html",
        {
            "frame": staff_frame(request.user, "businesses"),
            "business": business,
            "account": _account_facts(request, buyer, "businesses"),
            "strikes": strikes,
            "strike_count": (
                BuyerStrike.objects.counting().filter(buyer=buyer).count()
                if buyer
                else 0
            ),
            "can_review_strikes": has_dashboard_permission(
                request.user, "businesses.review_strikes"
            ),
            "unpaid_blocks": blocks,
            "ratings": staff_ratings(buyer),
            "can_open_orders": has_dashboard_permission(
                request.user, "businesses.manage_orders"
            ),
        },
    )


@dashboard_permission_required(RECORDS)
def mover_detail(request, mover_id):
    mover = get_object_or_404(
        Mover.objects.select_related("user", "address").prefetch_related(
            Prefetch(
                "vehicles",
                queryset=Vehicle.objects.filter(deleted_at__isnull=True).order_by(
                    "plate_number", "vehicle_id"
                ),
                to_attr="active_vehicles",
            )
        ),
        mover_id=mover_id,
    )
    body_types = dict(enum_rows("body_type"))
    for vehicle in mover.active_vehicles:
        condition = int(vehicle.current_health_status or 0)
        vehicle.condition_value = condition
        vehicle.condition = condition_label(condition)
        vehicle.condition_tone = CONDITION_TONES.get(condition)
        vehicle.body_label = body_types.get(vehicle.body_type, "")
    drivers = Driver.objects.filter(mover=mover, deleted_at__isnull=True).order_by(
        "full_name"
    )
    strikes = Strike.objects.filter(mover=mover).select_related("order")
    return render(
        request,
        "dashboard/mover_detail.html",
        {
            "frame": staff_frame(request.user, "movers"),
            "mover": mover,
            "account": _account_facts(request, mover.user, "movers"),
            "payout_number": getattr(
                getattr(mover.user, "payout_account", None), "gcash_number", ""
            )
            if mover.user
            else "",
            "vehicles": mover.active_vehicles,
            "conditions": [
                (number, label) for _key, number, label in VEHICLE_CONDITIONS
            ],
            "drivers": drivers,
            "strikes": list(strikes[:20]),
            "strike_count": strikes.count(),
            "ratings": staff_ratings(mover.user),
            "can_open_orders": has_dashboard_permission(
                request.user, "businesses.manage_orders"
            ),
        },
    )
