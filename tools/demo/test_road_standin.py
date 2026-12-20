"""The demo's road-distance stand-in answers what shared/routing.py asks."""

import threading
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from shared import routing

from .serve import road_server

FARM = "15.1450, 120.5887"
BUSINESS = "14.5995, 120.9842"


class RoadStandInTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        server = road_server(0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}/"
        settings = override_settings(
            OPENROUTESERVICE_API_KEY="demo",
            OPENROUTESERVICE_URL=self.url,
            OSRM_URL="",
            ROUTING_PROVIDERS=["openrouteservice"],
        )
        settings.enable()
        self.addCleanup(settings.disable)

    def test_a_route_has_a_distance_and_a_travel_time(self):
        # The real urlopen, to the local stand-in only.
        with patch.object(
            routing.urllib.request, "urlopen", wraps=routing.urllib.request.urlopen
        ) as urlopen:
            route = routing.road_route(FARM, BUSINESS)
        self.assertTrue(urlopen.call_args.args[0].full_url.startswith(self.url))
        self.assertGreater(route.distance_km, 50)
        self.assertIsNotNone(route.travel_minutes)
        self.assertGreater(route.travel_minutes, 60)
