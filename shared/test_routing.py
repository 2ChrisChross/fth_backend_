"""Road distance from OpenRouteService or OSRM, never made up (ticket 13, ADR 0006)."""

import io
import json
import urllib.error
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from shared.routing import (
    RoutingError,
    RoutingUnavailable,
    parse_gps,
    road_distance_km,
    road_route,
    travel_matrix,
)

FARM = "15.1450, 120.5887"
BUSINESS = "14.5995, 120.9842"


def fake_response(payload):
    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    return Response(json.dumps(payload).encode("utf-8"))


@override_settings(OPENROUTESERVICE_API_KEY="test-key", OSRM_URL="")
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
            "unavailable": (urllib.error.URLError("down"), RoutingUnavailable),
            "no route": (fake_response({"routes": []}), RoutingError),
            "garbage": (fake_response({"error": "x"}), RoutingError),
        }
        for name, (outcome, error) in cases.items():
            with (
                self.subTest(name),
                patch(
                    "shared.routing.urllib.request.urlopen",
                    side_effect=outcome if isinstance(outcome, Exception) else None,
                    return_value=None if isinstance(outcome, Exception) else outcome,
                ),
            ):
                cache.clear()
                with self.assertRaises(error) as raised:
                    road_distance_km(FARM, BUSINESS)
                if error is RoutingError:
                    self.assertNotIsInstance(raised.exception, RoutingUnavailable)

    def test_missing_or_bad_pins_are_rejected(self):
        for value in (None, "", "15.1", "abc, def", "95, 120", "15, 200"):
            with self.subTest(value=value), self.assertRaises(RoutingError):
                parse_gps(value)

    @override_settings(OPENROUTESERVICE_API_KEY="", OSRM_URL="")
    def test_missing_key_is_reported(self):
        with self.assertRaisesMessage(RoutingUnavailable, "not configured"):
            road_distance_km(FARM, BUSINESS)


def osrm_response(distance_m):
    return fake_response(
        {"code": "Ok", "routes": [{"distance": distance_m, "duration": 1}]}
    )


def osrm_http_error(code, status=400):
    body = io.BytesIO(json.dumps({"code": code, "message": "x"}).encode("utf-8"))
    return urllib.error.HTTPError("https://osrm.test", status, "Bad Request", {}, body)


@override_settings(
    OPENROUTESERVICE_API_KEY="",
    OSRM_URL="https://osrm.test/",
    ROUTING_PROVIDERS=["openrouteservice", "osrm"],
)
class OsrmTests(SimpleTestCase):
    """ADR 0006: OSRM, on the same OpenStreetMap data, when OpenRouteService
    has no key or is down. Still a real road route, never a guess."""

    def setUp(self):
        cache.clear()

    def test_osrm_returns_km_and_sends_lng_lat_in_the_path(self):
        with patch(
            "shared.routing.urllib.request.urlopen",
            return_value=osrm_response(98765.4),
        ) as urlopen:
            self.assertEqual(road_distance_km(FARM, BUSINESS), Decimal("98.77"))
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertTrue(
            request.full_url.startswith(
                "https://osrm.test/route/v1/driving/"
                "120.588700,15.145000;120.984200,14.599500?"
            ),
            request.full_url,
        )
        self.assertIn("overview=false", request.full_url)
        # A pin far from any road is refused, as OpenRouteService does (350 m).
        self.assertIn("radiuses=350;350", request.full_url)
        # The public OSRM server refuses requests without a real User-Agent.
        self.assertTrue(request.get_header("User-agent"))

    @override_settings(OPENROUTESERVICE_API_KEY="test-key")
    def test_falls_back_to_osrm_when_openrouteservice_is_down(self):
        with (
            self.assertLogs("shared.routing", "WARNING"),
            patch(
                "shared.routing.urllib.request.urlopen",
                side_effect=[urllib.error.URLError("down"), osrm_response(1500)],
            ) as urlopen,
        ):
            self.assertEqual(road_distance_km(FARM, BUSINESS), Decimal("1.50"))
        self.assertEqual(urlopen.call_count, 2)
        self.assertIn("osrm.test", urlopen.call_args.args[0].full_url)

    def test_uses_osrm_when_openrouteservice_has_no_key(self):
        with patch(
            "shared.routing.urllib.request.urlopen",
            return_value=osrm_response(2000),
        ) as urlopen:
            self.assertEqual(road_distance_km(FARM, BUSINESS), Decimal("2.00"))
        self.assertEqual(urlopen.call_count, 1)

    @override_settings(OPENROUTESERVICE_API_KEY="test-key")
    def test_no_route_is_an_answer_not_a_reason_to_ask_elsewhere(self):
        with patch(
            "shared.routing.urllib.request.urlopen",
            return_value=fake_response({"routes": []}),
        ) as urlopen:
            with self.assertRaises(RoutingError) as raised:
                road_distance_km(FARM, BUSINESS)
        self.assertNotIsInstance(raised.exception, RoutingUnavailable)
        self.assertEqual(urlopen.call_count, 1)

    def test_osrm_no_route_or_no_road_near_a_pin_is_a_clear_error(self):
        for code in ("NoRoute", "NoSegment"):
            for outcome in (
                osrm_http_error(code),
                fake_response({"code": code, "routes": []}),
            ):
                with (
                    self.subTest(code=code, outcome=type(outcome).__name__),
                    patch(
                        "shared.routing.urllib.request.urlopen",
                        side_effect=outcome if isinstance(outcome, Exception) else None,
                        return_value=None
                        if isinstance(outcome, Exception)
                        else outcome,
                    ),
                ):
                    cache.clear()
                    with self.assertRaisesMessage(RoutingError, "No road route"):
                        road_distance_km(FARM, BUSINESS)

    def test_osrm_refusing_or_down_is_unavailable(self):
        for outcome in (
            urllib.error.URLError("down"),
            osrm_http_error("TooBig"),
            osrm_http_error("", status=429),
            fake_response({"code": "InvalidQuery"}),
        ):
            with (
                self.subTest(outcome=repr(outcome)),
                patch(
                    "shared.routing.urllib.request.urlopen",
                    side_effect=outcome if isinstance(outcome, Exception) else None,
                    return_value=None if isinstance(outcome, Exception) else outcome,
                ),
                self.assertLogs("shared.routing", "WARNING"),
            ):
                cache.clear()
                with self.assertRaisesMessage(RoutingUnavailable, "right now"):
                    road_distance_km(FARM, BUSINESS)

    @override_settings(OPENROUTESERVICE_API_KEY="test-key")
    def test_every_source_down_is_unavailable_right_now(self):
        with (
            self.assertLogs("shared.routing", "WARNING"),
            patch(
                "shared.routing.urllib.request.urlopen",
                side_effect=urllib.error.URLError("down"),
            ) as urlopen,
        ):
            with self.assertRaisesMessage(RoutingUnavailable, "right now"):
                road_distance_km(FARM, BUSINESS)
        self.assertEqual(urlopen.call_count, 2)

    @override_settings(
        OPENROUTESERVICE_API_KEY="test-key",
        ROUTING_PROVIDERS=["osrm", "openrouteservice"],
    )
    def test_sources_are_asked_in_the_configured_order(self):
        with patch(
            "shared.routing.urllib.request.urlopen",
            return_value=osrm_response(3000),
        ) as urlopen:
            road_distance_km(FARM, BUSINESS)
        self.assertEqual(urlopen.call_count, 1)
        self.assertIn("osrm.test", urlopen.call_args.args[0].full_url)

    @override_settings(OSRM_URL="")
    def test_nothing_configured_is_reported(self):
        with self.assertRaisesMessage(RoutingUnavailable, "not configured"):
            road_distance_km(FARM, BUSINESS)

    @override_settings(ROUTING_PROVIDERS=["google"])
    def test_an_unknown_source_counts_as_not_configured(self):
        with self.assertRaisesMessage(RoutingUnavailable, "not configured"):
            road_distance_km(FARM, BUSINESS)


@override_settings(OPENROUTESERVICE_API_KEY="test-key", OSRM_URL="")
class TravelTimeTests(SimpleTestCase):
    """Ticket 02: the road route gives the travel time too, for the ETA."""

    def setUp(self):
        cache.clear()

    def test_openrouteservice_gives_distance_and_whole_minutes_rounded_up(self):
        with patch(
            "shared.routing.urllib.request.urlopen",
            return_value=fake_response(
                {"routes": [{"summary": {"distance": 98765.4, "duration": 4321.5}}]}
            ),
        ):
            route = road_route(FARM, BUSINESS)
        self.assertEqual(route.distance_km, Decimal("98.77"))
        # 72.03 minutes: an estimate never promises earlier than the router.
        self.assertEqual(route.travel_minutes, 73)

    @override_settings(OPENROUTESERVICE_API_KEY="", OSRM_URL="https://osrm.test/")
    def test_osrm_gives_the_route_duration(self):
        with patch(
            "shared.routing.urllib.request.urlopen",
            return_value=fake_response(
                {"code": "Ok", "routes": [{"distance": 30000, "duration": 2700}]}
            ),
        ):
            route = road_route(FARM, BUSINESS)
        self.assertEqual(route, (Decimal("30.00"), 45))

    def test_the_cache_keeps_distance_and_time(self):
        with patch(
            "shared.routing.urllib.request.urlopen",
            return_value=fake_response(
                {"routes": [{"summary": {"distance": 1000, "duration": 61}}]}
            ),
        ) as urlopen:
            first = road_route(FARM, BUSINESS)
            again = road_route(FARM, BUSINESS)
            km = road_distance_km(FARM, BUSINESS)
        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(first, again)
        self.assertEqual(again.travel_minutes, 2)
        self.assertEqual(km, Decimal("1.00"))

    def test_a_route_without_a_usable_time_still_gives_its_distance(self):
        for summary in (
            {"distance": 1000},
            {"distance": 1000, "duration": None},
            {"distance": 1000, "duration": "soon"},
            {"distance": 1000, "duration": -5},
        ):
            with (
                self.subTest(summary=summary),
                patch(
                    "shared.routing.urllib.request.urlopen",
                    return_value=fake_response({"routes": [{"summary": summary}]}),
                ),
            ):
                cache.clear()
                self.assertEqual(road_route(FARM, BUSINESS), (Decimal("1.00"), None))


THIRD = "14.8400, 120.8100"


@override_settings(OPENROUTESERVICE_API_KEY="test-key", OSRM_URL="")
class TravelMatrixTests(SimpleTestCase):
    """Ticket 13: travel times between every pair of a Trip's places."""

    def setUp(self):
        cache.clear()

    def test_openrouteservice_matrix_sends_lng_lat_and_reads_both_metrics(self):
        answer = {
            "durations": [[0, 600.4, 900], [610, 0, None], [905, 300, 0]],
            "distances": [[0, 10000, 15000], [10100, 0, None], [15100, 5000, 0]],
        }
        with patch(
            "shared.routing.urllib.request.urlopen", return_value=fake_response(answer)
        ) as urlopen:
            matrix = travel_matrix([FARM, BUSINESS, THIRD])
        request = urlopen.call_args.args[0]
        self.assertIn("/v2/matrix/driving-car", request.full_url)
        self.assertEqual(request.get_header("Authorization"), "test-key")
        body = json.loads(request.data)
        self.assertEqual(body["locations"][0], [120.5887, 15.145])
        self.assertEqual(sorted(body["metrics"]), ["distance", "duration"])
        self.assertEqual(matrix.seconds[0][1], 600.4)
        # No road between two places is None, never a guess.
        self.assertIsNone(matrix.seconds[1][2])
        self.assertIsNone(matrix.metres[1][2])
        self.assertEqual(matrix.metres[2][0], 15100)

    @override_settings(OSRM_URL="https://osrm.test/")
    def test_falls_back_to_the_osrm_table_and_caches_the_matrix(self):
        osrm = fake_response(
            {
                "code": "Ok",
                "durations": [[0, 60], [70, 0]],
                "distances": [[0, 1000], [1100, 0]],
            }
        )
        with (
            self.assertLogs("shared.routing", "WARNING"),
            patch(
                "shared.routing.urllib.request.urlopen",
                side_effect=[urllib.error.URLError("down"), osrm],
            ) as urlopen,
        ):
            matrix = travel_matrix([FARM, BUSINESS])
            again = travel_matrix([FARM, BUSINESS])
        self.assertEqual(urlopen.call_count, 2)
        url = urlopen.call_args.args[0].full_url
        self.assertTrue(
            url.startswith(
                "https://osrm.test/table/v1/driving/"
                "120.588700,15.145000;120.984200,14.599500?"
            ),
            url,
        )
        self.assertIn("annotations=duration,distance", url)
        self.assertIn("radiuses=350;350", url)
        self.assertEqual(matrix.seconds, [[0, 60], [70, 0]])
        self.assertEqual(again, matrix)

    def test_a_matrix_of_the_wrong_shape_is_unavailable_not_guessed(self):
        for answer in (
            {"durations": [[0, 60]], "distances": [[0, 1], [1, 0]]},
            {"durations": [[0, 60], [60, 0]]},
            {"error": "quota"},
            [],
        ):
            with (
                self.subTest(answer=answer),
                self.assertLogs("shared.routing", "WARNING"),
                patch(
                    "shared.routing.urllib.request.urlopen",
                    return_value=fake_response(answer),
                ),
            ):
                cache.clear()
                with self.assertRaises(RoutingUnavailable):
                    travel_matrix([FARM, BUSINESS])

    def test_too_many_places_are_refused_before_asking(self):
        with patch("shared.routing.urllib.request.urlopen") as urlopen:
            with self.assertRaisesMessage(RoutingError, "at most 100"):
                travel_matrix([FARM] * 101)
        urlopen.assert_not_called()
