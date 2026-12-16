"""Ticket 13: road distance from OpenRouteService, never a made-up number."""

import io
import json
import urllib.error
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from shared.routing import RoutingError, parse_gps, road_distance_km

FARM = "15.1450, 120.5887"
BUSINESS = "14.5995, 120.9842"


def fake_response(payload):
    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    return Response(json.dumps(payload).encode("utf-8"))


@override_settings(OPENROUTESERVICE_API_KEY="test-key")
class RoadDistanceTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_returns_km_and_sends_lng_lat_pairs(self):
        with patch(
            "shared.routing.urllib.request.urlopen",
            return_value=fake_response(
                {"routes": [{"summary": {"distance": 98765.4}}]}
            ),
        ) as urlopen:
            self.assertEqual(road_distance_km(FARM, BUSINESS), Decimal("98.77"))
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "test-key")
        body = json.loads(request.data)
        self.assertEqual(body["coordinates"], [[120.5887, 15.145], [120.9842, 14.5995]])

    def test_results_are_cached(self):
        with patch(
            "shared.routing.urllib.request.urlopen",
            return_value=fake_response({"routes": [{"summary": {"distance": 1000}}]}),
        ) as urlopen:
            road_distance_km(FARM, BUSINESS)
            road_distance_km(FARM, BUSINESS)
        self.assertEqual(urlopen.call_count, 1)

    def test_failures_are_clear_errors_never_a_distance(self):
        cases = {
            "unavailable": urllib.error.URLError("down"),
            "no route": fake_response({"routes": []}),
            "garbage": fake_response({"error": "x"}),
        }
        for name, outcome in cases.items():
            with (
                self.subTest(name),
                patch(
                    "shared.routing.urllib.request.urlopen",
                    side_effect=outcome if isinstance(outcome, Exception) else None,
                    return_value=None if isinstance(outcome, Exception) else outcome,
                ),
            ):
                cache.clear()
                with self.assertRaises(RoutingError):
                    road_distance_km(FARM, BUSINESS)

    def test_missing_or_bad_pins_are_rejected(self):
        for value in (None, "", "15.1", "abc, def", "95, 120", "15, 200"):
            with self.subTest(value=value), self.assertRaises(RoutingError):
                parse_gps(value)

    @override_settings(OPENROUTESERVICE_API_KEY="")
    def test_missing_key_is_reported(self):
        with self.assertRaisesMessage(RoutingError, "not configured"):
            road_distance_km(FARM, BUSINESS)
