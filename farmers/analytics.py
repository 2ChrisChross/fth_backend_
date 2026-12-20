"""Farmer analytics (capstone ticket 04; the paper's Farmer 8).

``GET /api/farmers/analytics/?from=&to=`` sums the Farmer's v3 Orders in a
range of Philippine days (default: the last 90 days, today included). An
Order counts on the day it was proposed, in the range and in that month, so
every figure in one answer comes from the same Orders. Deleted Orders are
left out; v1/v2 Orders have no OrderTerms and are never counted.

For each group (all Orders, each Crop, each month):

- ``orders`` and ``orders_by_status``: every Order Status, 0 when none.
- ``kg_sold`` and ``revenue``: Completed Orders only. Revenue is the produce
  at the Agreed Price, less the Farmer's share of a Problem Staff settled:
  what the Farmer's Payout is made of (payments/payouts.py). Delivery Fees
  are not revenue, even when the Farmer delivered.
- ``estimated_revenue``: the produce at the Agreed Price of Orders that are
  Accepted, Picked Up or Arrived; an estimate, since they may still end
  otherwise.
- ``preorders``: the same counts and sums for the Preorders among them
  (they are counted with the others too).

Money and kilograms are rounded half-up to 0.01, per Order and in each sum.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from businesses.models import OrderTerms
from businesses.order_core import money, produce_total

from .marketplace import FarmerView, owned_listings

DEFAULT_DAYS = 90
MAX_DAYS = 366
ZERO = Decimal("0.00")
STATUS = OrderTerms.Status
IN_PROGRESS = (STATUS.ACCEPTED, STATUS.PICKED_UP, STATUS.ARRIVED)


class AnalyticsRangeSerializer(serializers.Serializer):
    # "from" is a Python keyword, so the fields are renamed in validate().
    start = serializers.DateField(required=False)
    end = serializers.DateField(required=False)

    def validate(self, attrs):
        end = attrs.get("end") or timezone.localdate()
        start = attrs.get("start") or end - timedelta(days=DEFAULT_DAYS - 1)
        if start > end:
            raise serializers.ValidationError(
                {"to": ["The end date must be on or after the start date."]}
            )
        if (end - start).days + 1 > MAX_DAYS:
            raise serializers.ValidationError(
                {"to": [f"Choose a range of at most {MAX_DAYS} days."]}
            )
        return {"start": start, "end": end}


def read_range(query_params):
    """The range asked for, as (start, end) dates; raises ValidationError
    keyed "from" or "to"."""
    data = {}
    for name, field in (("from", "start"), ("to", "end")):
        if query_params.get(name):
            data[field] = query_params[name]
    serializer = AnalyticsRangeSerializer(data=data)
    if not serializer.is_valid():
        names = {"start": "from", "end": "to"}
        raise serializers.ValidationError(
            {names.get(key, key): value for key, value in serializer.errors.items()}
        )
    return serializer.validated_data["start"], serializer.validated_data["end"]


def _sums():
    return {"orders": 0, "kg_sold": ZERO, "revenue": ZERO, "estimated_revenue": ZERO}


def empty_figures():
    return {
        **_sums(),
        "orders_by_status": {status: 0 for status in STATUS.values},
        "preorders": _sums(),
    }


def add_order(figures, terms):
    figures["orders_by_status"][terms.status] += 1
    for sums in (figures, figures["preorders"]) if terms.is_preorder else (figures,):
        sums["orders"] += 1
        if terms.status == STATUS.COMPLETED:
            sums["kg_sold"] += terms.quantity_kg
            sums["revenue"] += produce_total(terms) - terms.farmer_shortfall
        elif terms.status in IN_PROGRESS:
            sums["estimated_revenue"] += produce_total(terms)


def rounded(figures):
    for sums in (figures, figures["preorders"]):
        for key in ("kg_sold", "revenue", "estimated_revenue"):
            sums[key] = money(sums[key])
    return figures


def months_between(start, end):
    months, year, month = [], start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def crop_name(crop):
    if crop.crop_type_id and crop.crop_type and crop.crop_type.crop_name:
        return crop.crop_type.crop_name
    return "produce"


def farmer_analytics(user, start, end):
    """The analytics answer for ``user`` over Philippine days start..end."""
    zone = timezone.get_current_timezone()
    since = timezone.make_aware(datetime.combine(start, time.min), zone)
    until = timezone.make_aware(
        datetime.combine(end + timedelta(days=1), time.min), zone
    )
    terms = (
        OrderTerms.objects.filter(
            farmer=user,
            order__deleted_at__isnull=True,
            proposed_at__gte=since,
            proposed_at__lt=until,
        )
        .select_related("crop__crop_type", "crop__farm")
        .order_by("order_id")
    )
    listings = (
        owned_listings(user)
        .filter(is_active=1)
        .select_related("crop__crop_type", "crop__farm")
    )

    totals = empty_figures()
    by_month = {month: empty_figures() for month in months_between(start, end)}
    by_crop = {}

    def crop_figures(crop):
        if crop.pk not in by_crop:
            by_crop[crop.pk] = {
                "crop_id": crop.pk,
                "crop_name": crop_name(crop),
                "farm_name": crop.farm.farm_name if crop.farm_id else None,
                "active_listings": 0,
                **empty_figures(),
            }
        return by_crop[crop.pk]

    for listing in listings:
        crop_figures(listing.crop)["active_listings"] += 1
    for item in terms:
        month = timezone.localtime(item.proposed_at).strftime("%Y-%m")
        for figures in (totals, by_month[month], crop_figures(item.crop)):
            add_order(figures, item)

    crops = sorted(
        by_crop.values(), key=lambda row: (row["crop_name"].casefold(), row["crop_id"])
    )
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "active_listings": len(listings),
        "totals": rounded(totals),
        "by_crop": [rounded(row) for row in crops],
        "by_month": [
            {"month": month, **rounded(figures)} for month, figures in by_month.items()
        ],
    }


class FarmerAnalyticsView(FarmerView):
    def get(self, request):
        start, end = read_range(request.query_params)
        return Response(farmer_analytics(request.user, start, end))
