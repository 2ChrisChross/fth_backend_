"""Delivery Fees from the Rate Card (ADR 0004) and road distance (ADR 0003).

Fee = base fee + per-km rate x road distance, using the smallest weight band
that fits the Order. A Buyer Pickup has no Delivery Fee.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Prefetch

from shared.map_pins import has_pin
from shared.routing import (
    ATTRIBUTION,
    MAP_PIN_MISSING,
    RoadRoute,
    RoutingError,
    RoutingUnavailable,
    road_route,
)

from .models import BulkBuyer, RateCardBand

CENT = Decimal("0.01")
# Capstone ticket 48: an address without a map pin gets no Delivery Fee, and
# no point or straight line is ever guessed for it. Buyer Pickup needs none.
FARM_NO_PIN = (
    "This Farm has no map pin yet, so no Delivery Fee can be worked out. Choose "
    "Buyer Pickup, or ask the Farmer to add the pin."
)
BUSINESS_NO_PIN = (
    "Your Business address has no map pin yet, so no Delivery Fee can be worked "
    'out. Add it with "Add map pin" in the app, or choose Buyer Pickup.'
)


class DeliveryFeeError(Exception):
    """No Delivery Fee can be quoted; the message is safe to show users.
    ``code`` says why for the app when it is a map pin or the road
    (mobile-app-asks ticket 04), else None."""

    def __init__(self, message, status_code=400, code=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def band_for(weight_kg):
    band = (
        RateCardBand.objects.filter(max_weight_kg__gte=weight_kg)
        .order_by("max_weight_kg")
        .first()
    )
    if band is None:
        heaviest = RateCardBand.objects.order_by("-max_weight_kg").first()
        limit = f" over {heaviest.max_weight_kg.normalize():,f} kg" if heaviest else ""
        raise DeliveryFeeError(
            f"Orders{limit} cannot be delivered; choose Buyer Pickup instead."
        )
    return band


def fee_for(weight_kg, distance_km):
    band = band_for(weight_kg)
    fee = band.base_fee + band.per_km_rate * distance_km
    return fee.quantize(CENT, rounding=ROUND_HALF_UP), band


def pickup_address(listing):
    """Where produce is collected: the Listing calendar's pickup address, else
    the Farm's."""
    calendar = listing.calendar
    return (calendar.pickup_address if calendar else None) or (
        listing.crop.farm.address if listing.crop.farm_id else None
    )


def area(address):
    """Barangay, town and province only: where a place is, without the
    street. Buyers see it for each Listing's Farm (UI refresh ticket 08)."""
    if address is None:
        return None
    return {
        "barangay": address.barangay,
        "municipality_city": address.municipality_city,
        "province": address.province,
    }


# Where with_business_addresses leaves each Buyer's Businesses.
LOADED_BUSINESSES = "loaded_businesses_with_address"


def businesses_with_address(businesses):
    """The Businesses ``business_address`` chooses from, first first: not
    deleted, with an address."""
    return (
        businesses.filter(date_time_deleted__isnull=True, address__isnull=False)
        .select_related("address")
        .order_by("business_id")
    )


def with_business_addresses(queryset, buyer="order__buyer"):
    """``queryset`` with the Business addresses of each row's Buyer (reached
    by the ``buyer`` path) loaded in one query, so ``business_address`` asks
    nothing more for each row of a list (performance ticket 03)."""
    return queryset.prefetch_related(
        Prefetch(
            f"{buyer}__businesses",
            queryset=businesses_with_address(BulkBuyer.objects.all()),
            to_attr=LOADED_BUSINESSES,
        )
    )


def business_address(buyer):
    """Where produce is delivered: the Buyer's first Business address. Read
    from what ``with_business_addresses`` loaded when it did, else one query."""
    loaded = getattr(buyer, LOADED_BUSINESSES, None)
    if loaded is not None:
        business = loaded[0] if loaded else None
    else:
        business = businesses_with_address(buyer.businesses).first()
    return business.address if business else None


def pickup_gps(listing):
    address = pickup_address(listing)
    return address.gps_coordinates if address else None


def business_gps(buyer):
    address = business_address(buyer)
    return address.gps_coordinates if address else None


def route_for(listing, buyer):
    """The road route (distance and travel time) from the Farm to the
    Business, or DeliveryFeeError."""
    pickup, business = pickup_address(listing), business_address(buyer)
    if not has_pin(pickup):
        raise DeliveryFeeError(FARM_NO_PIN, code=MAP_PIN_MISSING)
    if not has_pin(business):
        raise DeliveryFeeError(BUSINESS_NO_PIN, code=MAP_PIN_MISSING)
    try:
        return road_route(pickup.gps_coordinates, business.gps_coordinates)
    except RoutingError as exc:
        raise DeliveryFeeError(
            f"Delivery Fee cannot be worked out: {exc}",
            status_code=503 if isinstance(exc, RoutingUnavailable) else 400,
            code=exc.code,
        ) from exc


def quote(listing, buyer, quantity_kg, delivered):
    """{"distance_km", "travel_minutes", "delivery_fee"} for a quantity from
    a Listing. The travel time is for the ETA (ticket 02); it may be None."""
    if not delivered:
        return {
            "distance_km": None,
            "travel_minutes": None,
            "delivery_fee": Decimal("0.00"),
        }
    band_for(quantity_kg)  # refuse oversized Orders before calling the router
    route = route_for(listing, buyer)
    fee, _ = fee_for(quantity_kg, route.distance_km)
    return {
        "distance_km": route.distance_km,
        "travel_minutes": route.travel_minutes,
        "delivery_fee": fee,
    }


__all__ = ["ATTRIBUTION", "DeliveryFeeError", "RoadRoute", "fee_for", "quote"]
