from decimal import Decimal
from unittest import mock
from unittest.mock import patch

from django.test import SimpleTestCase

from farmers import r2
from farmers.area_units import to_hectares
from farmers.registration import farm_address, residence_address
from farmers.registration_v2 import (
    DOCUMENT_TYPES,
    FarmerRegistrationV2Serializer,
)

# A real Region III address and pin (dashboard.test_region3.BALER).
BASE = {
    "username": "farmer_one",
    "phonenumber": "+639171234567",
    "password": "a-Long-Pass-123",
    "password_confirm": "a-Long-Pass-123",
    "firstname": "Juan",
    "lastname": "Cruz",
    "region": "Region III",
    "province": "Aurora",
    "municipality": "Baler",
    "baranggay": "Barangay I",
    "house_number": "1",
    "street": "Main",
    "postal_code": "3200",
    "country": "Philippines",
    "personal_gps_coordinates": "15.75999, 121.56087",
    "farm_size": "2.5",
    "farm_region": "Region III",
    "farm_province": "Aurora",
    "farm_municipality": "Baler",
    "farm_barangay": "Barangay I",
    "farm_street": "Farm Road",
    "farm_postal_code": "3200",
    "farm_country": "Philippines",
    "farm_gps_coordinates": "15.75999, 121.56087",
}


class AreaUnitTests(SimpleTestCase):
    def test_conversion_rounds_half_up_to_two_places(self):
        self.assertEqual(to_hectares("2.5", "hectare"), Decimal("2.50"))
        self.assertEqual(to_hectares("10000", "square_meter"), Decimal("1.00"))
        self.assertEqual(to_hectares("1250", "square_meter"), Decimal("0.13"))
        self.assertEqual(to_hectares("11959.9", "square_yard"), Decimal("1.00"))

    def test_rejects_non_numbers(self):
        with self.assertRaises(ValueError):
            to_hectares("abc", "hectare")


class V2SerializerTests(SimpleTestCase):
    def setUp(self):
        super().setUp()
        # These tests run without a database; registration's phone-in-use
        # check (ticket 03) is covered by shared.test_account_rules.
        phone_check = patch(
            "farmers.serializers.phone_number_in_use", return_value=False
        )
        phone_check.start()
        self.addCleanup(phone_check.stop)

    def serializer(self, **overrides):
        return self.serializer_for({**BASE, **overrides})

    def serializer_for(self, data):
        data = {"uploads": ["t"] * len(DOCUMENT_TYPES), **data}
        payloads = [{"doc_type": doc_type} for doc_type in DOCUMENT_TYPES]
        patcher = mock.patch.object(r2, "read_upload_token", side_effect=payloads)
        patcher.start()
        self.addCleanup(patcher.stop)
        serializer = FarmerRegistrationV2Serializer(data=data)
        with mock.patch.object(
            FarmerRegistrationV2Serializer, "validate_username", lambda s, v: v
        ):
            serializer.is_valid()
        return serializer

    def test_farm_house_number_is_optional_and_size_converted(self):
        serializer = self.serializer(farm_size="25000", farm_size_unit="square_meter")
        self.assertNotIn("farm_house_number", serializer.errors, serializer.errors)
        self.assertNotIn("farm_size", serializer.errors, serializer.errors)
        self.assertEqual(serializer.validated_data["farm_size"], Decimal("2.50"))
        self.assertEqual(serializer.validated_data["farm_house_number"], "")

    def test_house_numbers_and_streets_may_be_left_out(self):
        # Capstone ticket 46: missing, blank or only spaces.
        missing = {
            key: value
            for key, value in BASE.items()
            if key not in ("house_number", "street", "farm_street")
        }
        for data in (
            missing,
            {**BASE, "house_number": "", "street": "", "farm_street": ""},
            {**BASE, "house_number": " ", "street": "  ", "farm_street": "   "},
        ):
            with self.subTest(data={k: v for k, v in data.items() if "street" in k}):
                serializer = self.serializer_for({**data, "farm_house_number": ""})
                self.assertTrue(serializer.is_valid(), serializer.errors)
                valid = serializer.validated_data
                self.assertEqual(residence_address(valid)["street_address"], "")
                self.assertEqual(farm_address(valid)["street_address"], "")

    def test_a_house_number_without_a_street_stands_alone(self):
        serializer = self.serializer(house_number="12", street="")
        self.assertTrue(serializer.is_valid(), serializer.errors)
        address = residence_address(serializer.validated_data)
        self.assertEqual(address["street_address"], "12")

    def test_the_barangay_town_province_and_pins_are_still_required(self):
        for field in (
            "baranggay",
            "municipality",
            "province",
            "farm_barangay",
            "farm_municipality",
            "farm_province",
        ):
            with self.subTest(field=field):
                data = {**BASE, "street": "", "farm_street": ""}
                del data[field]
                self.assertIn(field, self.serializer_for(data).errors)
        for pin, address in (
            ("personal_gps_coordinates", "personal_address"),
            ("farm_gps_coordinates", "farm_address"),
        ):
            with self.subTest(pin=pin):
                data = {**BASE, "street": "", "farm_street": ""}
                del data[pin]
                self.assertIn(address, self.serializer_for(data).errors)

    def test_unrealistic_farm_sizes_are_rejected(self):
        self.assertIn("farm_size", self.serializer(farm_size="0.05").errors)
        self.assertIn("farm_size", self.serializer(farm_size="1000.5").errors)
        self.assertIn(
            "farm_size",
            self.serializer(farm_size="500", farm_size_unit="square_meter").errors,
        )

    def test_addresses_are_checked_against_region_iii(self):
        errors = self.serializer(farm_postal_code="9999").errors
        self.assertEqual(errors["farm_address"], ["The postal code for Baler is 3200."])
        self.assertNotIn("personal_address", errors)

    def test_password_confirmation_and_lengths(self):
        self.assertIn(
            "password_confirm", self.serializer(password_confirm="different").errors
        )
        self.assertIn("street", self.serializer(street="x" * 221).errors)
        self.assertIn("house_number", self.serializer(house_number="9" * 31).errors)


class ProfilePhotoRuleTests(SimpleTestCase):
    def test_profile_photo_must_be_an_image(self):
        with self.assertRaises(r2.UploadError):
            r2.create_upload_slot(r2.PROFILE_PHOTO, "application/pdf", 100)
