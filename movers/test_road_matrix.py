"""Capstone ticket 32: road distances between stops for the Mover app.

POST /api/movers/v3/road-matrix/ sends up to 25 pins to the road router
(shared/routing.travel_matrix) and answers km and minutes between every
pair, never a straight-line guess. The router is faked at urllib: places
sit on one road, a km and a minute apart per unit, as in
test_route_optimization.
"""

import io
import json
import os
import urllib.error
from unittest import skipUnless

from django.conf import settings
from django.test import override_settings
from rest_framework.test import APIClient

from businesses.test_eta import FakeRouterMixin
from movers.test_trips_v3 import TripsV3TestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"

URL = "/api/movers/v3/road-matrix/"
# latitude -> place on the road, in km (and minutes) from its start.
ROAD = {15.48: 0, 15.145: 20, 14.84: 50, 14.5995: 70}
FARM_B, FARM_A, MALOLOS, MANILA = (
    {"latitude": latitude, "longitude": 120.59} for latitude in ROAD
)


def answer(payload):
    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    return Response(json.dumps(payload).encode("utf-8"))


def rates(**overrides):
    merged = {**settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], **overrides}
    return override_settings(
        REST_FRAMEWORK={**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": merged}
    )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RoadMatrixTests(FakeRouterMixin, TripsV3TestBase):
    router_down = False

    def router(self, request):
        if self.router_down:
            raise urllib.error.URLError("down")
        self.router_calls += 1
        body = json.loads(request.data)
        places = [ROAD[round(lat, 4)] for _lng, lat in body["locations"]]
        units = [[abs(a - b) for b in places] for a in places]
        return answer(
            {
                "durations": [[unit * 60 for unit in row] for row in units],
                "distances": [[unit * 1000 for unit in row] for row in units],
            }
        )

    def setUp(self):
        super().setUp()
        self.router_calls = 0
        self.urlopen.side_effect = lambda request, **kwargs: self.router(request)

    def ask(self, stops, api=None):
        return (api or self.haul_api).post(URL, {"stops": stops}, format="json")

    def test_km_and_minutes_between_every_pair_of_stops(self):
        response = self.ask([FARM_B, FARM_A, MANILA])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            response.data["km"],
            [[0.0, 20.0, 70.0], [20.0, 0.0, 50.0], [70.0, 50.0, 0.0]],
        )
        self.assertEqual(
            response.data["minutes"], [[0, 20, 70], [20, 0, 50], [70, 50, 0]]
        )
        self.assertTrue(response.data["estimate"])
        self.assertEqual(
            response.data["route_attribution"], "© OpenStreetMap contributors"
        )
        # The same stops again come from the cache, not the router.
        self.assertEqual(self.ask([FARM_B, FARM_A, MANILA]).status_code, 200)
        self.assertEqual(self.router_calls, 1)

    def test_two_to_twenty_five_stops(self):
        for stops in ([], [FARM_A], [FARM_A] * 26):
            with self.subTest(count=len(stops)):
                response = self.ask(stops)
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn("stops", response.data)
        self.assertEqual(self.ask([FARM_A, MANILA] * 12 + [MALOLOS]).status_code, 200)
        self.assertEqual(self.router_calls, 1)

    def test_bad_pins_are_refused_before_the_router_is_asked(self):
        for pin in (
            {"latitude": 91, "longitude": 120.59},
            {"latitude": 15.1, "longitude": -181},
            {"latitude": "north", "longitude": 120.59},
            {"latitude": "NaN", "longitude": 120.59},
            {"latitude": 15.1},
            "15.1, 120.59",
        ):
            with self.subTest(pin=pin):
                response = self.ask([FARM_A, pin])
                self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(
            self.haul_api.post(URL, {}, format="json").status_code,
            400,
        )
        self.assertEqual(self.router_calls, 0)

    def test_when_no_router_answers_nothing_is_guessed(self):
        self.router_down = True
        with self.assertLogs("shared.routing", "WARNING"):
            response = self.ask([FARM_A, MANILA])
        self.assertEqual(response.status_code, 503, response.data)
        self.assertEqual(
            response.data, {"detail": "Road distance is unavailable right now."}
        )
        with override_settings(OPENROUTESERVICE_API_KEY="", OSRM_URL=""):
            response = self.ask([FARM_A, MANILA])
        self.assertEqual(response.status_code, 503, response.data)
        self.assertEqual(response.data, {"detail": "Road distance is not configured."})

    def test_stops_no_road_joins_are_null(self):
        def router(request):
            return answer(
                {
                    "durations": [[0, None], [None, 0]],
                    "distances": [[0, None], [None, 0]],
                }
            )

        self.urlopen.side_effect = lambda request, **kwargs: router(request)
        response = self.ask([FARM_A, MANILA])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["km"], [[0.0, None], [None, 0.0]])
        self.assertEqual(response.data["minutes"], [[0, None], [None, 0]])

    def test_only_movers_can_ask(self):
        self.assertEqual(
            self.ask([FARM_A, MANILA], api=self.buyer_api).status_code, 401
        )
        self.assertEqual(
            self.ask([FARM_A, MANILA], api=self.farmer_api).status_code, 401
        )
        anonymous = APIClient().post(URL, {"stops": [FARM_A, MANILA]}, format="json")
        self.assertEqual(anonymous.status_code, 401)
        self.assertEqual(self.router_calls, 0)

    @rates(road_matrix="2/hour")
    def test_each_mover_is_limited_on_their_own(self):
        codes = [self.ask([FARM_A, MANILA]).status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])
        self.assertEqual(
            self.ask([FARM_A, MANILA], api=self.rival_api).status_code, 200
        )
