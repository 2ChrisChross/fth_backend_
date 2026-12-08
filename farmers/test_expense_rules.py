from decimal import Decimal

from django.test import SimpleTestCase

from farmers.marketplace import (
    ListingMarkupSerializer,
    ListingOperatingExpenseSerializer,
    suggested_price,
)


class ExpenseDateTests(SimpleTestCase):
    def test_date_is_optional_for_existing_clients_and_validated_when_provided(self):
        for date, valid in (
            (None, True),
            ("2026-12-01", True),
            ("2026-02-30", False),
        ):
            with self.subTest(date=date):
                serializer = ListingOperatingExpenseSerializer(
                    data={"tag": "Seeds", "amount": "10.00", "expense_date": date}
                )
                self.assertEqual(serializer.is_valid(), valid, serializer.errors)
        serializer = ListingOperatingExpenseSerializer(
            data={"tag": "Seeds", "amount": "10.00"}
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)


class SuggestedPriceTests(SimpleTestCase):
    def test_calculates_and_rounds_price_per_kg(self):
        self.assertEqual(
            suggested_price(Decimal("750.00"), Decimal("100.00"), Decimal("2.50")),
            Decimal("10.00"),
        )
        self.assertEqual(
            suggested_price(Decimal("1.00"), Decimal("6.00"), Decimal("0.00")),
            Decimal("0.17"),
        )
        self.assertEqual(
            suggested_price(Decimal("0.01"), Decimal("2.00"), Decimal("0.00")),
            Decimal("0.01"),
        )
        self.assertEqual(
            suggested_price(
                Decimal("99999999999900.00"), Decimal("1.00"), Decimal("0.01")
            ),
            Decimal("99999999999900.01"),
        )

    def test_missing_expenses_or_nonpositive_quantity_has_no_suggestion(self):
        for total, quantity in (
            (None, Decimal("10")),
            (Decimal("10"), None),
            (Decimal("10"), Decimal("0")),
        ):
            with self.subTest(total=total, quantity=quantity):
                self.assertIsNone(suggested_price(total, quantity, Decimal("2")))
        self.assertEqual(
            suggested_price(Decimal("0"), Decimal("1"), Decimal("2.50")),
            Decimal("2.50"),
        )

    def test_markup_validation(self):
        for amount, valid in (
            ("0", True),
            ("2.50", True),
            ("-1", False),
            ("0.001", False),
            ("10000000000.00", False),
            (None, False),
        ):
            with self.subTest(amount=amount):
                serializer = ListingMarkupSerializer(data={"markup_per_kg": amount})
                self.assertEqual(serializer.is_valid(), valid, serializer.errors)
