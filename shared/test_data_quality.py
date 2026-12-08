import os
from decimal import Decimal
from io import StringIO
from unittest import skipUnless

from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory

from businesses.models import BulkBuyer, OrderReservation
from farmers.models import Crop, CropCalendar, Farm, MarketplaceListing
from logistics.models import LogisticsCompany, Vehicle
from shared.models import Address, Order, PhoneNumber, User
from shared.pagination import paginated_response
from shared.phones import normalize_phone, phone_lookup_values
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


class PhoneNormalisationTests(SimpleTestCase):
    def test_ph_mobiles_become_e164(self):
        for raw in (
            "09171234567",
            "+639171234567",
            "639171234567",
            "9171234567",
            " 0917-123-4567 ",
            "+63 (917) 123 4567",
        ):
            with self.subTest(raw=raw):
                self.assertEqual(normalize_phone(raw), "+639171234567")

    def test_other_numbers_are_only_trimmed(self):
        self.assertEqual(normalize_phone(" 0451234567 "), "0451234567")  # landline
        self.assertEqual(normalize_phone("+15551234567"), "+15551234567")
        self.assertEqual(normalize_phone("12345"), "12345")
        self.assertIsNone(normalize_phone(None))

    def test_lookup_values_cover_every_stored_spelling(self):
        values = phone_lookup_values("0917 123 4567")
        for stored in ("+639171234567", "639171234567", "09171234567", "9171234567"):
            self.assertIn(stored, values)
        self.assertEqual(phone_lookup_values(""), [])
        self.assertEqual(phone_lookup_values("abc"), ["abc"])


class PaginationHelperTests(SimpleTestCase):
    def call(self, query, items=None):
        request = Request(APIRequestFactory().get("/api/things/" + query))
        return paginated_response(
            request, items or list(range(5)), lambda page: [x * 10 for x in page]
        )

    def test_without_limit_returns_the_legacy_plain_list(self):
        self.assertEqual(self.call("").data, [0, 10, 20, 30, 40])

    def test_envelope_with_next_and_previous_links(self):
        data = self.call("?limit=2&offset=2").data
        self.assertEqual(data["count"], 5)
        self.assertEqual(data["results"], [20, 30])
        self.assertIn("offset=4", data["next"])
        self.assertNotIn("offset", data["previous"])
        last = self.call("?limit=2&offset=4").data
        self.assertEqual(last["results"], [40])
        self.assertIsNone(last["next"])
        self.assertIsNone(self.call("?limit=2").data["previous"])

    def test_invalid_parameters_are_rejected(self):
        for query in ("?limit=0", "?limit=101", "?limit=x", "?limit=5&offset=-1"):
            with self.subTest(query=query):
                self.assertEqual(self.call(query).status_code, 400)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DataQualityDatabaseTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        cls.password = "TestPassword!482"
        cls.buyer = User.objects.create(
            username="quality_buyer",
            password_hash=make_password(cls.password),
            role=resolve_enum_order_id("role", "Bulk_Buyer"),
            is_verified=1,
        )
        cls.manager = User.objects.create(
            username="quality_manager",
            password_hash=make_password(cls.password),
            role=resolve_enum_order_id("role", "Logistics_Manager"),
            is_verified=1,
        )
        address = Address.objects.create(street_address="Farm road")
        BulkBuyer.objects.create(user=cls.buyer, address=address, business_name="B")
        cls.company = LogisticsCompany.objects.create(
            user=cls.manager,
            business_name="Carrier",
            contact_phone="1",
            contact_email="c@example.com",
        )
        farm = Farm.objects.create(user=cls.buyer, address=address)
        cls.crop = Crop.objects.create(farm=farm, available_stock_kg=Decimal("100"))
        calendar = CropCalendar.objects.create(crop=cls.crop, pickup_address=address)
        for title in ("A", "B", "C"):
            MarketplaceListing.objects.create(
                crop=cls.crop,
                calendar=calendar,
                listing_title=title,
                listing_price_per_kg=Decimal("2.00"),
                is_active=1,
            )

    def client_for(self, role, username):
        client = APIClient()
        tokens = client.post(
            f"/api/{role}/login/",
            {"username": username, "password": self.password},
            format="json",
        ).data
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        return client

    def assert_rejected(self, create):
        with self.assertRaises(IntegrityError), transaction.atomic():
            create()

    def test_database_rejects_invalid_values_on_new_rows(self):
        self.assert_rejected(
            lambda: Crop.objects.create(available_stock_kg=Decimal("-1"))
        )
        self.assert_rejected(lambda: Crop.objects.create(price_per_kg=Decimal("-1")))
        self.assert_rejected(lambda: MarketplaceListing.objects.create(is_active=5))
        self.assert_rejected(lambda: Order.objects.create(total_payment=Decimal("-1")))
        self.assert_rejected(lambda: User.objects.create(username="x", is_verified=7))
        self.assert_rejected(
            lambda: Vehicle.objects.create(max_weight_capacity_kg=Decimal("0"))
        )
        order = Order.objects.create(buyer=self.buyer)
        self.assert_rejected(
            lambda: OrderReservation.objects.create(
                order=order, crop=self.crop, status="lost"
            )
        )
        # Nulls are still allowed for the legacy nullable columns.
        Crop.objects.create(available_stock_kg=None, price_per_kg=None)

    def test_buyer_listings_paginate_only_when_asked(self):
        client = self.client_for("businesses", "quality_buyer")
        legacy = client.get("/api/businesses/listings/")
        self.assertEqual(len(legacy.data), 3)
        page = client.get("/api/businesses/listings/?limit=2")
        self.assertEqual(page.data["count"], 3)
        self.assertEqual([item["title"] for item in page.data["results"]], ["A", "B"])
        rest = client.get(page.data["next"])
        self.assertEqual([item["title"] for item in rest.data["results"]], ["C"])

    def test_order_list_query_count_does_not_grow_with_orders(self):
        client = self.client_for("businesses", "quality_buyer")
        listing = MarketplaceListing.objects.first()

        def place():
            response = client.post(
                "/api/businesses/orders/",
                {"listing_id": listing.pk, "quantity_kg": "1.00"},
                format="json",
            )
            self.assertEqual(response.status_code, 201, response.data)

        place()
        with CaptureQueriesContext(connection) as one_order:
            client.get("/api/businesses/orders/")
        place()
        place()
        with CaptureQueriesContext(connection) as three_orders:
            response = client.get("/api/businesses/orders/")
        self.assertEqual(len(response.data), 3)
        self.assertEqual(
            len(three_orders.captured_queries), len(one_order.captured_queries)
        )

    def test_logistics_lists_validate_pagination_parameters(self):
        client = self.client_for("logistics", "quality_manager")
        self.assertEqual(
            client.get("/api/logistics/vehicles/?limit=0").status_code, 400
        )
        response = client.get("/api/logistics/deliveries/?limit=10")
        self.assertEqual(response.data["count"], 0)

    def test_lookup_matches_numbers_stored_in_another_format(self):
        PhoneNumber.objects.create(user=self.buyer, mobile_number="09171234567")
        matches = User.objects.filter(
            phone_numbers__mobile_number__in=phone_lookup_values("+63 917 123 4567")
        )
        self.assertEqual(list(matches), [self.buyer])

    def test_normalize_command_is_a_dry_run_unless_applied(self):
        phone = PhoneNumber.objects.create(
            user=self.buyer, mobile_number="0917 1234567"
        )
        PhoneNumber.objects.create(user=self.manager, mobile_number="+639180000000")
        clash = PhoneNumber.objects.create(user=self.buyer, mobile_number="09180000000")
        out = StringIO()
        call_command("normalize_phone_numbers", stdout=out)
        self.assertIn("1 numbers to normalise, 1 conflicts", out.getvalue())
        phone.refresh_from_db()
        self.assertEqual(phone.mobile_number, "0917 1234567")
        call_command("normalize_phone_numbers", "--apply", stdout=StringIO())
        phone.refresh_from_db()
        clash.refresh_from_db()
        self.assertEqual(phone.mobile_number, "+639171234567")
        self.assertEqual(clash.mobile_number, "09180000000")

    def test_audit_reports_and_validates_clean_constraints(self):
        def validated():
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT convalidated FROM pg_constraint WHERE conname = %s",
                    ["crop_stock_nonnegative"],
                )
                return cursor.fetchone()[0]

        out = StringIO()
        call_command("audit_data_integrity", stdout=out)
        self.assertIn("crop_stock_nonnegative: 0 violating rows", out.getvalue())
        self.assertFalse(validated())
        call_command("audit_data_integrity", "--validate", stdout=StringIO())
        self.assertTrue(validated())
