"""Staff monitoring pages (capstone ticket 14, paper Admin 2), read-only:

- Listings: every Listing with its Farm, crop, stock, price, Freshness,
  Preorder room and whether it is active (or deleted by its Farmer, shown as
  Deleted and counted as not active), filtered as on other Staff lists.
- Consolidation: the Consolidation Groups Farm to Home suggests now, with
  their Ready Load status, and the groups Movers chose that are still under
  way.

Both need ``farmers.view_marketplace_monitoring`` (the Auditor and Support
editor groups have it)."""

from collections import defaultdict
from decimal import Decimal

from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from businesses.delivery_fees import business_address, pickup_address
from businesses.models import OrderTerms
from businesses.order_core import crop_label
from businesses.order_flow import is_preorder_listing, preorder_room
from dashboard.templatetags.staff_dates import day
from farmers.freshness import PAST, USE_SOON, freshness
from farmers.models import CropType, MarketplaceListing
from movers.consolidation_groups import (
    current_groups,
    load_status,
    town,
    weight_thresholds,
)
from movers.models import Delivery
from shared.models import Province

from .frame import staff_frame
from .people import people
from .permissions import dashboard_permission_required

PERMISSION = "farmers.view_marketplace_monitoring"
PAGE_SIZE = 50
FRESHNESS_TONES = {USE_SOON: "wait", PAST: "danger"}
IN_PROGRESS = (
    OrderTerms.Status.ACCEPTED,
    OrderTerms.Status.PICKED_UP,
    OrderTerms.Status.ARRIVED,
)


def filtered_listings(params):
    listings = MarketplaceListing.objects.select_related(
        "crop__crop_type", "crop__farm__user", "crop__farm__address", "calendar"
    ).order_by("-listing_id")
    status = params.get("status", "all")
    if status == "active":
        listings = listings.filter(is_active=1)
    elif status == "inactive":
        listings = listings.exclude(is_active=1)
    crop_type = params.get("crop_type", "")
    if crop_type.isdigit():
        listings = listings.filter(crop__crop_type_id=int(crop_type))
    province = params.get("province", "").strip()
    if province:
        listings = listings.filter(
            Q(crop__farm__address__province__iexact=province)
            | Q(calendar__pickup_address__province__iexact=province)
        )
    query = params.get("q", "").strip().lstrip("#")
    if query:
        match = Q(listing_title__icontains=query)
        match |= Q(crop__crop_type__crop_name__icontains=query)
        match |= Q(crop__farm__farm_name__icontains=query)
        for field in ("username", "first_name", "last_name"):
            match |= Q(**{f"crop__farm__user__{field}__icontains": query})
        if query.isdigit():
            match |= Q(listing_id=int(query))
        listings = listings.filter(match)
    return listings


def freshness_line(crop):
    """The Freshness named by its last good day, as the portals do (ticket
    23): "Fresh · good until Thu, Dec 24 (3 days left)"."""
    fresh = freshness(crop.harvested_at, crop.expires_at)
    if fresh is None:
        return None
    good_until = day(fresh["good_until"])
    if fresh["level"] == PAST:
        text = f"Past · was good until {good_until}"
    else:
        days = fresh["days_left"]
        label = "Use soon" if fresh["level"] == USE_SOON else "Fresh"
        left = f"{days} day{'' if days == 1 else 's'} left"
        text = f"{label} · good until {good_until} ({left})"
    return {"text": text, "tone": FRESHNESS_TONES.get(fresh["level"], "done")}


def listing_row(listing):
    crop = listing.crop
    preorder = listing.calendar_id is not None and is_preorder_listing(listing)
    return {
        "listing": listing,
        "farm": crop.farm,
        "crop": crop.crop_type.crop_name if crop.crop_type else "Crop",
        "stock": crop.available_stock_kg or Decimal("0"),
        "freshness": freshness_line(crop),
        "preorder_room": preorder_room(listing) if preorder else None,
        "active": listing.is_active == 1,
        # The Farmer deleted it (mobile-app asks ticket 01): still listed here.
        "deleted": listing.deleted_at is not None,
    }


@never_cache
@require_safe
@dashboard_permission_required(PERMISSION)
def listings(request):
    page = Paginator(filtered_listings(request.GET), PAGE_SIZE).get_page(
        request.GET.get("page")
    )
    rows = [listing_row(listing) for listing in page]
    keep = request.GET.copy()
    keep.pop("page", None)
    return render(
        request,
        "dashboard/monitoring_listings.html",
        {
            "rows": rows,
            "people": people(
                request.user, [row["farm"].user for row in rows if row["farm"]]
            ),
            "page_obj": page,
            "query_string": keep.urlencode(),
            "crop_types": CropType.objects.approved().order_by("crop_name"),
            "provinces": Province.objects.order_by("name").values_list(
                "name", flat=True
            ),
            "selected": {
                "status": request.GET.get("status", "all"),
                "crop_type": request.GET.get("crop_type", ""),
                "province": request.GET.get("province", ""),
                "q": request.GET.get("q", ""),
            },
            "frame": staff_frame(request.user, "monitoring_listings"),
            "section": "monitoring_listings",
        },
    )


def delivery_row(terms, delivery=None):
    return {
        "terms": terms,
        "crop": crop_label(terms),
        "pickup_area": town(pickup_address(terms.listing)),
        "status": terms.get_status_display(),
        "trip": delivery.trip_id if delivery else None,
    }


def chosen_groups():
    """The groups Movers chose (``Delivery.chosen_group``) whose Orders are
    still under way, newest first."""
    deliveries = (
        Delivery.objects.active()
        .filter(chosen_group__isnull=False)
        .select_related("mover")
        .order_by("-chosen_at", "order_id")
    )
    by_order = {delivery.order_id: delivery for delivery in deliveries}
    terms = OrderTerms.objects.filter(
        order_id__in=by_order, status__in=IN_PROGRESS
    ).select_related(
        "order__buyer", "crop__crop_type", "listing__calendar__pickup_address"
    )
    together = defaultdict(list)
    for item in sorted(terms, key=lambda item: item.order_id):
        together[by_order[item.order_id].chosen_group].append(item)
    groups = []
    for delivery in deliveries:
        members = together.pop(delivery.chosen_group, None)
        if not members:
            continue
        groups.append(
            {
                "mover": delivery.mover,
                "chosen_at": delivery.chosen_at,
                "total_kg": sum((item.quantity_kg for item in members), Decimal("0")),
                "dropoff_area": town(business_address(members[0].order.buyer)),
                "deliveries": [
                    delivery_row(item, by_order[item.order_id]) for item in members
                ],
            }
        )
    return groups


@never_cache
@require_safe
@dashboard_permission_required(PERMISSION)
def consolidation(request):
    thresholds = weight_thresholds()
    suggested = [
        {
            "group": group,
            "dropoff_area": town(business_address(members[0].order.buyer)),
            "open_to_shared_pickup": any(item.open_to_share for item in group.members),
            "deliveries": [delivery_row(terms) for terms in members],
        }
        | load_status(group, thresholds)
        for group, members in current_groups()
    ]
    return render(
        request,
        "dashboard/monitoring_consolidation.html",
        {
            "suggested": suggested,
            "chosen": chosen_groups(),
            "frame": staff_frame(request.user, "monitoring_consolidation"),
            "section": "monitoring_consolidation",
        },
    )
