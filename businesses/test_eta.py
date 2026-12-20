"""Ticket 02: the ETA of a delivered Order, from the road travel time.

The road router is faked at urllib (as in shared/test_routing.py); nothing
else is. OpenRouteService answers 30 km and 45 minutes for every route.
"""

import io
import json
import os
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone

from businesses.models import OrderTerms
from businesses.test_orders_v3 import OrderFlowTestBase
from farmers.models import MarketplaceListing
from shared import routing

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


def router_answer(distance_m=30000, duration_s=2700):
    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    summary = {"distance": distance_m}
    if duration_s is not None:
        summary["duration"] = duration_s
    return Response(json.dumps({"routes": [{"summary": summary}]}).encode("utf-8"))


class FakeRouterMixin:
    """Put before a test base built on OrderFlowTestBase: the real routing
    code runs behind a fake OpenRouteService instead of the fixed 30 km
    stand-in. Every route is 30 km and `duration_s` seconds."""

    duration_s = 2700

    def setUp(self):
        super().setUp()
        cache.clear()
        settings = override_settings(OPENROUTESERVICE_API_KEY="test-key", OSRM_URL="")
        settings.enable()
        self.addCleanup(settings.disable)
        real = patch("businesses.delivery_fees.road_route", routing.road_route)
        real.start()
        self.addCleanup(real.stop)
        urlopen = patch(
            "shared.routing.urllib.request.urlopen",
            side_effect=lambda *args, **kwargs: router_answer(
                duration_s=self.duration_s
            ),
        )
        self.urlopen = urlopen.start()
        self.addCleanup(urlopen.stop)


class RoutedOrderTestBase(FakeRouterMixin, OrderFlowTestBase):
    pass


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class TravelTimeOnOrdersTests(RoutedOrderTestBase):
    def test_the_travel_time_is_quoted_and_kept_with_the_order(self):
        quote = self.buyer_api.get(
            f"/api/businesses/v3/listings/{self.listing.pk}/quote/",
            {"quantity_kg": "10"},
        )
        self.assertEqual(quote.status_code, 200, quote.data)
        self.assertEqual(quote.data["travel_minutes"], 45)
        order = self.propose()
        self.assertEqual(order.status_code, 201, order.data)
        self.assertEqual(order.data["travel_minutes"], 45)
        order_id = order.data["order_id"]
        self.assertEqual(self.accept(order_id).status_code, 200)
        # Fixed with the distance: a slower road later changes nothing.
        self.duration_s = 9000
        cache.clear()
        detail = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data
        self.assertEqual(detail["travel_minutes"], 45)
        self.assertEqual(detail["distance_km"], 30)

    def test_an_accepted_order_arrives_the_same_day_as_its_pickup_date(self):
        order_id = self.propose().data["order_id"]
        self.assertIsNone(
            self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data["eta"]
        )
        self.accept(order_id, days=3)
        pickup = timezone.localdate() + timedelta(days=3)
        expected = {
            "estimate": True,
            "arrives_on": pickup,
            "arrives_at": None,
            "travel_minutes": 45,
        }
        for response in (
            self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/"),
            self.farmer_api.get(f"/api/farmers/v3/orders/{order_id}/"),
        ):
            self.assertEqual(response.status_code, 200, response.data)
            # No clock time is invented before the produce leaves the Farm.
            self.assertEqual(response.data["eta"], expected)

    def test_once_picked_up_the_eta_is_a_clock_time(self):
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(
            farmer_delivers=True
        )
        order_id = self.propose().data["order_id"]
        self.accept(order_id, days=0)
        response = self.farmer_api.post(f"/api/farmers/v3/orders/{order_id}/picked-up/")
        self.assertEqual(response.status_code, 200, response.data)
        left = OrderTerms.objects.get(order_id=order_id).picked_up_at
        eta = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data["eta"]
        self.assertEqual(eta["arrives_at"], left + timedelta(minutes=45))
        self.assertEqual(
            eta["arrives_on"], timezone.localdate(left + timedelta(minutes=45))
        )
        self.assertTrue(eta["estimate"])

    def test_a_buyer_pickup_has_no_eta(self):
        order = self.propose(delivery_choice="buyer_pickup").data
        self.accept(order["order_id"])
        detail = self.buyer_api.get(
            f"/api/businesses/v3/orders/{order['order_id']}/"
        ).data
        self.assertIsNone(detail["travel_minutes"])
        self.assertIsNone(detail["eta"])
        self.urlopen.assert_not_called()


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class NoTravelTimeTests(RoutedOrderTestBase):
    """A route with no usable time prices the Order but gives no ETA."""

    duration_s = None

    def test_no_travel_time_means_no_eta_never_a_guess(self):
        order = self.propose().data
        self.assertEqual(order["distance_km"], 30)
        self.accept(order["order_id"])
        detail = self.buyer_api.get(
            f"/api/businesses/v3/orders/{order['order_id']}/"
        ).data
        self.assertEqual(detail["status"], "accepted")
        self.assertIsNone(detail["travel_minutes"])
        self.assertIsNone(detail["eta"])
