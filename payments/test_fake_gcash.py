"""Fake GCash: a pretend gateway for development, so a Buyer can pay without
Xendit (and without real money) by scanning a QR code on a checkout page this
backend serves. It only runs with DEBUG on. A pretend payment goes through
the same apply_charge_event as a real Xendit webhook."""

import os
from decimal import Decimal
from unittest import skipUnless

from django.test import SimpleTestCase, override_settings

from businesses.models import OrderTerms
from movers.test_trips_v3 import TripsV3TestBase
from payments.fake_gcash import FakeGateway
from payments.gateway import PaymentsUnavailable, get_gateway
from payments.models import Payment, Payout
from shared.models import PayoutAccount

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
FAKE = {"PAYMENTS_GATEWAY": "fake", "DEBUG": True}


class FakeGatewayConfigurationTests(SimpleTestCase):
    @override_settings(**FAKE)
    def test_fake_gateway_runs_in_development(self):
        self.assertIsInstance(get_gateway(), FakeGateway)

    @override_settings(PAYMENTS_GATEWAY="fake", DEBUG=False)
    def test_fake_gateway_is_refused_without_debug(self):
        with self.assertRaisesMessage(PaymentsUnavailable, "DEBUG"):
            get_gateway()

    def test_checkout_page_is_on_the_server_the_buyer_came_from(self):
        charge = FakeGateway().create_gcash_charge(
            "fth-order-7-abc",
            Decimal("579.00"),
            "http://192.168.1.5:8000/dashboard/?payment=success&order=7",
            "http://192.168.1.5:8000/dashboard/?payment=failed&order=7",
        )
        self.assertTrue(charge.gateway_reference.startswith("fake_"))
        self.assertEqual(
            charge.checkout_url,
            "http://192.168.1.5:8000/api/payments/fake-gcash/fth-order-7-abc/",
        )

    def test_payouts_are_accepted_at_once(self):
        result = FakeGateway().send_gcash_payout(
            "fth-payout-1-1", Decimal("350.00"), "+639170000002", "Ana", "note"
        )
        self.assertTrue(result.gateway_reference.startswith("fake_payout_"))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(**FAKE)
class FakeGcashCheckoutTests(TripsV3TestBase):
    def setUp(self):
        super().setUp()
        PayoutAccount.objects.create(user=self.farmer, gcash_number="+639170000002")
        PayoutAccount.objects.create(user=self.haul.user, gcash_number="+639170000003")

    def arrived_order(self):
        order_id = self.accepted_order()
        self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.assertEqual(self.arrive(order_id).status_code, 200)
        return order_id

    def start(self, order_id):
        response = self.buyer_api.post(f"/api/businesses/v3/orders/{order_id}/pay/")
        self.assertEqual(response.status_code, 201, response.data)
        return Payment.objects.get(pk=response.data["payment_id"])

    def page(self, payment):
        return f"/api/payments/fake-gcash/{payment.reference_id}/"

    def test_checkout_page_shows_the_amount_and_a_qr_code(self):
        payment = self.start(self.arrived_order())
        self.assertEqual(payment.gateway, "fake")

        response = self.client.get(payment.checkout_url)

        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("579.00", html)
        self.assertIn("<svg", html)
        self.assertIn("Development only", html)
        # The QR code opens the phone's version of this same page.
        self.assertIn(f"{payment.checkout_url}?from=qr", html)

    def test_paying_completes_the_order_and_sends_both_payouts(self):
        order_id = self.arrived_order()
        payment = self.start(order_id)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.page(payment), {"action": "pay", "from": "qr"}
            )

        self.assertContains(response, "Paid")
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertEqual(OrderTerms.objects.get(order_id=order_id).status, "completed")
        payouts = Payout.objects.filter(order_id=order_id)
        self.assertEqual(sorted(p.status for p in payouts), [Payout.Status.SENT] * 2)

    def test_the_browser_that_started_is_sent_back_once_paid(self):
        payment = self.start(self.arrived_order())
        self.assertContains(self.client.get(payment.checkout_url), "refresh")
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.page(payment), {"action": "pay", "from": "qr"})

        response = self.client.get(payment.checkout_url)

        self.assertEqual(response.status_code, 302)
        self.assertIn("payment=success", response["Location"])
        self.assertContains(self.client.get(f"{self.page(payment)}?from=qr"), "Paid")

    def test_declining_fails_the_payment_and_the_buyer_can_try_again(self):
        order_id = self.arrived_order()
        payment = self.start(order_id)

        response = self.client.post(self.page(payment), {"action": "decline"})

        self.assertIn("payment=failed", response["Location"])
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.FAILED)
        self.assertEqual(OrderTerms.objects.get(order_id=order_id).status, "arrived")
        self.assertNotEqual(self.start(order_id).pk, payment.pk)

    def test_paying_twice_changes_nothing_the_second_time(self):
        order_id = self.arrived_order()
        payment = self.start(order_id)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.page(payment), {"action": "pay"})
            self.client.post(self.page(payment), {"action": "pay"})

        self.assertEqual(Payout.objects.filter(order_id=order_id).count(), 2)

    def test_pretend_payouts_can_be_marked_received_or_failed(self):
        order_id = self.arrived_order()
        payment = self.start(order_id)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.page(payment), {"action": "pay"})
        farmer, fee = (
            Payout.objects.get(order_id=order_id, kind=kind)
            for kind in (Payout.Kind.FARMER, Payout.Kind.DELIVERY_FEE)
        )

        listing = self.client.get("/api/payments/fake-gcash/payouts/")
        self.assertContains(listing, farmer.reference_id)

        self.client.post(
            "/api/payments/fake-gcash/payouts/",
            {"payout": farmer.pk, "action": "received"},
        )
        self.client.post(
            "/api/payments/fake-gcash/payouts/",
            {"payout": fee.pk, "action": "failed"},
        )

        farmer.refresh_from_db()
        fee.refresh_from_db()
        self.assertEqual(farmer.status, Payout.Status.SUCCEEDED)
        self.assertEqual(fee.status, Payout.Status.FAILED)

    def test_pages_are_gone_without_debug_or_the_fake_gateway(self):
        payment = self.start(self.arrived_order())
        with override_settings(DEBUG=False):
            self.assertEqual(self.client.get(self.page(payment)).status_code, 404)
            self.assertEqual(
                self.client.get("/api/payments/fake-gcash/payouts/").status_code, 404
            )
        with override_settings(PAYMENTS_GATEWAY="xendit"):
            self.assertEqual(self.client.get(self.page(payment)).status_code, 404)
