from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory

from .models import Mover


class MoverModelTests(SimpleTestCase):
    def test_mover_uses_the_movers_table(self):
        self.assertEqual(Mover._meta.db_table, "MOVERS")
        field_names = {field.name for field in Mover._meta.get_fields()}
        self.assertIn("mover_name", field_names)
        self.assertFalse(any("business" in name for name in field_names))

    def test_registration_accepts_the_pre_rename_role_value(self):
        from .serializers import MoverRegistrationSerializer

        serializer = MoverRegistrationSerializer()
        self.assertEqual(serializer.validate_role("Logistics_Manager"), "Mover_Manager")
        self.assertEqual(serializer.validate_role("Mover_Manager"), "Mover_Manager")


class MoverRegistrationTests(SimpleTestCase):
    def setUp(self):
        # These tests run without a database; registration's phone-in-use
        # check (ticket 03) is covered by shared.test_account_rules.
        phone_check = patch(
            "movers.serializers.phone_number_in_use", return_value=False
        )
        phone_check.start()
        self.addCleanup(phone_check.stop)
        self.factory = APIRequestFactory()

    def test_movers_registration_rejects_bulk_buyer_role(self):
        from .views import register

        data = {
            "username": "manager",
            "password": "password",
            "first_name": "First",
            "last_name": "Last",
            "date_of_birth": "2000-01-01",
            "phone_number": "5550000",
            "company_name": "Fleet",
            "company_phone": "5550001",
            "company_email": "fleet@example.com",
            "role": "Bulk_Buyer",
        }
        request = self.factory.post("/api/movers/register/", data, format="json")
        response = register(request)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            [str(error) for error in response.data["role"]],
            ["Must be Mover_Manager."],
        )

    def test_duplicate_username_returns_field_error(self):
        from unittest.mock import patch

        from .views import register

        data = {
            "username": "manager",
            "password": "password",
            "first_name": "First",
            "last_name": "Last",
            "date_of_birth": "2000-01-01",
            "phone_number": "5550000",
            "company_name": "Fleet",
            "company_phone": "5550001",
            "company_email": "fleet@example.com",
            "role": "Mover_Manager",
            "personal_address": {
                "street_address": "1 Main St",
                "barangay": "Central",
                "municipality_city": "City",
                "province": "Province",
                "postal_code": "1000",
            },
            "company_address": {
                "street_address": "2 Main St",
                "barangay": "Central",
                "municipality_city": "City",
                "province": "Province",
                "postal_code": "1000",
            },
            "documents": [
                {"type": document_type, "url": "https://example.com/document"}
                for document_type in (
                    "ltfrb_franchise_for_trucking",
                    "vehicle_photo",
                    "vehicle_driver_license",
                    "national_id",
                    "official_receipt",
                    "certificate_of_registration",
                    "nbi_clearance",
                )
            ],
            "vehicle": {
                "model": "Truck",
                "plate_number": "ABC123",
                "max_weight_capacity_kg": "1000",
                "max_volume_capacity_m3": "10",
                "body_type": "Other",
                "is_refrigerated": True,
            },
        }

        with (
            patch("movers.views.resolve_enum_order_id", return_value=1),
            patch("movers.views.enum_rows", return_value=[(1, "Other")]),
            patch("movers.views.User.objects") as user_manager,
        ):
            user_manager.filter.return_value.exists.return_value = True
            response = register(
                self.factory.post("/api/movers/register/", data, format="json")
            )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data, {"username": ["This username is already in use."]}
        )
