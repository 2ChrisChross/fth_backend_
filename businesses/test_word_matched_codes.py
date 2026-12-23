"""Codes beside the words the mobile app matches (mobile-app-asks ticket 04).

The app (build v27) decides what to do by finding phrases in error
messages. Each answer now also carries a stable ``code``; the words, the
status codes and the fields stay as they were. One HTTP test per phrase
asserts both, and a guard fails if any of the eight phrases is reworded."""

import os
import urllib.error
import uuid
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient

from businesses import delivery_fees, order_core
from businesses.test_orders_v3 import PASSWORD, OrderFlowTestBase
from farmers import views as farmer_views
from shared import account_api, routing
from shared.models import Address, User
from shared.registration import resolve_enum_order_id
from shared.test_routing import fake_response

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
QUOTE = "/api/businesses/v3/listings/{}/quote/"
BATCH = "/api/businesses/v3/orders/batch/"
KEY_REUSED = "This request key was already used for a different order."

# The phrases the app looks for, and every message that carries each one.
PHRASES = {
    "verification is required": [farmer_views.NOT_VERIFIED_TEXT],
    "cannot use farmer login": [farmer_views.WRONG_ROLE_TEXT],
    "cannot log in here": [account_api.CANNOT_LOG_IN_HERE_TEXT],
    "no map pin": [
        delivery_fees.FARM_NO_PIN,
        delivery_fees.BUSINESS_NO_PIN,
        routing.NO_PIN,
    ],
    "map pin is not valid": [routing.INVALID_PIN],
    "road distance": [routing.UNAVAILABLE, routing.NOT_CONFIGURED],
    "no road route": [routing.NO_ROUTE],
    "request key": [order_core.REQUEST_KEY_REUSED_TEXT],
}
# The codes beside them, as the app will read them: never renamed.
CODES = {
    farmer_views.VERIFICATION_REQUIRED: "verification_required",
    farmer_views.WRONG_ROLE_LOGIN: "wrong_role_login",
    account_api.CANNOT_LOG_IN_HERE: "cannot_log_in_here",
    routing.MAP_PIN_MISSING: "map_pin_missing",
    routing.MAP_PIN_INVALID: "map_pin_invalid",
    routing.ROAD_DISTANCE_UNAVAILABLE: "road_distance_unavailable",
    routing.NO_ROAD_ROUTE: "no_road_route",
    order_core.REQUEST_KEY_REUSED: "request_key_reused",
}


class PhraseGuardTests(SimpleTestCase):
    """A rewording here silently changes what the app does: fail instead."""

    def test_each_of_the_eight_phrases_still_occurs_in_its_messages(self):
        self.assertEqual(len(PHRASES), 8)
        for phrase, messages in PHRASES.items():
            for message in messages:
                with self.subTest(phrase=phrase, message=message):
                    self.assertIn(phrase, message.lower())

    def test_the_codes_keep_their_names(self):
        for code, name in CODES.items():
            with self.subTest(name):
                self.assertEqual(code, name)
        self.assertEqual(len(set(CODES)), 8)

    def test_routing_errors_carry_their_codes(self):
        for raised, code in (
            (lambda: routing.parse_gps(""), routing.MAP_PIN_MISSING),
            (lambda: routing.parse_gps("north, east"), routing.MAP_PIN_INVALID),
            (lambda: routing.parse_gps("95, 120"), routing.MAP_PIN_INVALID),
        ):
            with self.subTest(code), self.assertRaises(routing.RoutingError) as error:
                raised()
            self.assertEqual(error.exception.code, code)
        self.assertEqual(
            routing.RoutingUnavailable(routing.UNAVAILABLE).code,
            routing.ROAD_DISTANCE_UNAVAILABLE,
        )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class LoginCodeTests(OrderFlowTestBase):
    def account(self, username, role, verified=1):
        return User.objects.create(
            username=username,
            password_hash=make_password(PASSWORD),
            role=resolve_enum_order_id("role", role),
            is_verified=verified,
        )

    def login(self, section, user):
        return APIClient().post(
            f"/api/{section}/login/",
            {"username": user.username, "password": PASSWORD},
            format="json",
        )

    def test_verification_is_required(self):
        farmer = self.account("code_unverified_farmer", "Farmer", verified=0)

        response = self.login("farmers", farmer)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.data,
            {
                "detail": "Account verification is required before login.",
                "code": "verification_required",
            },
        )

    def test_cannot_use_farmer_login(self):
        response = self.login("farmers", self.buyer)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.data,
            {
                "detail": "This account cannot use farmer login.",
                "code": "wrong_role_login",
            },
        )

    def test_cannot_log_in_here(self):
        unverified = self.account("code_unverified_buyer", "Bulk_Buyer", verified=0)
        for section, user in (
            ("businesses", self.farmer),
            ("businesses", unverified),
            ("movers", self.buyer),
            ("logistics", self.farmer),
        ):
            with self.subTest(section=section, user=user.username):
                response = self.login(section, user)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(
                    response.data,
                    {
                        "detail": "This account cannot log in here.",
                        "code": "cannot_log_in_here",
                    },
                )

    def test_a_wrong_password_is_unchanged(self):
        response = APIClient().post(
            "/api/farmers/login/",
            {"username": self.farmer.username, "password": "wrong"},
            format="json",
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data, {"detail": "Invalid username or password."})


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(OPENROUTESERVICE_API_KEY="test-key", OSRM_URL="")
class DeliveryFeeCodeTests(OrderFlowTestBase):
    """The quote, a proposal and a batch item, each refused for one reason."""

    def setUp(self):
        super().setUp()
        cache.clear()
        # The real router, asked over a fake connection.
        real = patch.object(delivery_fees, "road_route", routing.road_route)
        real.start()
        self.addCleanup(real.stop)

    def quote(self):
        return self.buyer_api.get(
            QUOTE.format(self.listing.pk),
            {"quantity_kg": "10", "delivery_choice": "delivery"},
        )

    def batch(self):
        item = {
            "listing_id": self.listing.pk,
            "quantity_kg": "10.00",
            "agreed_price_per_kg": "35.00",
            "idempotency_key": str(uuid.uuid4()),
        }
        return self.buyer_api.post(BATCH, {"items": [item]}, format="json")

    def assert_refused(self, status, words, code):
        """The quote, a proposal and a batch: same status and words as
        before, with the code beside them."""
        response = self.quote()
        self.assertEqual(response.status_code, status, response.data)
        self.assertEqual(response.data, {"detail": words, "code": code})

        response = self.propose()
        self.assertEqual(response.status_code, status, response.data)
        self.assertEqual(response.data, {"delivery_choice": [words], "code": code})

        response = self.batch()
        self.assertEqual(response.status_code, status, response.data)
        self.assertEqual(
            response.data,
            {
                "detail": words,
                "code": code,
                "items": [{"delivery_choice": [words], "code": code}],
            },
        )

    def unpin(self, address, value=""):
        Address.objects.filter(pk=address.pk).update(gps_coordinates=value)

    def test_no_map_pin_on_the_business(self):
        self.unpin(self.buyer.businesses.get().address)
        self.assert_refused(400, delivery_fees.BUSINESS_NO_PIN, "map_pin_missing")
        self.assertIn("no map pin", delivery_fees.BUSINESS_NO_PIN)

    def test_no_map_pin_on_the_farm(self):
        self.unpin(self.farm_address)
        self.assert_refused(400, delivery_fees.FARM_NO_PIN, "map_pin_missing")
        self.assertIn("no map pin", delivery_fees.FARM_NO_PIN)

    def test_map_pin_is_not_valid(self):
        # A pin that doesn't read as a point counts as no pin before the
        # router is asked; past that check, the router's own words stand.
        self.unpin(self.farm_address, "north, east")
        with patch.object(delivery_fees, "has_pin", return_value=True):
            self.assert_refused(
                400,
                "Delivery Fee cannot be worked out: The address map pin is not valid.",
                "map_pin_invalid",
            )

    def test_no_road_route(self):
        with patch(
            "shared.routing.urllib.request.urlopen",
            side_effect=lambda *a, **k: fake_response({"routes": []}),
        ):
            self.assert_refused(
                400,
                "Delivery Fee cannot be worked out: "
                "No road route was found between these places.",
                "no_road_route",
            )

    def test_road_distance_unavailable(self):
        with (
            patch(
                "shared.routing.urllib.request.urlopen",
                side_effect=urllib.error.URLError("down"),
            ),
            self.assertLogs("shared.routing", "WARNING"),
        ):
            self.assert_refused(
                503,
                "Delivery Fee cannot be worked out: "
                "Road distance is unavailable right now.",
                "road_distance_unavailable",
            )

    @override_settings(OPENROUTESERVICE_API_KEY="", OSRM_URL="")
    def test_road_distance_not_configured(self):
        self.assert_refused(
            503,
            "Delivery Fee cannot be worked out: Road distance is not configured.",
            "road_distance_unavailable",
        )

    def test_an_oversized_order_is_unchanged(self):
        response = self.buyer_api.get(
            QUOTE.format(self.listing.pk),
            {"quantity_kg": "6000", "delivery_choice": "delivery"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data,
            {
                "detail": "Orders over 5,000 kg cannot be delivered; "
                "choose Buyer Pickup instead."
            },
        )

    def test_buyer_pickup_still_needs_no_pin(self):
        self.unpin(self.farm_address)
        response = self.propose(delivery_choice="buyer_pickup")
        self.assertEqual(response.status_code, 201, response.data)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RequestKeyCodeTests(OrderFlowTestBase):
    def test_a_reused_key_on_a_proposal(self):
        key = uuid.uuid4()
        self.assertEqual(self.propose(key=key).status_code, 201)

        response = self.propose(key=key, quantity="11.00")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data, {"detail": KEY_REUSED, "code": "request_key_reused"}
        )

    def test_a_reused_key_in_a_batch(self):
        key = str(uuid.uuid4())
        self.assertEqual(self.propose(key=key).status_code, 201)
        item = {
            "listing_id": self.listing.pk,
            "quantity_kg": "12.00",
            "agreed_price_per_kg": "35.00",
            "idempotency_key": key,
        }

        response = self.buyer_api.post(BATCH, {"items": [item]}, format="json")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data,
            {
                "detail": KEY_REUSED,
                "code": "request_key_reused",
                "items": [{"detail": KEY_REUSED, "code": "request_key_reused"}],
            },
        )

    def test_a_reused_key_on_a_v2_order(self):
        payload = {
            "listing_id": self.listing.pk,
            "quantity_kg": "5.00",
            "idempotency_key": str(uuid.uuid4()),
        }
        url = "/api/businesses/v2/orders/"
        first = self.buyer_api.post(url, payload, format="json")
        self.assertEqual(first.status_code, 201, first.data)

        response = self.buyer_api.post(
            url, {**payload, "quantity_kg": "6.00"}, format="json"
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data, {"detail": KEY_REUSED, "code": "request_key_reused"}
        )

    def test_a_retry_with_the_same_terms_is_unchanged(self):
        key = uuid.uuid4()
        first = self.propose(key=key)
        again = self.propose(key=key)
        self.assertEqual(again.status_code, 200)
        self.assertNotIn("code", again.data)
        self.assertEqual(again.data["order_id"], first.data["order_id"])
