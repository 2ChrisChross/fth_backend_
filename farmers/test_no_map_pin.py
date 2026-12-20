"""Capstone ticket 48 for Farmers: registering without a map pin (V1, V2,
the web address check), and a Farm without one can't be listed until it is
pinned. Over HTTP; only the document storage (R2) is faked."""

import os
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from dashboard.test_region3 import BALER
from farmers.models import CropType, Farm
from farmers.test_registration_v2_region import PASSWORD, fake_token, payload
from farmers.test_sms_listings import SmsListingTestBase
from shared.map_pins import add_pin, has_pin
from shared.models import Address, SmsConfirmation, User
from shared.registration import resolve_enum_order_id
from shared.test_sms_inbound import FARMER_PHONE

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
NO_PIN_MESSAGE = "Add a map pin to this Farm before listing it."


def no_pin_payload(number=0, **overrides):
    data = payload(
        username=f"no_pin_farmer_{number}",
        phonenumber=f"0917555000{number}",
        personal_no_pin=True,
        farm_no_pin=True,
        **overrides,
    )
    del data["personal_gps_coordinates"]
    del data["farm_gps_coordinates"]
    return data


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@patch("farmers.r2.delete_object")
@patch("farmers.r2.copy_object")
@patch("farmers.r2.verify_upload", return_value='"etag"')
@patch("farmers.r2.read_upload_token", side_effect=fake_token)
class FarmerRegistrationWithoutAPinTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def register(self, data, version="v2/"):
        return APIClient().post(f"/api/farmers/{version}register/", data, format="json")

    def test_v2_registers_both_addresses_without_a_pin_when_it_says_so(self, *mocks):
        for number, blank_pins in enumerate(({}, {"farm_gps_coordinates": ""})):
            with self.subTest(blank_pins=blank_pins):
                response = self.register(no_pin_payload(number, **blank_pins))

                self.assertEqual(response.status_code, 201, response.data)
                user = User.objects.get(pk=response.data["user_id"])
                farm = user.farms.get()
                self.assertEqual(user.personal_address.gps_coordinates, "")
                self.assertEqual(farm.address.gps_coordinates, "")
                self.assertEqual(farm.address.barangay, "Barangay I")
                self.assertFalse(has_pin(farm.address))

    def test_v2_one_address_may_skip_while_the_other_is_pinned(self, *mocks):
        data = payload(farm_no_pin=True)
        del data["farm_gps_coordinates"]
        response = self.register(data)

        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(pk=response.data["user_id"])
        self.assertTrue(has_pin(user.personal_address))
        self.assertFalse(has_pin(user.farms.get().address))

    def test_v2_without_a_pin_still_needs_the_barangay_town_and_province(self, *mocks):
        for field, value in (
            ("farm_barangay", ""),
            ("farm_municipality", "Nowhere"),
            ("farm_province", "Laguna"),
        ):
            with self.subTest(field=field):
                response = self.register(no_pin_payload(**{field: value}))

                self.assertEqual(response.status_code, 400)
                self.assertIn(field if not value else "farm_address", response.data)
        self.assertFalse(User.objects.filter(username="no_pin_farmer_0").exists())

    def test_v2_a_missing_pin_without_the_skip_is_still_refused(self, *mocks):
        data = no_pin_payload()
        del data["farm_no_pin"]
        response = self.register(data)

        self.assertEqual(response.status_code, 400)
        self.assertIn("Confirm pin", str(response.data["farm_address"]))
        self.assertNotIn("personal_address", response.data)

    def test_v2_a_pin_and_the_skip_together_are_refused(self, *mocks):
        response = self.register(payload(farm_no_pin=True))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["farm_address"], ["Send a map pin or no_pin, not both."]
        )

    def test_v1_stores_no_pin_instead_of_the_region_when_it_says_so(self, *mocks):
        data = no_pin_payload(
            documents=[f"https://example.org/doc{index}.png" for index in range(4)]
        )
        del data["uploads"]
        response = self.register(data, version="")

        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(username="no_pin_farmer_0")
        self.assertEqual(user.personal_address.gps_coordinates, "")
        self.assertEqual(user.farms.get().address.gps_coordinates, "")

    def test_the_web_address_check_accepts_the_skip(self, *mocks):
        no_pin = {**BALER, "gps_coordinates": "", "no_pin": True}
        response = self.client.post(
            "/users/frontend_access/farmers/address-check/",
            {"personal_address": BALER, "farm_address": no_pin},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200, response.json())
        self.assertTrue(response.json()["farm_address"]["no_pin"])
        response = self.client.post(
            "/users/frontend_access/farmers/address-check/",
            {"personal_address": BALER, "farm_address": {**no_pin, "no_pin": False}},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FarmWithoutAPinListingTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        cls.farmer = User.objects.create(
            username="unpinned_farmer",
            password_hash=make_password(PASSWORD),
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=1,
        )
        place = {key: value for key, value in BALER.items() if key != "gps_coordinates"}
        cls.farm = Farm.objects.create(
            user=cls.farmer,
            address=Address.objects.create(**place, gps_coordinates=""),
            farm_name="Hilltop",
        )
        cls.crop_type = CropType.objects.create(
            crop_name="Tomato T48", category="vegetable"
        )

    def setUp(self):
        self.api = APIClient()
        response = self.api.post(
            "/api/farmers/login/",
            {"username": self.farmer.username, "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")

    def list_it(self, **overrides):
        return self.api.post(
            "/api/farmers/listings/",
            {
                "farm_id": self.farm.pk,
                "crop_type_id": self.crop_type.pk,
                "title": "Tomatoes",
                "price_per_kg": "40.00",
                "available_stock_kg": "100",
                "is_active": True,
                **overrides,
            },
            format="json",
        )

    def test_a_farm_without_a_pin_cannot_be_listed(self):
        response = self.list_it()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["farm_id"], [NO_PIN_MESSAGE])

    def test_a_hidden_listing_may_wait_but_cannot_be_put_up(self):
        response = self.list_it(is_active=False)
        self.assertEqual(response.status_code, 201, response.data)

        response = self.api.patch(
            f"/api/farmers/listings/{response.data['listing_id']}/",
            {"is_active": True},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["is_active"], [NO_PIN_MESSAGE])

    def test_the_hold_lifts_once_the_farm_is_pinned(self):
        add_pin(self.farm.address, BALER["gps_coordinates"])

        response = self.list_it()

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Decimal(response.data["price_per_kg"]), Decimal("40.00"))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FarmWithoutAPinSmsListTests(SmsListingTestBase):
    def test_list_by_text_is_refused_before_any_code_and_says_how_to_fix_it(self):
        Address.objects.filter(pk=self.farm_address.pk).update(gps_coordinates="")

        reply = self.reply(FARMER_PHONE, "LIST v3 tomato 50 45")

        self.assertIn("has no map pin yet, so it can't be listed", reply)
        self.assertIn("call Farm to Home", reply)
        self.assertLessEqual(len(reply), 160)
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_list_by_text_works_once_the_farm_is_pinned(self):
        _, done = self.confirm("LIST v3 tomato 50 45")
        self.assertIn("is up: 50kg V3 tomato", done)


class RegistrationPagesOfferTheSkipTests(TestCase):
    """Each portal's registration page offers "Can't use the map?" and the
    no-pin box under both pins; the Farmer's Add farm dialog does not."""

    def test_every_registration_page_offers_the_skip_for_both_addresses(self):
        pages = {
            "farmer_registration_preview": ("personal_", "farm_"),
            "buyer_web_register": ("personal_", "business_"),
            "mover_web_register": ("personal_", "company_"),
        }
        for name, prefixes in pages.items():
            with self.subTest(name):
                response = self.client.get(reverse(name))
                self.assertContains(response, "Can\u2019t use the map?", count=2)
                for prefix in prefixes:
                    self.assertContains(response, f'name="{prefix}no_pin"')
                self.assertContains(response, "shared/pin_skip.js")

    def test_the_add_farm_dialog_still_needs_a_pin(self):
        html = self.client.get(reverse("farmer_web_dashboard")).content.decode()
        self.assertNotIn("no_pin", html)
        self.assertIn("shared/map_pin.js", html)
