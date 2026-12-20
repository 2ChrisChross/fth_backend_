"""Farmer V2 registration checks both addresses against Region III (ticket 22).

Over HTTP, with the real Region III catalogue and map; only the document
storage (R2) is faked.
"""

import os
from unittest import skipUnless
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from dashboard.test_region3 import BALER
from farmers.registration_v2 import DOCUMENT_TYPES
from shared.models import Address, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "uncommon-password-83915"


def fake_token(token):
    return {
        "key": f"pending/{token}",
        "doc_type": token,
        "content_type": "image/png",
        "size": 20,
    }


def payload(personal=None, farm=None, **overrides):
    personal = {**BALER, **(personal or {})}
    farm = {**BALER, "street_address": "Farm Road", **(farm or {})}
    return {
        "username": "region_farmer",
        "phonenumber": "09171239876",
        "password": PASSWORD,
        "password_confirm": PASSWORD,
        "role": "Farmer",
        "firstname": "Ana",
        "lastname": "Dela Cruz",
        "region": "Region III",
        "province": personal["province"],
        "municipality": personal["municipality_city"],
        "baranggay": personal["barangay"],
        "house_number": "12",
        "street": personal["street_address"],
        "postal_code": personal["postal_code"],
        "country": personal["country"],
        "personal_gps_coordinates": personal["gps_coordinates"],
        "farm_size": "2.5",
        "farm_size_unit": "hectare",
        "farm_region": "Region III",
        "farm_province": farm["province"],
        "farm_municipality": farm["municipality_city"],
        "farm_barangay": farm["barangay"],
        "farm_street": farm["street_address"],
        "farm_postal_code": farm["postal_code"],
        "farm_country": farm["country"],
        "farm_gps_coordinates": farm["gps_coordinates"],
        "uploads": list(DOCUMENT_TYPES),
        **overrides,
    }


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@patch("farmers.r2.delete_object")
@patch("farmers.r2.copy_object")
@patch("farmers.r2.verify_upload", return_value='"etag"')
@patch("farmers.r2.read_upload_token", side_effect=fake_token)
class FarmerRegistrationRegionIIITests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def register(self, data):
        return APIClient().post("/api/farmers/v2/register/", data, format="json")

    def test_addresses_inside_region_iii_register(self, *mocks):
        response = self.register(payload())

        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(pk=response.data["user_id"])
        self.assertEqual(user.personal_address.municipality_city, "Baler")
        self.assertEqual(
            user.personal_address.gps_coordinates, BALER["gps_coordinates"]
        )

    def test_no_house_number_or_street_registers_with_a_blank_street(self, *mocks):
        # Capstone ticket 46: the fields left out, or sent blank.
        for number, blanks in enumerate(
            (
                None,
                {"house_number": "", "street": "", "farm_street": ""},
                {"house_number": " ", "street": "  ", "farm_house_number": " "},
            )
        ):
            with self.subTest(blanks=blanks):
                data = payload(
                    username=f"no_street_{number}", phonenumber=f"0917123000{number}"
                )
                for field in ("house_number", "street", "farm_street"):
                    del data[field]
                data.update(blanks or {})
                response = self.register(data)

                self.assertEqual(response.status_code, 201, response.data)
                user = User.objects.get(pk=response.data["user_id"])
                farm = user.farms.get()
                self.assertEqual(user.personal_address.street_address, "")
                self.assertEqual(farm.address.street_address, "")
                self.assertEqual(user.personal_address.barangay, "Barangay I")

    def test_residence_outside_the_catalogue_is_refused(self, *mocks):
        outside = {
            "province": "Laguna",
            "municipality_city": "Calamba",
            "barangay": "Real",
            "postal_code": "4027",
            "gps_coordinates": "14.2117, 121.1653",
        }
        response = self.register(payload(personal=outside))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["personal_address"],
            ["Select a valid Region III province, city or municipality, and barangay."],
        )
        self.assertNotIn("farm_address", response.data)
        self.assertFalse(User.objects.filter(username="region_farmer").exists())

    def test_farm_pin_that_does_not_match_its_barangay_is_refused(self, *mocks):
        addresses_before = Address.objects.count()
        response = self.register(payload(farm={"barangay": "Barangay II"}))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["farm_address"],
            ["The pin does not match the selected province, city, and barangay."],
        )
        self.assertNotIn("personal_address", response.data)
        self.assertEqual(Address.objects.count(), addresses_before)

    def test_wrong_postal_code_is_refused(self, *mocks):
        response = self.register(payload(farm={"postal_code": "9999"}))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["farm_address"], ["The postal code for Baler is 3200."]
        )

    def test_missing_pin_asks_to_confirm_it(self, *mocks):
        data = payload()
        del data["personal_gps_coordinates"]
        response = self.register(data)

        self.assertEqual(response.status_code, 400)
        self.assertIn('"Confirm pin"', response.data["personal_address"][0])

    def test_both_addresses_are_reported_together(self, *mocks):
        response = self.register(
            payload(personal={"postal_code": "9999"}, farm={"barangay": "Barangay II"})
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.data), {"personal_address", "farm_address"})
