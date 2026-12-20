"""The Staff Reference Prices page (capstone ticket 03): Staff record, edit
and retire Reference Prices per crop type, entered by hand from the
Department of Agriculture's price monitoring. Every change is audited, and
retired or replaced prices stay in the history."""

import os
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.test import TestCase
from django.utils import timezone

from dashboard.test_needs_attention import staff_user
from dashboard.test_produce_pages import audit, signed_in
from farmers.models import CropType, ReferencePrice

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PAGE = "/dashboard/reference-prices/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ReferencePricesPageTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        self.staff = staff_user("price_clerk", "farmers.manage_reference_prices")
        self.page = signed_in(self.staff)
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.today = timezone.localdate()

    def new_price(self, **changes):
        post = {
            "crop_type_id": self.tomato.pk,
            "low_price_per_kg": "40",
            "high_price_per_kg": "55.50",
            "market": "Balintawak Market, Quezon City",
            "observed_on": (self.today - timedelta(days=1)).isoformat(),
            "source": "DA Bantay Presyo",
        }
        return self.page.post(PAGE, {**post, **changes}, follow=True)

    def test_staff_record_a_reference_price_and_it_is_audited(self):
        page = self.new_price()
        self.assertContains(page, "Reference Price saved.")
        price = ReferencePrice.objects.get()
        self.assertEqual(
            (price.low_price_per_kg, price.high_price_per_kg),
            (Decimal("40.00"), Decimal("55.50")),
        )
        self.assertEqual(price.created_by, self.staff)
        _, new = audit("REFERENCE_PRICE_CREATED")
        self.assertEqual(new["market"], "Balintawak Market, Quezon City")
        self.assertContains(page, "₱40.00 – ₱55.50")
        self.assertContains(page, "DA Bantay Presyo")

    def test_staff_edit_a_reference_price_and_the_old_values_are_audited(self):
        self.new_price()
        price = ReferencePrice.objects.get()
        edit = self.page.get(PAGE, {"edit": price.pk})
        # An edit Staff can undo is saved at once (capstone ticket 47).
        self.assertNotContains(edit, 'data-confirm="Save the Reference Price')
        self.new_price(reference_price_id=price.pk, high_price_per_kg="60")
        price.refresh_from_db()
        self.assertEqual(price.high_price_per_kg, Decimal("60.00"))
        old, new = audit("REFERENCE_PRICE_UPDATED")
        self.assertEqual(
            (old["high_price_per_kg"], new["high_price_per_kg"]), ("55.50", "60.00")
        )

    def test_retiring_keeps_the_price_in_the_history(self):
        self.new_price()
        price = ReferencePrice.objects.get()
        page = self.page.post(PAGE, {"retire": price.pk}, follow=True)
        self.assertContains(page, "Reference Price retired.")
        price.refresh_from_db()
        self.assertIsNotNone(price.retired_at)
        self.assertEqual(price.retired_by, self.staff)
        audit("REFERENCE_PRICE_RETIRED")
        self.assertContains(page, "Retired")
        self.assertContains(page, "No Reference Prices in use")

    def test_a_replaced_price_moves_to_the_history(self):
        self.new_price(observed_on=(self.today - timedelta(days=9)).isoformat())
        self.new_price(low_price_per_kg="45", observed_on=self.today.isoformat())
        page = self.page.get(PAGE)
        in_use, history = page.content.decode().split('id="history"')
        self.assertIn("₱45.00", in_use)
        self.assertNotIn("₱40.00", in_use)
        self.assertIn("₱40.00", history)

    def test_an_old_reference_price_is_marked_old(self):
        self.new_price(observed_on=(self.today - timedelta(days=20)).isoformat())
        self.assertContains(self.page.get(PAGE), "Old: observed more than 14 days ago")

    def test_wrong_values_are_refused(self):
        tomorrow = (self.today + timedelta(days=1)).isoformat()
        for changes, error in (
            ({"low_price_per_kg": "x"}, "Prices must be numbers"),
            ({"low_price_per_kg": "-1"}, "Prices cannot be negative"),
            ({"high_price_per_kg": "30"}, "The high price cannot be below the low"),
            ({"market": " "}, "Enter the market or area"),
            ({"source": ""}, "Enter the source"),
            ({"observed_on": tomorrow}, "cannot be in the future"),
            ({"observed_on": "soon"}, "Enter the date it was observed"),
            ({"crop_type_id": "999999"}, "Choose a crop type"),
        ):
            with self.subTest(changes=changes):
                self.assertContains(self.new_price(**changes), error)
        self.assertFalse(ReferencePrice.objects.exists())

    def test_staff_without_the_permission_cannot_open_it(self):
        other = signed_in(staff_user("crop_clerk", "farmers.manage_crop_types"))
        self.assertEqual(other.get(PAGE).status_code, 403)
        self.assertEqual(other.post(PAGE, {"retire": 1}).status_code, 403)
