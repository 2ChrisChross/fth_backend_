"""Buyer browse filters (capstone ticket 06).

A Buyer narrows and sorts `GET v3/listings/` with query parameters, checked
by ListingFilters. Filters combine with AND; an empty value counts as not
sent; a value that names nothing (an unknown category, crop type, province or
town) is a 400 naming the parameter, never an empty list.
"""

from django.db.models import Case, F, IntegerField, Q, Value, When
from rest_framework import serializers

from dashboard.region3 import geography
from farmers.freshness import FRESH, crop_freshness
from farmers.models import CropType
from farmers.produce_categories import is_active

from .order_flow import preorder_room

# kind: a Listing with stock to order now, or a Preorder Listing (no stock
# yet; an expected quantity and a harvest window).
AVAILABLE = "available"
PREORDER = "preorder"
IN_STOCK = Q(crop__available_stock_kg__gt=0)
# What `sort` may name. Without one, Listings come by listing_id, as before.
SORT_CHOICES = ["price", "-price", "newest", "harvest"]
HARVEST = ("harvest_from", "harvest_to")
NO_HARVEST_AHEAD = (
    "Listings with stock have no harvest ahead: harvest dates are for Preorders."
)
NOT_IN_REGION_III = "Not a Region III province."
NO_SUCH_TOWN = "Not a Region III city or municipality."
NOT_IN_PROVINCE = "Not a city or municipality of {province}."


def catalogue_name(names, value):
    """The catalogue's spelling of ``value`` among ``names`` (case ignored),
    or None."""
    wanted = value.strip().casefold()
    return next((name for name in names if name.casefold() == wanted), None)


class ListingFilters(serializers.Serializer):
    """Every filter is optional."""

    # The key of an active Produce Category (ticket 25).
    category = serializers.CharField(max_length=40, required=False)
    crop_type_id = serializers.IntegerField(min_value=1, required=False)

    kind = serializers.ChoiceField(choices=[AVAILABLE, PREORDER], required=False)
    min_kg = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False
    )
    # The Listing price per kg; a Buyer may still propose another.
    max_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False
    )
    # A Preorder Listing's harvesting window overlaps these days.
    harvest_from = serializers.DateField(required=False)
    harvest_to = serializers.DateField(required=False)
    # Freshness is an estimate (ticket 01): only "fresh" can be asked for.
    freshness = serializers.ChoiceField(choices=[FRESH], required=False)
    sort = serializers.ChoiceField(choices=SORT_CHOICES, required=False)
    # Where the produce is collected: names from the Region III catalogue,
    # as addresses are registered (Delimitation 1).
    province = serializers.CharField(max_length=255, required=False)
    municipality_city = serializers.CharField(max_length=255, required=False)

    def validate_category(self, value):
        if not is_active(value):
            raise serializers.ValidationError(f'"{value}" is not a valid choice.')
        return value

    def validate_crop_type_id(self, value):
        # Never a Proposed Crop Type still waiting or rejected (ticket 43).
        if not CropType.objects.approved().filter(pk=value).exists():
            raise serializers.ValidationError("No crop type has this id.")
        return value

    def validate_province(self, value):
        provinces, _ = geography()
        name = catalogue_name([item["name"] for item in provinces], value)
        if name is None:
            raise serializers.ValidationError(NOT_IN_REGION_III)
        return name

    def validate(self, attrs):
        if all(name in attrs for name in HARVEST) and (
            attrs["harvest_from"] > attrs["harvest_to"]
        ):
            raise serializers.ValidationError(
                {"harvest_to": "Must not be before harvest_from."}
            )
        if attrs.get("kind") == AVAILABLE:
            sent = [name for name in HARVEST if name in attrs]
            if sent:
                raise serializers.ValidationError(dict.fromkeys(sent, NO_HARVEST_AHEAD))
        if "municipality_city" in attrs:
            provinces, _ = geography()
            province = attrs.get("province")
            towns = [
                city["name"]
                for item in provinces
                if province is None or item["name"] == province
                for city in item["cities"]
            ]
            name = catalogue_name(towns, attrs["municipality_city"])
            if name is None:
                words = (
                    NOT_IN_PROVINCE.format(province=province)
                    if province
                    else NO_SUCH_TOWN
                )
                raise serializers.ValidationError({"municipality_city": words})
            attrs["municipality_city"] = name
        return attrs


def clean(params):
    """The filters in ``params`` (query parameters), checked. Empty values
    count as not sent; other names are ignored. Raises ValidationError (a 400
    naming each bad filter)."""
    names = ListingFilters().fields
    sent = {name: params[name] for name in names if params.get(name) not in (None, "")}
    filters = ListingFilters(data=sent)
    filters.is_valid(raise_exception=True)
    return filters.validated_data


def arranged(listings, filters):
    """``listings`` (orderable v3 Listings) narrowed and sorted by checked
    ``filters``."""
    if "category" in filters:
        listings = listings.filter(crop__crop_type__category=filters["category"])
    if "crop_type_id" in filters:
        listings = listings.filter(crop__crop_type_id=filters["crop_type_id"])
    if filters.get("kind") == AVAILABLE:
        listings = listings.filter(IN_STOCK)
    if filters.get("kind") == PREORDER:
        listings = listings.exclude(IN_STOCK)
    # Harvest dates are for Preorders, so Listings with stock are left out.
    if "harvest_from" in filters:
        listings = listings.exclude(IN_STOCK).filter(
            calendar__harvesting_end__gte=filters["harvest_from"]
        )
    if "harvest_to" in filters:
        listings = listings.exclude(IN_STOCK).filter(
            calendar__harvesting_start__lte=filters["harvest_to"]
        )
    if "max_price" in filters:
        listings = listings.filter(listing_price_per_kg__lte=filters["max_price"])
    place = {
        name: filters[name]
        for name in ("province", "municipality_city")
        if name in filters
    }
    if place:
        listings = listings.filter(collected_in(place))
    # Worked out in Python, so last, on what the database has narrowed.
    if "min_kg" in filters:
        listings = with_at_least(listings, filters["min_kg"])
    if "freshness" in filters:
        listings = estimated_fresh(listings)
    return sorted_by(listings, filters.get("sort"))


def sorted_by(listings, sort):
    """``price``: lowest Listing price first (``-price`` highest first).
    ``newest``: the latest Listed first. ``harvest``: ready soonest first:
    Listings with stock (the latest harvest first), then Preorder Listings
    by the start of their harvest. Ties go by listing_id."""
    if sort == "price":
        return listings.order_by("listing_price_per_kg", "listing_id")
    if sort == "-price":
        return listings.order_by("-listing_price_per_kg", "listing_id")
    if sort == "newest":
        return listings.order_by(F("created_at").desc(nulls_last=True), "-listing_id")
    if sort == "harvest":
        return listings.annotate(
            ready_later=Case(
                When(IN_STOCK, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            ),
            stock_harvested_at=Case(When(IN_STOCK, then=F("crop__harvested_at"))),
        ).order_by(
            "ready_later",
            F("stock_harvested_at").desc(nulls_last=True),
            F("calendar__harvesting_start").asc(nulls_last=True),
            "listing_id",
        )
    return listings.order_by("listing_id")


def with_at_least(listings, kg):
    """Listings with at least ``kg`` to order: stock, or for a Preorder
    Listing the Preorder room left (``preorder_available_kg``), which counts
    accepted Preorders, so it is worked out in Python."""
    roomy = [
        listing.pk
        for listing in listings.exclude(IN_STOCK)
        if preorder_room(listing) >= kg
    ]
    return listings.filter(
        (IN_STOCK & Q(crop__available_stock_kg__gte=kg)) | Q(pk__in=roomy)
    )


def estimated_fresh(listings):
    """Listings whose current harvest is estimated ``fresh``. The level counts
    Philippine days (farmers/freshness.py), so it is worked out in Python;
    a Listing with no harvest time has no Freshness and is left out."""
    harvested = listings.filter(crop__harvested_at__isnull=False)
    fresh = [
        listing.pk
        for listing in harvested
        if (crop_freshness(listing.crop) or {}).get("level") == FRESH
    ]
    return listings.filter(pk__in=fresh)


def collected_in(place):
    """Listings whose produce is collected at ``place`` (address fields and
    their values): the calendar's pickup address, else the Farm's, as
    ``farm_area`` shows it."""
    pickup = {f"calendar__pickup_address__{k}__iexact": v for k, v in place.items()}
    farm = {f"crop__farm__address__{k}__iexact": v for k, v in place.items()}
    return Q(**pickup) | Q(calendar__pickup_address__isnull=True, **farm)
