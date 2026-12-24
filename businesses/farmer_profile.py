"""A Farmer's profile for Buyers (mobile-app-asks ticket 03):
``GET /api/businesses/farmers/<farmer_id>/``.

The id is the ``farmer_id`` the marketplace feed sends (``listing_data``),
which is only ever an active, verified Farmer's. The page names the Farmer
(GLOSSARY: Party name), says they are Verified, and lists their Farms by
place only (barangay, town, province), their rating summary (the feed's
``farmer_rating``) and their active Listings (the feed's items). It never
carries a phone number, email, street, house number, map pin or GPS
coordinates; anything else is 404, as is a Farmer blocked with the Buyer
either way (business blocks ticket 01).
"""

from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from shared.account_api import active_user
from shared.blocks import live_blocks_with
from shared.registration import resolve_enum_order_id

from .commerce import BuyerView
from .delivery_fees import area
from .listing_filters import sorted_by
from .order_flow import orderable_listings
from .orders_v3 import listings_v3_data
from .party_names import farmer_name
from .ratings import summary_of_user_id

NOT_FOUND = "Farmer not found."


def farm_data(farm):
    """A Farm by its name and place only: never its street or map pin."""
    place = area(farm.address) or dict.fromkeys(
        ("barangay", "municipality_city", "province")
    )
    return {"farm_name": farm.farm_name, **place}


def farmer_profile_data(farmer, farmer_role):
    farms = list(
        farmer.farms.filter(deleted_at__isnull=True)
        .select_related("address")
        .order_by("farm_id")
    )
    listings = list(
        sorted_by(
            orderable_listings()
            .filter(crop__farm__user=farmer)
            .select_related("crop__crop_type__category"),
            None,
        )
    )
    return {
        "farmer_id": farmer.pk,
        # The page names the Farms anyway, so the person only; a Farmer with
        # no name is named by their first Farm.
        "name": farmer_name(farmer, farms[0].farm_name if farms else None, short=True),
        "verified": True,
        "farms": [farm_data(farm) for farm in farms],
        "farmer_rating": summary_of_user_id(farmer.pk),
        "listings": listings_v3_data(listings, farmer_role),
    }


class FarmerProfileView(BuyerView):
    """GET a Farmer's profile; 404 unless the id is an active, verified
    Farmer's (deleted, unverified, rejected or another role is 404). A Farmer
    blocked with the Buyer, either way, answers the same 404 (business blocks
    ticket 01)."""

    def get(self, request, farmer_id):
        farmer = active_user(farmer_id, "Farmer")
        if farmer is None or live_blocks_with(request.user.pk, farmer.pk).exists():
            raise NotFound(NOT_FOUND)
        return Response(
            farmer_profile_data(farmer, resolve_enum_order_id("role", "Farmer"))
        )
