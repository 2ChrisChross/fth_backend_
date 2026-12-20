"""Capstone ticket 48 for Movers: registering without a map pin, and a
Mover without one still sees every Open Delivery, only not filtered by the
distance from its address. Over HTTP with the real Region III check; R2 is
faked."""

import os
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.test import TestCase
from rest_framework.test import APIClient

from businesses.test_orders_v3 import PASSWORD, OrderFlowTestBase
from dashboard.test_region3 import BALER
from movers.models import Mover
from movers.test_registration_v2 import fake_token, payload
from shared.map_pins import add_pin
from shared.models import Address, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
URL = "/api/movers/open-deliveries/"
PLACE = {k: v for k, v in BALER.items() if k != "gps_coordinates"}
DISTANCE_HOLD = (
    "Your company address has no map pin yet, so the distance from it can't be "
    'worked out. Add it with "Add map pin" in the app; Open Deliveries still '
    "show without this filter."
)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@patch("farmers.r2.delete_object")
@patch("farmers.r2.copy_object")
@patch("farmers.r2.verify_upload", return_value='"etag"')
@patch("farmers.r2.read_upload_token", side_effect=fake_token)
class MoverRegistrationWithoutAPinTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def register(self, company):
        data = {**payload(), "personal_address": BALER, "company_address": company}
        return APIClient().post("/api/movers/v2/register/", data, format="json")

    def test_the_company_address_registers_without_a_pin_when_it_says_so(self, *m):
        response = self.register({**PLACE, "no_pin": True})

        self.assertEqual(response.status_code, 201, response.data)
        mover = Mover.objects.get(user_id=response.data["user_id"])
        self.assertEqual(mover.address.gps_coordinates, "")
        self.assertEqual(mover.address.municipality_city, "Baler")

    def test_without_a_pin_the_town_is_still_required(self, *m):
        response = self.register({**PLACE, "municipality_city": "", "no_pin": True})

        self.assertEqual(response.status_code, 400)
        self.assertIn("company_address", response.data)

    def test_a_missing_pin_without_no_pin_is_still_refused(self, *m):
        response = self.register(PLACE)

        self.assertEqual(response.status_code, 400)
        self.assertIn("Confirm pin", str(response.data["company_address"]))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class OpenDeliveriesWithoutAPinTests(OrderFlowTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        user = User.objects.create(
            username="unpinned_haul",
            password_hash=make_password(PASSWORD),
            role=resolve_enum_order_id("role", "Mover_Manager"),
            is_verified=1,
        )
        cls.haul = Mover.objects.create(
            user=user,
            mover_name="Unpinned Haul",
            address=Address.objects.create(**PLACE, gps_coordinates=""),
        )

    def setUp(self):
        super().setUp()
        self.mover_api = self.login("movers", self.haul.user)
        order_id = self.propose().data["order_id"]
        self.assertEqual(self.accept(order_id).status_code, 200)
        self.order_id = order_id

    def test_open_deliveries_are_still_shown_without_a_pin(self):
        response = self.mover_api.get(URL, {"sort": "distance"})

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([item["order_id"] for item in response.data], [self.order_id])

    def test_distance_from_the_company_is_refused_with_how_to_fix_it(self):
        for name in ("max_km_to_pickup", "max_km_from_dropoff"):
            with self.subTest(name=name):
                response = self.mover_api.get(URL, {name: "500"})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data[name], [DISTANCE_HOLD])

    def test_the_hold_lifts_once_the_company_is_pinned(self):
        add_pin(self.haul.address, BALER["gps_coordinates"])

        response = self.mover_api.get(URL, {"max_km_to_pickup": "500"})

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([item["order_id"] for item in response.data], [self.order_id])
