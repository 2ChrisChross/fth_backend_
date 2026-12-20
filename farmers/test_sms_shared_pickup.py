"""Capstone ticket 28: SHARE and NOSHARE by text, each confirmed with a
Confirmation Code, set the same flag as PUT v3/orders/<id>/shared-pickup/
with the same rules; what the API answers 409 becomes a reply."""

import os
from unittest import skipUnless

from django.test import override_settings

from farmers.test_group_pooling import PoolingTestBase
from farmers.test_sms_orders import code_in
from shared.models import PhoneNumber, SmsConfirmation
from shared.test_sms_inbound import FARMER_PHONE, TOKEN, InboundSmsTestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
OTHER_PHONE = "+639173330083"
HONEST = (
    "Orders open to shared pickup are shown to Movers first, so yours may be "
    "picked up sooner."
)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake", SMS_INBOUND_TOKEN=TOKEN)
class SharedPickupSmsTests(PoolingTestBase, InboundSmsTestBase):
    def shared(self, order_id):
        response = self.farmer_api.get(f"/api/farmers/v3/orders/{order_id}/")
        self.assertEqual(response.status_code, 200)
        return response.data["open_to_shared_pickup"]

    def confirm(self, body):
        asked = self.reply(FARMER_PHONE, body)
        self.assertIn("Reply YES", asked)
        return asked, self.reply(FARMER_PHONE, f"YES {code_in(asked)}")

    def test_share_round_trip(self):
        order_id = self.order(days=1)
        asked = self.reply(FARMER_PHONE, f"SHARE {order_id}")
        self.assertIn(f"Order {order_id}", asked)
        self.assertIn("10kg V3 tomato", asked)
        self.assertFalse(self.shared(order_id))  # not before YES
        done = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")
        self.assertIn(f"Order {order_id} is open to shared pickup", done)
        self.assertIn(HONEST, done)
        self.assertTrue(self.shared(order_id))

    def test_noshare_undoes_it(self):
        order_id = self.order(days=1)
        self.confirm(f"fth share #{order_id}")
        asked, done = self.confirm(f"NOSHARE {order_id}")
        self.assertIn(f"Order {order_id}", asked)
        self.assertIn(f"Order {order_id} is no longer open to shared pickup", done)
        self.assertFalse(self.shared(order_id))

    def test_saying_what_is_already_so_needs_no_code(self):
        order_id = self.order(days=1)
        self.assertIn("is not open", self.reply(FARMER_PHONE, f"NOSHARE {order_id}"))
        self.confirm(f"SHARE {order_id}")
        self.assertIn("already open", self.reply(FARMER_PHONE, f"SHARE {order_id}"))
        self.assertEqual(SmsConfirmation.objects.filter(used_at=None).count(), 0)

    def test_refused_when_not_accepted_or_not_mover_carried(self):
        proposed = self.propose().data["order_id"]
        pickup = self.order(days=1)
        self.terms_of(pickup).update(fulfilment="buyer_pickup")
        for order_id in (proposed, pickup):
            for word in ("SHARE", "NOSHARE"):
                with self.subTest(order_id=order_id, word=word):
                    text = self.reply(FARMER_PHONE, f"{word} {order_id}")
                    self.assertIn(f"Order {order_id} can't be shared", text)
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_the_rules_are_checked_again_at_yes(self):
        order_id = self.order(days=1)
        asked = self.reply(FARMER_PHONE, f"SHARE {order_id}")
        self.terms_of(order_id).update(status="picked_up")
        text = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")
        self.assertIn(f"Order {order_id} can't be shared", text)
        self.assertFalse(self.terms_of(order_id).get().open_to_shared_pickup)

    def test_another_farmers_order_is_not_found(self):
        order_id = self.order(days=1)
        PhoneNumber.objects.create(
            user=self.other_farmer, mobile_number=OTHER_PHONE, is_verified=1
        )
        text = self.reply(OTHER_PHONE, f"SHARE {order_id}")
        self.assertIn(f"no Order {order_id}", text)
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_help_names_share_and_noshare(self):
        text = self.reply(FARMER_PHONE, "HELP")
        self.assertIn("SHARE", text)
        self.assertIn("NOSHARE", text)
        self.assertIn("SHARE <Order no.>", self.reply(FARMER_PHONE, "HELP SHARE"))
        self.assertIn("NOSHARE <Order no.>", self.reply(FARMER_PHONE, "HELP NOSHARE"))
