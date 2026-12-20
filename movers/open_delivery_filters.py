"""Open Delivery filters (capstone ticket 09).

A Mover narrows and sorts `GET open-deliveries/` with query parameters,
checked by OpenDeliveryFilters, and may save them as their defaults
(`open-deliveries/filters/`).

`max_km` is the Delivery's road distance, the one its Delivery Fee was worked
out from. `max_km_to_pickup` and `max_km_from_dropoff` are straight-line km
from the Mover's registered address: no route is fetched for a filter, so they
are as the crow flies, shorter than the road. A Delivery Fee never uses a
straight line (ADR 0003, ADR 0006).

`fits_my_vehicles` (capstone ticket 34) keeps the Deliveries that fit one of
the Mover's Vehicles: at or under its weight cap (``movers.vehicle_fit``).
"""

import math
from datetime import timedelta

from django.db.models import Case, DecimalField, F, When
from django.utils import timezone
from rest_framework import serializers

from businesses.delivery_fees import business_address, pickup_address
from shared.routing import RoutingError, parse_gps

from .vehicle_fit import largest_cap, mover_vehicles

EARTH_RADIUS_KM = 6371.0
MAX_LEAD_DAYS = 366
# A Mover without a map pin still sees every Open Delivery, only not by the
# distance from its address (capstone ticket 48).
NO_BASE = (
    "Your company address has no map pin yet, so the distance from it can't be "
    'worked out. Add it with "Add map pin" in the app; Open Deliveries still '
    "show without this filter."
)
NO_VEHICLES = (
    "You have no Vehicles with a weight cap yet, so no Delivery can be shown "
    "to fit one. Add a Vehicle under Vehicles first."
)
# What `sort` may name, and the column it sorts by. Lowest (or soonest)
# first; a leading "-" sorts highest (or latest) first. Ties go by Pickup
# Date, then Order number.
SORTS = {
    "pickup_date": "pickup_date",
    "fee": "delivery_fee",
    "fee_per_km": "fee_per_km",
    "weight": "quantity_kg",
    "distance": "distance_km",
}
SORT_CHOICES = [*SORTS, *(f"-{name}" for name in SORTS)]
# (lower bound, upper bound, what the upper bound must not be).
RANGES = (
    ("pickup_from", "pickup_to", "before pickup_from"),
    ("min_kg", "max_kg", "less than min_kg"),
    ("min_lead_days", "max_lead_days", "less than min_lead_days"),
)
# The straight-line filters, and the end of the Delivery each measures to.
DISTANCE_FROM = {
    "max_km_to_pickup": lambda terms: pickup_address(terms.listing),
    "max_km_from_dropoff": lambda terms: business_address(terms.order.buyer),
}


def km_field():
    return serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=0, required=False
    )


def kg_field():
    return serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False
    )


def days_field():
    return serializers.IntegerField(
        min_value=0, max_value=MAX_LEAD_DAYS, required=False
    )


class OpenDeliveryFilters(serializers.Serializer):
    """Every filter is optional. ``context={"mover": mover}`` checks that the
    Mover's address has a map pin for the straight-line ones; with no Mover
    (reading saved filters back) that check is skipped."""

    max_km = km_field()
    max_km_to_pickup = km_field()
    max_km_from_dropoff = km_field()
    pickup_from = serializers.DateField(required=False)
    pickup_to = serializers.DateField(required=False)
    min_kg = kg_field()
    max_kg = kg_field()
    min_lead_days = days_field()
    max_lead_days = days_field()
    fits_my_vehicles = serializers.BooleanField(required=False)
    sort = serializers.ChoiceField(choices=SORT_CHOICES, required=False)

    def validate(self, attrs):
        for low, high, words in RANGES:
            if low in attrs and high in attrs and attrs[low] > attrs[high]:
                raise serializers.ValidationError({high: f"Must not be {words}."})
        wanted = [name for name in DISTANCE_FROM if name in attrs]
        mover = self.context.get("mover")
        if wanted and mover is not None and base_of(mover) is None:
            raise serializers.ValidationError({name: NO_BASE for name in wanted})
        if not attrs.get("fits_my_vehicles", True):
            # Off is no filter, and is not saved.
            del attrs["fits_my_vehicles"]
        if (
            attrs.get("fits_my_vehicles")
            and mover is not None
            and largest_cap(mover_vehicles(mover)) is None
        ):
            raise serializers.ValidationError({"fits_my_vehicles": NO_VEHICLES})
        return attrs


def clean(params, mover):
    """The filters in ``params`` (query parameters or a saved body), checked.
    Empty values count as not sent; other names are ignored. Raises
    ValidationError (a 400 naming each bad filter)."""
    names = OpenDeliveryFilters().fields
    sent = {name: params[name] for name in names if params.get(name) not in (None, "")}
    filters = OpenDeliveryFilters(data=sent, context={"mover": mover})
    filters.is_valid(raise_exception=True)
    return filters.validated_data


def saved_filters(mover):
    """The Mover's saved default filters: every filter name, None where none
    is saved."""
    filters = OpenDeliveryFilters(data=mover.open_delivery_filters or {})
    values = filters.validated_data if filters.is_valid() else {}
    return dict.fromkeys(OpenDeliveryFilters().fields) | dict(values)


def save_filters(mover, params):
    """Check ``params`` and save them as the Mover's defaults, replacing any
    saved before. Raises ValidationError, saving nothing."""
    filters = clean(params, mover)
    mover.open_delivery_filters = {
        name: value if isinstance(value, int | str) else str(value)
        for name, value in filters.items()
    }
    mover.save(update_fields=["open_delivery_filters"])
    return saved_filters(mover)


def pin(address):
    """(latitude, longitude) of an address's map pin, or None."""
    try:
        return parse_gps(address.gps_coordinates if address else None)
    except RoutingError:
        return None


def base_of(mover):
    """Where the Mover's straight-line km are measured from: the map pin of
    their registered (company) address, or None."""
    return pin(mover.address)


def arranged(terms, filters, mover):
    """``terms`` (Open Deliveries) narrowed and sorted by checked ``filters``."""
    if "max_km" in filters:
        terms = terms.filter(distance_km__lte=filters["max_km"])
    if "pickup_from" in filters:
        terms = terms.filter(pickup_date__gte=filters["pickup_from"])
    if "pickup_to" in filters:
        terms = terms.filter(pickup_date__lte=filters["pickup_to"])
    if "min_kg" in filters:
        terms = terms.filter(quantity_kg__gte=filters["min_kg"])
    if "max_kg" in filters:
        terms = terms.filter(quantity_kg__lte=filters["max_kg"])
    # Lead days count from today in Manila, the day Pickup Dates are written in.
    today = timezone.localdate()
    if "min_lead_days" in filters:
        earliest = today + timedelta(days=filters["min_lead_days"])
        terms = terms.filter(pickup_date__gte=earliest)
    if "max_lead_days" in filters:
        latest = today + timedelta(days=filters["max_lead_days"])
        terms = terms.filter(pickup_date__lte=latest)
    limits = {name: filters[name] for name in DISTANCE_FROM if name in filters}
    if limits:
        terms = within_reach(terms, limits, base_of(mover))
    if filters.get("fits_my_vehicles"):
        terms = terms.filter(quantity_kg__lte=largest_cap(mover_vehicles(mover)))
    return sorted_by(terms, filters.get("sort", "pickup_date"))


def within_reach(terms, limits, base):
    """Only the Deliveries whose ends are within each straight-line limit of
    ``base``. An end with no map pin can't be measured, so it is left out.
    Pins are strings, so this measures in Python, after the other filters."""
    kept = [
        item.order_id
        for item in terms
        if all(
            (end := pin(DISTANCE_FROM[name](item))) is not None
            and straight_line_km(base, end) <= limit
            for name, limit in limits.items()
        )
    ]
    return terms.filter(order_id__in=kept)


def sorted_by(terms, sort):
    descending = sort.startswith("-")
    column = SORTS[sort.removeprefix("-")]
    if column == "fee_per_km":
        terms = terms.annotate(
            fee_per_km=Case(
                When(distance_km__gt=0, then=F("delivery_fee") / F("distance_km")),
                output_field=DecimalField(),
            )
        )
    key = (
        F(column).desc(nulls_last=True)
        if descending
        else F(column).asc(nulls_last=True)
    )
    return terms.order_by(key, "pickup_date", "order_id")


def straight_line_km(start, end):
    """The great-circle km between two (latitude, longitude) points: as the
    crow flies, shorter than any road. Only for filtering; a Delivery Fee
    always uses the road distance (ADR 0003)."""
    lat1, lng1, lat2, lng2 = map(math.radians, (*start, *end))
    half = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(half))
