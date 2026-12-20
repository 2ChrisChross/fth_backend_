from unittest.mock import patch

from django.test import SimpleTestCase

from businesses.registration_v2 import (
    DOCUMENT_TYPES,
    PREFIX,
    BuyerRegistrationV2Serializer,
)
from dashboard.test_region3 import BALER


class BuyerRegistrationV2Tests(SimpleTestCase):
    def setUp(self):
        # These tests run without a database; registration's phone-in-use
        # check (ticket 03) is covered by shared.test_account_rules.
        phone_check = patch(
            "businesses.serializers.phone_number_in_use", return_value=False
        )
        phone_check.start()
        self.addCleanup(phone_check.stop)
        self.payload = {
            "username": "buyer",
            "password": "uncommon-password-83915",
            "password_confirm": "uncommon-password-83915",
            "first_name": "A",
            "last_name": "B",
            "date_of_birth": "1990-01-01",
            "phone_number": "123456789",
            "business_name": "Business",
            "role": "Bulk_Buyer",
            "personal_address": {
                "street_address": "Street",
                "barangay": "Barangay",
                "municipality_city": "City",
                "province": "Province",
                "postal_code": "1234",
                "gps_coordinates": "1, 2",
            },
            "business_address": {
                "street_address": "Street",
                "barangay": "Barangay",
                "municipality_city": "City",
                "province": "Province",
                "postal_code": "1234",
                "gps_coordinates": "1, 2",
            },
            "uploads": list(DOCUMENT_TYPES),
        }

    @patch("businesses.registration_v2.check_address", return_value=None)
    @patch("businesses.registration_v2.r2.read_upload_token")
    def test_requires_four_distinct_buyer_document_tokens(self, read_token, check):
        read_token.side_effect = lambda name: {
            "doc_type": PREFIX + name,
            "key": "pending/" + name,
        }
        serializer = BuyerRegistrationV2Serializer(data=self.payload)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(len(serializer.validated_data["upload_payloads"]), 4)
        self.payload["uploads"][3] = self.payload["uploads"][0]
        serializer = BuyerRegistrationV2Serializer(data=self.payload)
        self.assertFalse(serializer.is_valid())
        self.assertIn("uploads", serializer.errors)

    @patch("businesses.registration_v2.r2.read_upload_token")
    def test_addresses_need_no_street(self, read_token):
        # Capstone ticket 46, with the real Region III check.
        read_token.side_effect = lambda name: {
            "doc_type": PREFIX + name,
            "key": "pending/" + name,
        }
        without = {k: v for k, v in BALER.items() if k != "street_address"}
        for street in (None, "", "   "):
            with self.subTest(street=street):
                address = (
                    without if street is None else {**BALER, "street_address": street}
                )
                data = {
                    **self.payload,
                    "personal_address": address,
                    "business_address": address,
                }
                serializer = BuyerRegistrationV2Serializer(data=data)
                self.assertTrue(serializer.is_valid(), serializer.errors)
                for name in ("personal_address", "business_address"):
                    stored = serializer.validated_data[name]
                    self.assertEqual(stored["street_address"], "")

    @patch("businesses.registration_v2.r2.read_upload_token")
    def test_barangay_town_province_and_pin_are_still_required(self, read_token):
        for field in ("barangay", "municipality_city", "province", "gps_coordinates"):
            with self.subTest(field=field):
                address = {**BALER, "street_address": ""}
                del address[field]
                data = {
                    **self.payload,
                    "personal_address": address,
                    "business_address": BALER,
                }
                serializer = BuyerRegistrationV2Serializer(data=data)
                self.assertFalse(serializer.is_valid())
                self.assertIn("personal_address", serializer.errors)
        read_token.assert_not_called()

    @patch("businesses.registration_v2.r2.read_upload_token")
    @patch("businesses.registration_v2.check_address", return_value="Confirm pin.")
    def test_address_must_pass_confirmed_pin_validation(self, check, read_token):
        serializer = BuyerRegistrationV2Serializer(data=self.payload)
        self.assertFalse(serializer.is_valid())
        self.assertIn("personal_address", serializer.errors)
        read_token.assert_not_called()
