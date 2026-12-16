from unittest.mock import patch

from django.test import SimpleTestCase

from businesses.registration_v2 import (
    DOCUMENT_TYPES,
    PREFIX,
    BuyerRegistrationV2Serializer,
)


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
    @patch("businesses.registration_v2.check_address", return_value="Confirm pin.")
    def test_address_must_pass_confirmed_pin_validation(self, check, read_token):
        serializer = BuyerRegistrationV2Serializer(data=self.payload)
        self.assertFalse(serializer.is_valid())
        self.assertIn("personal_address", serializer.errors)
        read_token.assert_not_called()
