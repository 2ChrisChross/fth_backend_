"""SMS notifications (capstone ticket 15): an Account that turned SMS on is
texted, at its verified phone, the notification kinds it chose. Texts fit one
SMS and carry the Order number; a failing provider never breaks a request."""

import os
from unittest import skipUnless
from unittest.mock import patch

from django.test import override_settings

from businesses.test_orders_v3 import OrderFlowTestBase
from shared import fake_sms, sms_catalogue
from shared.models import Notification, PhoneNumber, SmsSetting

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
FARMER_PHONE = "+639171110001"
BUYER_PHONE = "+639171110002"
CHANNELS = ["shared.sms_notifications.SmsChannel"]


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake", NOTIFICATION_CHANNELS=CHANNELS)
class SmsNotificationTests(OrderFlowTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        for user, number in ((cls.farmer, FARMER_PHONE), (cls.buyer, BUYER_PHONE)):
            PhoneNumber.objects.create(user=user, mobile_number=number, is_verified=1)
            SmsSetting.objects.create(user=user, enabled=True)

    def setUp(self):
        super().setUp()
        fake_sms.clear()

    def texts_to(self, phone):
        return [sent.text for sent in fake_sms.OUTBOX if sent.phone == phone]

    def propose_and_send(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.propose(quantity="10.00", price="35.00")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["order_id"]

    def test_an_opted_in_farmer_is_texted_a_proposal_with_how_to_answer(self):
        order_id = self.propose_and_send()
        [text] = self.texts_to(FARMER_PHONE)
        self.assertIn(f"Order {order_id}", text)
        self.assertIn("10kg V3 tomato at P35.00/kg", text)
        self.assertIn(f"ACCEPT {order_id}", text)
        self.assertIn(f"DECLINE {order_id}", text)
        self.assertLessEqual(len(text), 160)
        self.assertTrue(text.isascii())

    def test_the_buyer_is_texted_the_acceptance(self):
        order_id = self.propose_and_send()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.accept(order_id).status_code, 200)
        [text] = self.texts_to(BUYER_PHONE)
        self.assertIn(f"Order {order_id}", text)
        self.assertIn("You pay P", text)

    def test_nothing_is_texted_with_sms_off(self):
        SmsSetting.objects.filter(user=self.farmer).update(enabled=False)
        self.propose_and_send()
        self.assertEqual(self.texts_to(FARMER_PHONE), [])

    def test_only_the_kinds_the_account_chose_are_texted(self):
        SmsSetting.objects.filter(user=self.farmer).update(kinds=["payout.sent"])
        self.propose_and_send()
        self.assertEqual(self.texts_to(FARMER_PHONE), [])
        # The in-app notification is unaffected.
        self.assertTrue(
            Notification.objects.filter(user=self.farmer, kind="order.proposed")
        )

    def test_a_phone_that_is_not_verified_is_never_texted(self):
        PhoneNumber.objects.filter(user=self.farmer).update(is_verified=0)
        self.propose_and_send()
        self.assertEqual(fake_sms.OUTBOX, [])

    def test_texts_come_in_the_accounts_sms_language(self):
        extra = {"xx": {"order.proposed": "XX {order} ACCEPT {order}"}}
        SmsSetting.objects.filter(user=self.farmer).update(language="xx")
        with patch.dict(sms_catalogue.CATALOGUE, extra):
            order_id = self.propose_and_send()
        self.assertEqual(
            self.texts_to(FARMER_PHONE), [f"XX {order_id} ACCEPT {order_id}"]
        )

    def test_a_failing_provider_never_breaks_the_request(self):
        with patch.object(
            fake_sms.FakeSmsProvider, "send", side_effect=RuntimeError("down")
        ):
            self.propose_and_send()
        self.assertTrue(
            Notification.objects.filter(user=self.farmer, kind="order.proposed")
        )
