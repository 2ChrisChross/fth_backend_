"""Road distance between two addresses (ADR 0003, ADR 0006).

The Delivery Fee depends on the road distance from the Farm to the Business,
so this returns a real driving route length, never a straight line or a guess.
Two sources, both routing on OpenStreetMap data, are asked in the order of
`settings.ROUTING_PROVIDERS`:

- `openrouteservice`: hosted OpenRouteService, needs OPENROUTESERVICE_API_KEY;
- `osrm`: an OSRM server at OSRM_URL (by default the public OSRM server; a
  self-hosted one later, as ADR 0003 planned).

A source that is not configured, down or refusing is skipped for the next one.
A source that answers "no road route" is believed: both read the same map, so
asking the other would not change the answer. Results are cached for a week
(same two points, same distance) to stay well inside free quotas. Wherever a
route is shown, credit OpenStreetMap with ATTRIBUTION.

`road_route` gives a route's distance and travel time (the ETA, capstone
ticket 02); `travel_matrix` the times and distances between every pair of a
Trip's places (the Suggested Stop Order, ticket 13, ADR 0007), from the same
sources in the same order.
"""

import hashlib
import json
import logging
import math
import urllib.error
import urllib.request
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import NamedTuple

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

ATTRIBUTION = "© OpenStreetMap contributors"
DEFAULT_URL = "https://api.openrouteservice.org/v2/directions/driving-car"
CACHE_SECONDS = 7 * 24 * 60 * 60
TIMEOUT_SECONDS = 10
# The public OSRM server refuses requests that carry no real User-Agent.
USER_AGENT = "fth-backend-routing/1.0"
# OSRM's answers for "no road between these places" and "no road near a pin".
OSRM_NO_ROUTE_CODES = {"NoRoute", "NoSegment"}
# OSRM snaps a pin to the nearest road however far away it is, so a pin in the
# sea would still get a route. Allow what OpenRouteService allows: a road within
# 350 m of each pin, else "no road route".
SNAP_RADIUS_M = 350

NOT_CONFIGURED = "Road distance is not configured."
UNAVAILABLE = "Road distance is unavailable right now."
NO_ROUTE = "No road route was found between these places."
NO_PIN = "The address has no map pin."
INVALID_PIN = "The address map pin is not valid."

# What the mobile app reads beside those words when a Delivery Fee can't be
# worked out (mobile-app-asks ticket 04). The app finds "no map pin", "map pin
# is not valid", "road distance" and "no road route" in the words, so they
# stay word for word.
MAP_PIN_MISSING = "map_pin_missing"
MAP_PIN_INVALID = "map_pin_invalid"
NO_ROAD_ROUTE = "no_road_route"
ROAD_DISTANCE_UNAVAILABLE = "road_distance_unavailable"


class RoutingError(Exception):
    """No distance could be worked out; the message is safe to show users.
    ``code`` says why for the app, or None (too many places for a matrix)."""

    code = None

    def __init__(self, message, code=None):
        super().__init__(message)
        if code is not None:
            self.code = code


class RoutingUnavailable(RoutingError):
    """The routing service is not configured or not answering: try again later,
    unlike a bad map pin or a place no road reaches."""

    code = ROAD_DISTANCE_UNAVAILABLE


def parse_gps(value):
    """(latitude, longitude) from a stored "lat, lng" string."""
    if not isinstance(value, str) or "," not in value:
        raise RoutingError(NO_PIN, MAP_PIN_MISSING)
    try:
        latitude, longitude = (float(part) for part in value.split(",", 1))
    except ValueError as exc:
        raise RoutingError(INVALID_PIN, MAP_PIN_INVALID) from exc
    if not (
        math.isfinite(latitude)
        and math.isfinite(longitude)
        and -90 <= latitude <= 90
        and -180 <= longitude <= 180
    ):
        raise RoutingError(INVALID_PIN, MAP_PIN_INVALID)
    return latitude, longitude


def _checked_metres(distance):
    try:
        distance = float(distance)
    except (TypeError, ValueError) as exc:
        raise RoutingError(NO_ROUTE, NO_ROAD_ROUTE) from exc
    if not math.isfinite(distance) or distance < 0:
        raise RoutingError(NO_ROUTE, NO_ROAD_ROUTE)
    return distance


def _checked_seconds(duration):
    """A travel time in seconds, or None when the source sent none we can
    use: the distance still prices the Delivery; only the ETA is unknown."""
    try:
        duration = float(duration)
    except TypeError, ValueError:
        return None
    if not math.isfinite(duration) or duration < 0:
        return None
    return duration


def _openrouteservice_configured():
    return bool(getattr(settings, "OPENROUTESERVICE_API_KEY", ""))


def _openrouteservice_route(origin, destination):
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
            "Authorization": settings.OPENROUTESERVICE_API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise RoutingUnavailable(UNAVAILABLE) from exc
    try:
        summary = payload["routes"][0]["summary"]
        distance = summary["distance"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RoutingError(NO_ROUTE, NO_ROAD_ROUTE) from exc
    return _checked_metres(distance), _checked_seconds(summary.get("duration"))


def _osrm_configured():
    return bool(getattr(settings, "OSRM_URL", ""))


def _osrm_code(error):
    """The `code` OSRM put in an error response's JSON body, or ""."""
    try:
        return json.loads(error.read().decode("utf-8")).get("code", "")
    except AttributeError, OSError, ValueError:
        return ""


def _osrm_route(origin, destination):
    # OSRM takes longitude,latitude pairs in the path.
    points = (
        f"{origin[1]:.6f},{origin[0]:.6f};{destination[1]:.6f},{destination[0]:.6f}"
    )
    url = (
        f"{settings.OSRM_URL.rstrip('/')}/route/v1/driving/{points}"
        "?overview=false&alternatives=false&steps=false"
        f"&radiuses={SNAP_RADIUS_M};{SNAP_RADIUS_M}"
    )
    request = urllib.request.Request(
        url,
        method="GET",
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # OSRM answers "no route" with a 400 and a JSON code.
        if _osrm_code(exc) in OSRM_NO_ROUTE_CODES:
            raise RoutingError(NO_ROUTE, NO_ROAD_ROUTE) from exc
        raise RoutingUnavailable(UNAVAILABLE) from exc
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise RoutingUnavailable(UNAVAILABLE) from exc
    code = payload.get("code") if isinstance(payload, dict) else None
    if code in OSRM_NO_ROUTE_CODES:
        raise RoutingError(NO_ROUTE, NO_ROAD_ROUTE)
    if code != "Ok":
        # A refused query is the server's or this code's fault, not the map's.
        raise RoutingUnavailable(UNAVAILABLE)
    try:
        route = payload["routes"][0]
        distance = route["distance"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RoutingError(NO_ROUTE, NO_ROAD_ROUTE) from exc
    return _checked_metres(distance), _checked_seconds(route.get("duration"))


# name in settings.ROUTING_PROVIDERS -> (is it configured?, (metres, seconds))
PROVIDERS = {
    "openrouteservice": (_openrouteservice_configured, _openrouteservice_route),
    "osrm": (_osrm_configured, _osrm_route),
}


def _ask_sources(providers, *args):
    """Ask each configured source in `providers` (name -> (configured?,
    request)) in ROUTING_PROVIDERS order until one answers or says there is
    no route. Only "down" or "refusing" moves on to the next."""
    failure = None
    for name in getattr(settings, "ROUTING_PROVIDERS", ()):
        provider = providers.get(name)
        if provider is None:
            logger.warning("Unknown road-distance source %r, skipped.", name)
            continue
        configured, ask = provider
        if not configured():
            continue
        try:
            return ask(*args)
        except RoutingUnavailable as exc:
            logger.warning(
                "Road routing from %s failed (%s); trying the next source.",
                name,
                exc.__cause__ or exc,
            )
            failure = exc
    if failure is None:
        raise RoutingUnavailable(NOT_CONFIGURED)
    raise failure


def _request_route(origin, destination):
    """(metres, seconds or None) from the first source that answers."""
    return _ask_sources(PROVIDERS, origin, destination)


class RoadRoute(NamedTuple):
    """A driving route: its length in km (2 decimal places) and its travel
    time in whole minutes, rounded up, or None if the source gave none."""

    distance_km: Decimal
    travel_minutes: int | None


def _minutes(seconds):
    if seconds is None:
        return None
    return int((Decimal(str(seconds)) / 60).to_integral_value(rounding=ROUND_CEILING))


def road_route(origin_gps, destination_gps):
    """The driving route between two "lat, lng" pins: distance and time."""
    origin = parse_gps(origin_gps)
    destination = parse_gps(destination_gps)
    key = (
        "road_route:"
        + hashlib.sha256(json.dumps([origin, destination]).encode("utf-8")).hexdigest()
    )
    cached = cache.get(key)
    if cached is not None:
        km, minutes = cached
        return RoadRoute(Decimal(km), minutes)
    meters, seconds = _request_route(origin, destination)
    km = (Decimal(str(meters)) / Decimal("1000")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    route = RoadRoute(km, _minutes(seconds))
    cache.set(key, [str(km), route.travel_minutes], CACHE_SECONDS)
    return route


def road_distance_km(origin_gps, destination_gps):
    """Driving distance in km (2 decimal places) between two "lat, lng" pins."""
    return road_route(origin_gps, destination_gps).distance_km


# ---- Travel-time matrix for the Suggested Stop Order (capstone ticket 13) ----

DEFAULT_MATRIX_URL = "https://api.openrouteservice.org/v2/matrix/driving-car"
# OpenRouteService's free plan allows 3,500 cells (59 places); the public
# OSRM server about 100 places. Larger Trips keep the Mover's order.
MAX_MATRIX_PLACES = 100


class TravelMatrix(NamedTuple):
    """Between every pair of places, in the order given: seconds[a][b] and
    metres[a][b] for the drive from a to b; None where no road joins them."""

    seconds: list
    metres: list


def _checked_matrix(rows, size, check):
    if not isinstance(rows, list) or len(rows) != size:
        raise RoutingUnavailable(UNAVAILABLE)
    checked = []
    for row in rows:
        if not isinstance(row, list) or len(row) != size:
            raise RoutingUnavailable(UNAVAILABLE)
        checked.append([None if cell is None else check(cell) for cell in row])
    return checked


def _matrix_cell(value):
    try:
        value = float(value)
    except TypeError, ValueError:
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return value


def _openrouteservice_matrix(places):
    url = getattr(settings, "OPENROUTESERVICE_MATRIX_URL", "") or DEFAULT_MATRIX_URL
    body = json.dumps(
        {
            "locations": [[lng, lat] for lat, lng in places],
            "metrics": ["duration", "distance"],
            "units": "m",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": settings.OPENROUTESERVICE_API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise RoutingUnavailable(UNAVAILABLE) from exc
    if not isinstance(payload, dict):
        raise RoutingUnavailable(UNAVAILABLE)
    size = len(places)
    return TravelMatrix(
        _checked_matrix(payload.get("durations"), size, _matrix_cell),
        _checked_matrix(payload.get("distances"), size, _matrix_cell),
    )


def _osrm_matrix(places):
    points = ";".join(f"{lng:.6f},{lat:.6f}" for lat, lng in places)
    radiuses = ";".join([str(SNAP_RADIUS_M)] * len(places))
    url = (
        f"{settings.OSRM_URL.rstrip('/')}/table/v1/driving/{points}"
        f"?annotations=duration,distance&radiuses={radiuses}"
    )
    request = urllib.request.Request(
        url,
        method="GET",
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if _osrm_code(exc) in OSRM_NO_ROUTE_CODES:
            raise RoutingError(NO_ROUTE, NO_ROAD_ROUTE) from exc
        raise RoutingUnavailable(UNAVAILABLE) from exc
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise RoutingUnavailable(UNAVAILABLE) from exc
    code = payload.get("code") if isinstance(payload, dict) else None
    if code in OSRM_NO_ROUTE_CODES:
        raise RoutingError(NO_ROUTE, NO_ROAD_ROUTE)
    if code != "Ok":
        raise RoutingUnavailable(UNAVAILABLE)
    size = len(places)
    return TravelMatrix(
        _checked_matrix(payload.get("durations"), size, _matrix_cell),
        _checked_matrix(payload.get("distances"), size, _matrix_cell),
    )


MATRIX_PROVIDERS = {
    "openrouteservice": (_openrouteservice_configured, _openrouteservice_matrix),
    "osrm": (_osrm_configured, _osrm_matrix),
}


def travel_matrix(pins):
    """The TravelMatrix between "lat, lng" pins, from the first source in
    ROUTING_PROVIDERS that answers (as road_route). Never guessed."""
    places = [parse_gps(pin) for pin in pins]
    if len(places) > MAX_MATRIX_PLACES:
        raise RoutingError(
            f"Travel times can be worked out for at most {MAX_MATRIX_PLACES} places."
        )
    key = (
        "road_matrix:" + hashlib.sha256(json.dumps(places).encode("utf-8")).hexdigest()
    )
    cached = cache.get(key)
    if cached is not None:
        return TravelMatrix(*cached)
    matrix = _ask_sources(MATRIX_PROVIDERS, places)
    cache.set(key, [matrix.seconds, matrix.metres], CACHE_SECONDS)
    return matrix
