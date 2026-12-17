"""Ticket 49: each Fulfilment's rules are written down once, on the
Fulfilment choice, and every rule that depends on it asks there.

A Buyer Pickup is not delivered, so it has no Delivery Fee and is paid once
the Buyer has collected it (Picked Up). The Farmer delivering and a Mover
delivering are both delivered: a Delivery Fee, paid once Arrived (ADR 0005)."""

from decimal import Decimal

from django.test import SimpleTestCase

from businesses.models import OrderTerms
from businesses.order_core import full_total
from businesses.order_flow import awaiting_status

Fulfilment = OrderTerms.Fulfilment
Status = OrderTerms.Status


class FulfilmentRulesTests(SimpleTestCase):
    def test_each_fulfilment_says_whether_it_is_delivered_and_when_it_is_paid(self):
        self.assertEqual(
            {f.value: (f.delivered, f.paid_at) for f in Fulfilment},
            {
                "buyer_pickup": (False, Status.PICKED_UP),
                "farmer_delivers": (True, Status.ARRIVED),
                "mover": (True, Status.ARRIVED),
            },
        )

    def test_an_orders_terms_give_the_rules_of_its_stored_fulfilment(self):
        # Loaded from the database, the field is a plain string.
        terms = OrderTerms(fulfilment="buyer_pickup")
        self.assertIs(terms.fulfilment_rules, Fulfilment.BUYER_PICKUP)
        self.assertEqual(awaiting_status(terms), Status.PICKED_UP)

    def test_only_a_delivered_order_adds_its_delivery_fee(self):
        for fulfilment, total in (
            ("buyer_pickup", Decimal("100.00")),
            ("farmer_delivers", Decimal("150.00")),
            ("mover", Decimal("150.00")),
        ):
            terms = OrderTerms(
                fulfilment=fulfilment,
                quantity_kg=Decimal("10"),
                agreed_price_per_kg=Decimal("10"),
                delivery_fee=Decimal("50.00"),
            )
            self.assertEqual(full_total(terms), total, fulfilment)
