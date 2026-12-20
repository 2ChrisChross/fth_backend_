"""Road distances between a Mover's stops, for the Mover app (capstone
ticket 32).

The app plans routes from straight-line distance times a road factor. This
gives it road figures instead: the km and driving minutes between every pair
of up to 25 pins, from shared/routing.travel_matrix (OpenRouteService
`matrix`, then OSRM `table`, ADR 0006 and 0007), cached for a week per list
of pins. Nothing is ever guessed: when no router answers, the answer is 503
and the app keeps its own estimate.
"""

import math

from rest_framework import serializers
from rest_framework.response import Response

from shared.routing import ATTRIBUTION, RoutingError, RoutingUnavailable, travel_matrix
from shared.throttles import RoadMatrixThrottle

from .operations import MoverView, company_for

MAX_STOPS = 25


class PinSerializer(serializers.Serializer):
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)


class RoadMatrixInputSerializer(serializers.Serializer):
    stops = serializers.ListField(
        child=PinSerializer(), min_length=2, max_length=MAX_STOPS
    )


def _km(metres):
    return None if metres is None else round(metres / 1000, 2)


def _minutes(seconds):
    return None if seconds is None else math.ceil(seconds / 60 - 1e-9)


class RoadMatrixView(MoverView):
    """POST /api/movers/v3/road-matrix/: `{"stops": [{"latitude",
    "longitude"}, ...]}` (2 to 25) -> `km[a][b]` and `minutes[a][b]` for
    the drive from stop a to stop b, `null` where no road joins them."""

    throttle_classes = [RoadMatrixThrottle]

    def post(self, request):
        company_for(request.user)
        serializer = RoadMatrixInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pins = [
            f"{stop['latitude']}, {stop['longitude']}"
            for stop in serializer.validated_data["stops"]
        ]
        try:
            matrix = travel_matrix(pins)
        except RoutingUnavailable as error:
            return Response({"detail": str(error)}, status=503)
        except RoutingError as error:
            return Response({"detail": str(error)}, status=400)
        return Response(
            {
                "km": [[_km(cell) for cell in row] for row in matrix.metres],
                "minutes": [[_minutes(cell) for cell in row] for row in matrix.seconds],
                # Driving time only: no loading, no traffic (Delimitation 6).
                "estimate": True,
                "route_attribution": ATTRIBUTION,
            }
        )
