"""Road distance between two addresses, from hosted OpenRouteService (ADR 0003).

The Delivery Fee depends on the road distance from the Farm to the Business,
so this returns a real driving route length, never a straight line or a guess.
Results are cached for a week (same two points, same distance) to stay well
inside the free quota. Wherever a route is shown, credit OpenStreetMap with
ATTRIBUTION.
"""

import hashlib
import json
import math
import urllib.error
import urllib.request
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.cache import cache

ATTRIBUTION = "© OpenStreetMap contributors"
DEFAULT_URL = "https://api.openrouteservice.org/v2/directions/driving-car"
CACHE_SECONDS = 7 * 24 * 60 * 60
TIMEOUT_SECONDS = 10


class RoutingError(Exception):
    """No distance could be worked out; the message is safe to show users."""


class RoutingUnavailable(RoutingError):
    """The routing service is not configured or not answering: try again later,
    unlike a bad map pin or a place no road reaches."""


def parse_gps(value):
    """(latitude, longitude) from a stored "lat, lng" string."""
    if not isinstance(value, str) or "," not in value:
        raise RoutingError("The address has no map pin.")
    try:
        latitude, longitude = (float(part) for part in value.split(",", 1))
    except ValueError as exc:
        raise RoutingError("The address map pin is not valid.") from exc
    if not (
        math.isfinite(latitude)
        and math.isfinite(longitude)
        and -90 <= latitude <= 90
        and -180 <= longitude <= 180
    ):
        raise RoutingError("The address map pin is not valid.")
    return latitude, longitude


def _request_distance_m(origin, destination):
    api_key = getattr(settings, "OPENROUTESERVICE_API_KEY", "")
    if not api_key:
        raise RoutingUnavailable("Road distance is not configured.")
    url = getattr(settings, "OPENROUTESERVICE_URL", "") or DEFAULT_URL
    body = json.dumps(
        {
            # OpenRouteService takes [longitude, latitude] pairs.
            "coordinates": [
                [origin[1], origin[0]],
                [destination[1], destination[0]],
            ]
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise RoutingUnavailable("Road distance is unavailable right now.") from exc
    try:
        distance = float(payload["routes"][0]["summary"]["distance"])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise RoutingError("No road route was found between these places.") from exc
    if not math.isfinite(distance) or distance < 0:
        raise RoutingError("No road route was found between these places.")
    return distance


def road_distance_km(origin_gps, destination_gps):
    """Driving distance in km (2 decimal places) between two "lat, lng" pins."""
    origin = parse_gps(origin_gps)
    destination = parse_gps(destination_gps)
    key = (
        "road_km:"
        + hashlib.sha256(json.dumps([origin, destination]).encode("utf-8")).hexdigest()
    )
    cached = cache.get(key)
    if cached is not None:
        return Decimal(cached)
    meters = _request_distance_m(origin, destination)
    km = (Decimal(str(meters)) / Decimal("1000")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    cache.set(key, str(km), CACHE_SECONDS)
    return km
