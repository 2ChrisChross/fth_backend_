"""Capstone ticket 48 for Buyers: registering without a map pin, and a
Business (or a Farm) without one gets no Delivery quote while Buyer Pickup
still works. Over HTTP with the real Region III check; R2 is faked."""

import os
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from businesses.registration_v2 import DOCUMENT_TYPES, PREFIX
from businesses.test_orders_v3 import OrderFlowTestBase
from dashboard.test_region3 import BALER
from shared.map_pins import add_pin
from shared.models import Address, User
from shared.serializers import AddressInputSerializer

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "uncommon-password-83915"
NO_PIN = {k: v for k, v in BALER.items() if k != "gps_coordinates"} | {"no_pin": True}
BUSINESS_HOLD = (
    "Your Business address has no map pin yet, so no Delivery Fee can be worked "
    'out. Add it with "Add map pin" in the app, or choose Buyer Pickup.'
)
FARM_HOLD = (
    "This Farm has no map pin yet, so no Delivery Fee can be worked out. Choose "
    "Buyer Pickup, or ask the Farmer to add the pin."
)


def fake_token(name):
    return {
        "key": "pending/" + name,
        "doc_type": PREFIX + name,
        "content_type": "image/png",
        "size": 20,
    }


class AddressInputNoPinTests(SimpleTestCase):
    """The address object of Buyer and Mover registration, V1 and V2."""

    def test_no_pin_is_read_and_a_pin_with_it_is_refused(self):
        serializer = AddressInputSerializer(data=NO_PIN)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertIs(serializer.validated_data["no_pin"], True)

        serializer = AddressInputSerializer(data={**BALER, "no_pin": True})
        self.assertFalse(serializer.is_valid())
        self.assertEqual(
            serializer.errors["non_field_errors"],
            ["Send a map pin or no_pin, not both."],
        )

    def test_without_no_pin_it_is_false(self):
        serializer = AddressInputSerializer(data=BALER)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertIs(serializer.validated_data["no_pin"], False)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@patch("farmers.r2.delete_object")
@patch("farmers.r2.copy_object")
@patch("farmers.r2.verify_upload", return_value='"etag"')
@patch("farmers.r2.read_upload_token", side_effect=fake_token)
class BuyerRegistrationWithoutAPinTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def payload(self, **addresses):
        return {
            "username": "unpinned_buyer",
            "password": PASSWORD,
            "password_confirm": PASSWORD,
            "first_name": "Bea",
            "last_name": "Santos",
            "date_of_birth": "1990-01-01",
            "phone_number": "09175550101",
            "business_name": "Baler Grocer",
            "role": "Bulk_Buyer",
            "personal_address": BALER,
            "business_address": NO_PIN,
            "uploads": list(DOCUMENT_TYPES),
            **addresses,
        }

    def register(self, data):
        return APIClient().post("/api/businesses/v2/register/", data, format="json")

    def test_the_business_address_registers_without_a_pin_when_it_says_so(self, *m):
        response = self.register(self.payload())

        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(pk=response.data["user_id"])
        self.assertEqual(user.businesses.get().address.gps_coordinates, "")
        self.assertEqual(
            user.personal_address.gps_coordinates, BALER["gps_coordinates"]
        )

    def test_without_a_pin_the_place_is_still_checked(self, *m):
        for field, value in (("barangay", "Nowhere"), ("province", "Laguna")):
            with self.subTest(field=field):
                response = self.register(
                    self.payload(business_address={**NO_PIN, field: value})
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    response.data["business_address"],
                    [
                        "Select a valid Region III province, city or "
                        "municipality, and barangay."
                    ],
                )

    def test_a_missing_pin_without_no_pin_is_still_refused(self, *m):
        response = self.register(
            self.payload(business_address={**NO_PIN, "no_pin": False})
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Confirm pin", str(response.data["business_address"]))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DeliveryQuoteWithoutAPinTests(OrderFlowTestBase):
    def quote(self, choice="delivery"):
        return self.buyer_api.get(
            f"/api/businesses/v3/listings/{self.listing.pk}/quote/",
            {"quantity_kg": "10", "delivery_choice": choice},
        )

    def unpin(self, address):
        Address.objects.filter(pk=address.pk).update(gps_coordinates="")

    def business_address(self):
        return self.buyer.businesses.get().address

    def test_a_business_without_a_pin_gets_no_delivery_quote(self):
        self.unpin(self.business_address())

        response = self.quote()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], BUSINESS_HOLD)
        self.road_distance.assert_not_called()
        response = self.propose()
        self.assertEqual(response.status_code, 400)
        self.assertIn("no map pin yet", str(response.data))

    def test_buyer_pickup_works_without_a_pin(self):
        self.unpin(self.business_address())

        response = self.quote("buyer_pickup")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["delivery_fee"], Decimal("0.00"))
        response = self.propose(delivery_choice="buyer_pickup")
        self.assertEqual(response.status_code, 201, response.data)

    def test_a_farm_without_a_pin_gets_no_delivery_quote_either(self):
        self.unpin(self.farm_address)

        response = self.quote()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], FARM_HOLD)

    def test_the_hold_lifts_once_the_business_is_pinned(self):
        address = self.business_address()
        Address.objects.filter(pk=address.pk).update(
            gps_coordinates="",
            barangay=BALER["barangay"],
            municipality_city=BALER["municipality_city"],
            province=BALER["province"],
        )
        address.refresh_from_db()
        add_pin(address, BALER["gps_coordinates"])

        response = self.quote()

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["distance_km"], Decimal("30.00"))
