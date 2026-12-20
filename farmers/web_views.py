import json
import re

from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from dashboard.map_data import (
    map_asset_response,
    map_glyph_response,
    map_lookup_response,
    map_tile_response,
)
from dashboard.region3 import ADDRESS_FIELDS, postal_code_for, validate_address
from shared.account_pages import NATIONAL_ID, PHOTO, Document
from shared.map_pins import BOTH, NO_PIN, blank, skipped
from shared.throttles import plain_view_rate_limited, too_many_requests

ADDRESS_NAMES = ("personal_address", "farm_address")

# The documents a Farmer sends with the registration (farmers/registration_v2.py
# DOCUMENT_TYPES), as the registration page explains them.
FARMER_DOCUMENTS = (
    Document(
        "Profile_Photo",
        "Photo of you",
        "A clear, recent photo of your face.",
        "Lets our team match you to your ID.",
        PHOTO,
    ),
    Document("Valid_ID", "Valid ID", *NATIONAL_ID),
    Document(
        "Owner_Address",
        "Proof of your home address",
        "A barangay certificate or any official paper with your name and home address.",
        "We post your Verification Code to this address.",
    ),
    Document(
        "Utility Bills",
        "Utility bill",
        "A recent electricity or water bill for your home.",
        "Shows you live at the address you gave.",
    ),
    Document(
        "Farm_Ownership",
        "Farm ownership or lease",
        "A land title, tax declaration, or lease or tenancy agreement for the farm.",
        "Shows you may farm this land.",
    ),
)


@never_cache
@require_GET
def map_asset(request, asset):
    return map_asset_response(asset)


@never_cache
@require_GET
def map_glyph(request, fontstack, glyph_range):
    return map_glyph_response(fontstack, glyph_range)


@never_cache
@require_GET
def map_tile(request, zoom, x, y):
    return map_tile_response(zoom, x, y)


@never_cache
@require_POST
def map_lookup(request):
    # Public and CPU-heavy (point-in-polygon over Region III boundaries).
    if plain_view_rate_limited(request, "map_lookup_ip"):
        return too_many_requests()
    return map_lookup_response(request)


def normalized_address(address):
    if not isinstance(address, dict):
        return address
    return {
        field: value.strip() if isinstance(value, str) else value
        for field, value in address.items()
        if field in ADDRESS_FIELDS or field == NO_PIN
    }


def check_address(address, allow_no_pin=False):
    """validate_address plus the web form's pin and postal code rules.

    ``allow_no_pin`` (the registration paths, capstone ticket 48): an
    address that says ``no_pin: true`` and sends no pin is checked without
    one; its province, town, barangay and postal code still are."""
    no_pin = False
    if isinstance(address, dict):
        gps = address.get("gps_coordinates")
        no_pin = allow_no_pin and skipped(address.get(NO_PIN))
        if no_pin and not blank(gps):
            return BOTH
        if not no_pin and (not isinstance(gps, str) or not gps.strip()):
            return (
                'You have not clicked "Confirm pin" yet. Place the pin on the map '
                'and click "Confirm pin" to save the GPS coordinates.'
            )
    error = validate_address(address, pin=not no_pin)
    if error:
        return error
    postal_code = address["postal_code"]
    expected = postal_code_for(address["province"], address["municipality_city"])
    if expected is not None:
        if postal_code != expected:
            return f"The postal code for {address['municipality_city']} is {expected}."
    elif not re.fullmatch(r"\d{4}", postal_code):
        return "Enter the 4-digit postal code."
    return None


@never_cache
@require_POST
def address_check(request):
    """Validate registration addresses against the Region III catalogue and pin."""
    try:
        payload = json.loads(request.body)
    except UnicodeDecodeError, json.JSONDecodeError:
        return JsonResponse({"detail": "Provide a JSON object."}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({"detail": "Provide a JSON object."}, status=400)
    addresses = {name: normalized_address(payload.get(name)) for name in ADDRESS_NAMES}
    errors = {
        name: [error]
        for name, address in addresses.items()
        # Registration may skip the pin when it says so (capstone ticket 48).
        if (error := check_address(address, allow_no_pin=True))
    }
    if errors:
        return JsonResponse(errors, status=400)
    return JsonResponse({"valid": True, **addresses})
