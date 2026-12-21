"""Ticket 17: GCash Payments through our payment layer and the Xendit sandbox.
No test calls the real gateway. Since ticket 40 a delivered Order is paid
once it has Arrived."""

import json
import os
from decimal import Decimal
from io import BytesIO
from unittest import skipUnless
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from businesses.cancellation import Requester
from businesses.models import OrderStatusChange, OrderTerms
from businesses.order_core import OrderFlowError
from businesses.order_flow import cancel
from movers.test_trips_v3 import TripsV3TestBase
from payments.gateway import Charge, GatewayError, PaymentsUnavailable, get_gateway
from payments.models import Payment, Payout
from payments.xendit import XenditGateway, parse_charge_event, verify_callback
from shared.models import Notification

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
SANDBOX = {
    "XENDIT_SECRET_KEY": "xnd_development_test",
    "XENDIT_CALLBACK_TOKEN": "callback-secret",
    "PAYMENTS_LIVE_MODE": False,
}
WEBHOOK = "/api/payments/xendit/webhook/"


class GatewayConfigurationTests(SimpleTestCase):
    @override_settings(XENDIT_SECRET_KEY="")
    def test_no_key_means_no_payments(self):
        with self.assertRaises(PaymentsUnavailable):
            get_gateway()

    @override_settings(XENDIT_SECRET_KEY="xnd_production_abc", PAYMENTS_LIVE_MODE=False)
    def test_a_live_key_needs_live_mode_switched_on(self):
        with self.assertRaisesMessage(PaymentsUnavailable, "Live payments"):
            get_gateway()
        with override_settings(PAYMENTS_LIVE_MODE=True):
            self.assertIsInstance(get_gateway(), XenditGateway)

    @override_settings(**SANDBOX)
    def test_sandbox_key_works_without_live_mode(self):
        self.assertIsInstance(get_gateway(), XenditGateway)


class Reply(BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def fake_xendit(sent, reply):
    """A stand-in for urlopen that records what we sent to Xendit."""

    def fake_urlopen(request, timeout):
        sent["url"] = request.full_url
        sent["headers"] = dict(request.header_items())
        sent["raw"] = request.data.decode()
        sent["body"] = json.loads(request.data, parse_float=Decimal)
        return Reply(json.dumps(reply).encode())

    return patch("payments.xendit.urllib.request.urlopen", fake_urlopen)


class XenditClientTests(SimpleTestCase):
    def test_gcash_charge_request_and_checkout_url(self):
        sent = {}
        reply = {
            "id": "ewc_123",
            "actions": {"mobile_web_checkout_url": "https://pay.example/1"},
        }
        with fake_xendit(sent, reply):
            charge = XenditGateway(
                "xnd_development_k", "https://api.x/"
            ).create_gcash_charge(
                "fth-order-1-a", Decimal("629.00"), "https://ok", "https://no"
            )
        self.assertEqual(charge, Charge("ewc_123", "https://pay.example/1"))
        self.assertEqual(sent["url"], "https://api.x/ewallets/charges")
        self.assertEqual(sent["body"]["channel_code"], "PH_GCASH")
        # The stored amount, written exactly: never passed through a float.
        self.assertEqual(sent["body"]["amount"], Decimal("629.00"))
        self.assertIn('"amount": 629.00,', sent["raw"])
        self.assertEqual(sent["body"]["currency"], "PHP")
        self.assertEqual(sent["headers"]["Idempotency-key"], "fth-order-1-a")
        self.assertTrue(sent["headers"]["Authorization"].startswith("Basic "))

    def test_payouts_send_the_exact_stored_amount(self):
        gateway = XenditGateway("xnd_development_k", "https://api.x")
        sent = {}
        with fake_xendit(sent, {"id": "disb_1", "status": "ACCEPTED"}):
            gateway.send_gcash_payout(
                "fth-payout-1-a", Decimal("4200.10"), "09171234567", "Ana", "Order 1"
            )
        self.assertEqual(sent["body"]["amount"], Decimal("4200.10"))
        self.assertIn('"amount": 4200.10,', sent["raw"])

        with fake_xendit(sent, {"id": "disb_2", "status": "ACCEPTED"}):
            gateway.send_gcash_payout(
                "fth-payout-2-a", Decimal("123456789012.35"), "09171234567", "Ana", "2"
            )
        self.assertEqual(sent["body"]["amount"], Decimal("123456789012.35"))
        self.assertIn('"amount": 123456789012.35,', sent["raw"])

    def test_an_amount_given_as_a_float_is_refused(self):
        sent = {}
        with fake_xendit(sent, {"id": "ewc_1"}):
            with self.assertRaises(TypeError):
                XenditGateway("k", "https://api.x").create_gcash_charge(
                    "r", 629.1, "a", "b"
                )
        self.assertEqual(sent, {})

    def test_gateway_failures_become_gateway_errors(self):
        import urllib.error

        with patch(
            "payments.xendit.urllib.request.urlopen",
            side_effect=urllib.error.URLError("down"),
        ):
            with self.assertRaises(GatewayError):
                XenditGateway("k", "https://api.x").create_gcash_charge(
                    "r", Decimal("1"), "a", "b"
                )

    @override_settings(XENDIT_CALLBACK_TOKEN="secret")
    def test_callback_token_must_match(self):
        self.assertTrue(verify_callback({"x-callback-token": "secret"}))
        self.assertFalse(verify_callback({"x-callback-token": "wrong"}))
        self.assertFalse(verify_callback({}))
        with override_settings(XENDIT_CALLBACK_TOKEN=""):
            self.assertFalse(verify_callback({"x-callback-token": ""}))

    def test_charge_events_are_parsed(self):
        event = parse_charge_event(
            {"webhook-id": "wh_1"},
            {
                "event": "ewallet.capture",
                "data": {
                    "id": "ewc_1",
                    "reference_id": "fth-order-1-a",
                    "status": "SUCCEEDED",
                    "charge_amount": 629,
                    "currency": "PHP",
                },
            },
        )
        self.assertEqual(event.status, "succeeded")
        self.assertEqual(event.amount, Decimal("629"))
        self.assertEqual(event.event_id, "wh_1")
        self.assertIsNone(parse_charge_event({}, {"event": "payout.done"}))
        # A refund someone makes by hand in Xendit is never read as a charge.
        refund = {
            "event": "ewallet.refund",
            "data": {
                "id": "ewr_1",
                "reference_id": "fth-order-1-a",
                "status": "SUCCEEDED",
            },
        }
        self.assertIsNone(parse_charge_event({}, refund))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(**SANDBOX)
class PaymentFlowTests(TripsV3TestBase):
    def setUp(self):
        super().setUp()
        self.charges = []

        def fake_charge(gateway, reference_id, amount, success_url, failure_url):
            self.charges.append((reference_id, amount, success_url))
            return Charge(f"ewc_{len(self.charges)}", "https://checkout.example/gcash")

        creator = patch.object(XenditGateway, "create_gcash_charge", fake_charge)
        creator.start()
        self.addCleanup(creator.stop)

    def arrived_order(self):
        """A Mover's Delivery that has Arrived: its Payment is requested."""
        order_id = self.chosen_order()
        self.assertEqual(self.plan([order_id]).status_code, 201)
        self.assertEqual(self.mover_step(order_id, "picked-up").status_code, 200)
        self.assertEqual(self.arrive(order_id).status_code, 200)
        return order_id

    def pay(self, order_id, client=None):
        return (client or self.buyer_api).post(
            f"/api/businesses/v3/orders/{order_id}/pay/"
        )

    def confirm(
        self,
        payment,
        status="SUCCEEDED",
        amount=None,
        webhook_id="wh_1",
        token="callback-secret",
    ):
        body = {
            "event": "ewallet.capture",
            "data": {
                "id": payment.gateway_reference,
                "reference_id": payment.reference_id,
                "status": status,
                "charge_amount": float(amount or payment.amount),
                "currency": "PHP",
            },
        }
        return self.client.post(
            WEBHOOK,
            data=json.dumps(body),
            content_type="application/json",
            headers={"x-callback-token": token, "webhook-id": webhook_id},
        )

    def status(self, order_id):
        return OrderTerms.objects.get(order_id=order_id).status

    def test_buyer_starts_one_gcash_payment_for_the_full_total(self):
        order_id = self.arrived_order()
        response = self.pay(order_id)
        self.assertEqual(response.status_code, 201, response.data)
        # 10 kg x ₱35 + Delivery Fee (49 + 6 x 30 km) = 350 + 229.
        self.assertEqual(response.data["amount"], Decimal("579.00"))
        self.assertEqual(
            response.data["checkout_url"], "https://checkout.example/gcash"
        )
        self.assertIn("payment=success", self.charges[0][2])
        again = self.pay(order_id)
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.data["payment_id"], response.data["payment_id"])
        self.assertEqual(len(self.charges), 1)
        detail = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data
        self.assertEqual(detail["payment"]["status"], "pending")

    def test_only_the_buyers_own_arrived_order_can_be_paid(self):
        proposed = self.propose().data["order_id"]
        self.assertEqual(self.pay(proposed).status_code, 409)
        accepted = self.accepted_order()
        early = self.pay(accepted)
        self.assertEqual(early.status_code, 409)
        self.assertIn("once it has arrived", early.data["detail"])
        order_id = self.arrived_order()
        other = self.login("businesses", self.other_buyer)
        self.assertEqual(self.pay(order_id, client=other).status_code, 404)
        self.assertEqual(self.charges, [])

    @override_settings(XENDIT_SECRET_KEY="")
    def test_unconfigured_payments_answer_503(self):
        self.assertEqual(self.pay(self.accepted_order()).status_code, 503)

    def test_confirmation_completes_the_order_exactly_once(self):
        order_id = self.arrived_order()
        self.pay(order_id)
        payment = Payment.objects.get(order_id=order_id)
        self.assertEqual(self.confirm(payment).data["outcome"], "paid")
        self.assertEqual(self.status(order_id), "completed")
        self.assertEqual(self.confirm(payment).data["outcome"], "duplicate")
        self.assertEqual(
            self.confirm(payment, webhook_id="wh_2").data["outcome"], "already"
        )
        self.assertEqual(
            OrderStatusChange.objects.filter(
                order_id=order_id, status="completed"
            ).count(),
            1,
        )
        for user in (self.farmer, self.buyer):
            self.assertEqual(
                Notification.objects.filter(user=user, kind="order.completed").count(),
                1,
            )
        self.assertEqual(self.pay(order_id).status_code, 409)

    def test_confirmations_with_a_bad_token_or_amount_are_rejected(self):
        order_id = self.arrived_order()
        self.pay(order_id)
        payment = Payment.objects.get(order_id=order_id)
        self.assertEqual(self.confirm(payment, token="forged").status_code, 401)
        self.assertEqual(
            self.confirm(payment, amount=Decimal("1.00"), webhook_id="wh_x").data[
                "outcome"
            ],
            "mismatch",
        )
        self.assertEqual(self.status(order_id), "arrived")

    def test_a_failed_payment_leaves_the_order_arrived_to_pay_again(self):
        order_id = self.arrived_order()
        self.pay(order_id)
        payment = Payment.objects.get(order_id=order_id)
        self.assertEqual(
            self.confirm(payment, status="FAILED").data["outcome"], "failed"
        )
        self.assertEqual(self.status(order_id), "arrived")
        # The Buyer can try again with a new charge.
        self.assertEqual(self.pay(order_id).status_code, 201)

    def test_money_arriving_for_a_closed_order_is_flagged(self):
        order_id = self.arrived_order()
        self.pay(order_id)
        payment = Payment.objects.get(order_id=order_id)
        # Staff can't cancel while the Payment is at the gateway (ticket 46).
        with self.assertRaisesMessage(OrderFlowError, "in progress at the gateway"):
            cancel(order_id, Requester.FARMER, "Cancelled while the Buyer paid")
        self.assertEqual(self.status(order_id), "arrived")
        # Should the Order be closed some other way, the money is flagged to
        # Staff, who sort it out by hand (ADR 0005). Nothing else changes: no
        # refund, no Payout, and the Order stays closed.
        OrderTerms.objects.filter(order_id=order_id).update(status="cancelled")
        self.assertEqual(self.confirm(payment).data["outcome"], "flagged")
        payment.refresh_from_db()
        self.assertTrue(payment.needs_attention)
        self.assertEqual(payment.status, "succeeded")
        self.assertEqual(self.status(order_id), "cancelled")
        self.assertFalse(Payout.objects.filter(order_id=order_id).exists())
        # A repeat confirmation changes nothing.
        self.assertEqual(
            self.confirm(payment, webhook_id="wh_2").data["outcome"], "already"
        )

    def test_refunds_and_amounts_owed_are_gone_from_the_database(self):
        from django.db import connection

        tables = connection.introspection.table_names()
        self.assertNotIn("REFUNDS", tables)
        self.assertNotIn("OWED_AMOUNTS", tables)

        def columns(table):
            with connection.cursor() as cursor:
                description = connection.introspection.get_table_description(
                    cursor, table
                )
            return {column.name for column in description}

        self.assertNotIn("deducted", columns("PAYOUTS"))
        self.assertIn("needs_attention", columns("PAYMENTS"))
        self.assertNotIn("needs_refund", columns("PAYMENTS"))

    def test_gateway_errors_answer_502_and_can_be_retried(self):
        order_id = self.arrived_order()
        with patch.object(
            XenditGateway,
            "create_gcash_charge",
            side_effect=GatewayError("The payment gateway is unavailable."),
        ):
            self.assertEqual(self.pay(order_id).status_code, 502)
        self.assertEqual(Payment.objects.get(order_id=order_id).status, "failed")
        self.assertEqual(self.pay(order_id).status_code, 201)
