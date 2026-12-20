"""Farmer analytics (capstone ticket 04): GET /api/farmers/analytics/ over
fixed v3 Orders, including deleted and cancelled ones."""

import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest import skipUnless

from django.contrib.auth.hashers import make_password
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from businesses.models import OrderTerms
from farmers.models import Crop, CropType, Farm, MarketplaceListing
from shared.models import Address, Order, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "TestPassword!482"
S = OrderTerms.Status
URL = "/api/farmers/analytics/"
RANGE = {"from": "2026-10-01", "to": "2026-11-30"}


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FarmerAnalyticsTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        role = resolve_enum_order_id("role", "Farmer")
        buyer_role = resolve_enum_order_id("role", "Bulk_Buyer")

        def account(username, role_id):
            return User.objects.create(
                username=username,
                password_hash=make_password(PASSWORD),
                role=role_id,
                is_verified=1,
            )

        cls.farmer = account("t04_farmer", role)
        other_farmer = account("t04_other_farmer", role)
        cls.buyer = account("t04_buyer", buyer_role)
        farm = Farm.objects.create(
            user=cls.farmer,
            address=Address.objects.create(street_address="T04 farm road"),
            farm_name="Dela Cruz Farm",
        )
        tomato = CropType.objects.create(crop_name="T04 tomato")
        squash = CropType.objects.create(crop_name="T04 squash")
        cls.tomato = Crop.objects.create(farm=farm, crop_type=tomato)
        cls.squash = Crop.objects.create(farm=farm, crop_type=squash)

        def listing(crop, active=1):
            return MarketplaceListing.objects.create(
                crop=crop,
                listing_title="T04",
                listing_price_per_kg=40,
                is_active=active,
            )

        tomatoes = listing(cls.tomato)
        squashes = listing(cls.squash)
        listing(cls.tomato, active=0)
        other_farm = Farm.objects.create(
            user=other_farmer,
            address=Address.objects.create(street_address="T04 other road"),
        )
        other_crop = Crop.objects.create(farm=other_farm, crop_type=tomato)
        others = listing(other_crop)

        def order(on, crop, status, kg, price, proposed, **extra):
            deleted = extra.pop("deleted", False)
            farmer = extra.pop("farmer", cls.farmer)
            row = Order.objects.create(
                buyer=cls.buyer,
                total_payment=0,
                created_at=proposed,
                deleted_at=proposed if deleted else None,
            )
            return OrderTerms.objects.create(
                order=row,
                listing=on,
                crop=crop,
                farmer=farmer,
                status=status,
                quantity_kg=Decimal(kg),
                agreed_price_per_kg=Decimal(price),
                proposed_at=proposed,
                **extra,
            )

        tomato_crop, squash_crop = cls.tomato, cls.squash
        # In October (Philippine days): 1.50 kg × ₱10.03 = ₱15.045, which
        # rounds half-up to ₱15.05.
        order(
            tomatoes, tomato_crop, S.COMPLETED, "1.50", "10.03", utc("2026-10-05T02:00")
        )
        # 00:30 on 1 October in Manila is still 30 September in UTC.
        order(tomatoes, tomato_crop, S.CANCELLED, "50", "40", utc("2026-09-30T16:30"))
        # In November. Staff settled a Problem: the Farmer's Payout is ₱100 less.
        order(
            tomatoes,
            tomato_crop,
            S.COMPLETED,
            "10",
            "40",
            utc("2026-11-10T02:00"),
            farmer_shortfall=Decimal("100"),
        )
        order(
            squashes,
            squash_crop,
            S.ACCEPTED,
            "20",
            "30",
            utc("2026-11-12T02:00"),
            is_preorder=True,
        )
        order(tomatoes, tomato_crop, S.PICKED_UP, "5", "40", utc("2026-11-20T02:00"))
        order(squashes, squash_crop, S.ARRIVED, "2", "30", utc("2026-11-21T02:00"))
        order(tomatoes, tomato_crop, S.PROPOSED, "7", "40", utc("2026-11-25T02:00"))
        # Not counted: deleted, outside the range (1 December in Manila), or
        # another Farmer's.
        order(
            tomatoes,
            tomato_crop,
            S.COMPLETED,
            "99",
            "40",
            utc("2026-11-15T02:00"),
            deleted=True,
        )
        order(tomatoes, tomato_crop, S.COMPLETED, "99", "40", utc("2026-11-30T16:30"))
        order(
            others,
            other_crop,
            S.COMPLETED,
            "99",
            "40",
            utc("2026-11-15T02:00"),
            farmer=other_farmer,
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

    def analytics(self, **params):
        return self.api.get(URL, params)

    def test_totals_count_the_farmers_v3_orders_in_the_range(self):
        response = self.analytics(**RANGE)

        self.assertEqual(response.status_code, 200, response.data)
        data = response.data
        self.assertEqual((data["from"], data["to"]), ("2026-10-01", "2026-11-30"))
        self.assertEqual(data["active_listings"], 2)
        totals = data["totals"]
        self.assertEqual(totals["orders"], 7)
        self.assertEqual(
            totals["orders_by_status"],
            {
                "proposed": 1,
                "accepted": 1,
                "picked_up": 1,
                "arrived": 1,
                "completed": 2,
                "declined": 0,
                "withdrawn": 0,
                "lapsed": 0,
                "cancelled": 1,
                "unpaid": 0,
            },
        )
        self.assertEqual(totals["kg_sold"], Decimal("11.50"))
        # ₱15.05 + (₱400 − ₱100 shortfall)
        self.assertEqual(totals["revenue"], Decimal("315.05"))
        # ₱600 + ₱200 + ₱60 from Accepted, Picked Up and Arrived Orders.
        self.assertEqual(totals["estimated_revenue"], Decimal("860.00"))
        # In JSON, money and kilograms are numbers, as in v3 Orders.
        self.assertEqual(response.json()["totals"]["revenue"], 315.05)
        self.assertEqual(
            totals["preorders"],
            {
                "orders": 1,
                "kg_sold": Decimal("0.00"),
                "revenue": Decimal("0.00"),
                "estimated_revenue": Decimal("600.00"),
            },
        )

    def test_each_month_of_the_range_has_its_own_figures(self):
        months = self.analytics(**RANGE).data["by_month"]

        self.assertEqual([month["month"] for month in months], ["2026-10", "2026-11"])
        october, november = months
        self.assertEqual(october["orders"], 2)
        self.assertEqual(october["orders_by_status"]["cancelled"], 1)
        self.assertEqual(october["kg_sold"], Decimal("1.50"))
        self.assertEqual(october["revenue"], Decimal("15.05"))
        self.assertEqual(october["estimated_revenue"], Decimal("0.00"))
        self.assertEqual(november["orders"], 5)
        self.assertEqual(november["revenue"], Decimal("300.00"))
        self.assertEqual(november["estimated_revenue"], Decimal("860.00"))
        self.assertEqual(november["preorders"]["estimated_revenue"], Decimal("600.00"))

    def test_months_without_orders_are_listed_empty(self):
        months = self.analytics(**{"from": "2026-08-15", "to": "2026-10-03"}).data[
            "by_month"
        ]

        self.assertEqual(
            [(month["month"], month["orders"]) for month in months],
            [("2026-08", 0), ("2026-09", 0), ("2026-10", 1)],
        )

    def test_each_crop_has_its_listings_and_orders(self):
        crops = self.analytics(**RANGE).data["by_crop"]

        self.assertEqual(
            [(crop["crop_name"], crop["farm_name"]) for crop in crops],
            [("T04 squash", "Dela Cruz Farm"), ("T04 tomato", "Dela Cruz Farm")],
        )
        squash, tomato = crops
        self.assertEqual(squash["crop_id"], self.squash.pk)
        self.assertEqual(squash["active_listings"], 1)
        self.assertEqual(squash["orders"], 2)
        self.assertEqual(squash["estimated_revenue"], Decimal("660.00"))
        self.assertEqual(squash["preorders"]["orders"], 1)
        self.assertEqual(tomato["active_listings"], 1)
        self.assertEqual(tomato["orders"], 5)
        self.assertEqual(tomato["kg_sold"], Decimal("11.50"))
        self.assertEqual(tomato["revenue"], Decimal("315.05"))
        self.assertEqual(tomato["estimated_revenue"], Decimal("200.00"))

    def test_the_default_is_the_last_90_philippine_days(self):
        data = self.analytics().data

        today = timezone.localdate()
        self.assertEqual(data["to"], today.isoformat())
        self.assertEqual(data["from"], (today - timedelta(days=89)).isoformat())

    def test_a_bad_range_is_refused_with_the_field_named(self):
        cases = [
            ({"from": "2026-13-01"}, "from"),
            ({"to": "yesterday"}, "to"),
            ({"from": "2026-11-02", "to": "2026-11-01"}, "to"),
            ({"from": "2025-11-29", "to": "2026-11-30"}, "to"),
        ]
        for params, field in cases:
            with self.subTest(params=params):
                response = self.analytics(**params)
                self.assertEqual(response.status_code, 400, response.data)
                self.assertEqual(list(response.data), [field])
        # 366 days is the most.
        response = self.analytics(**{"from": "2025-11-30", "to": "2026-11-30"})
        self.assertEqual(response.status_code, 200, response.data)

    def test_only_a_signed_in_farmer_sees_analytics(self):
        self.assertEqual(APIClient().get(URL).status_code, 401)
