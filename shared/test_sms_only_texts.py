"""Capstone ticket 27: an SMS-only Account (a Farmer Staff registered for a
keypad phone, ticket 19) is texted, by default, every Order notification
that concerns its Farmer. Farmers with the app keep the two defaults, and
the SMS setting stays editable. No test reaches a real SMS provider."""

import os
from unittest import skipUnless

from django.test import override_settings

from businesses.test_cancellation import MoneyTestBase
from shared import fake_sms
from shared.models import PhoneNumber, SmsSetting

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
FARMER_PHONE = "+639171110071"
CHANNELS = ["shared.sms_notifications.SmsChannel"]
FARMER_KINDS = [
    "order.proposed",
    "preorder.short",  # architecture ticket 06
    "order.withdrawn",
    "order.cancelled",
    "order.lapsed",  # architecture ticket 06
    "delivery.chosen",
    "delivery.released",  # architecture ticket 06
    "delivery.unchosen",  # architecture ticket 06
    "order.picked_up",
    "order.problem",  # architecture ticket 06
    "order.problem_settled",  # architecture ticket 06
    "order.unpaid",  # architecture ticket 06
    "order.completed",
    "order.shared_pickup_suggested",  # ticket 28
    "order.rate_requested",  # ticket 37
    "rating.due",  # ticket 40
    "payout.sent",
    "crop_type.approved",  # ticket 43
    "crop_type.rejected",  # ticket 43
    "crop_type.matched",  # ticket 43
    "map_pin.missing",  # ticket 48
]


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake", NOTIFICATION_CHANNELS=CHANNELS)
class SmsOnlyFarmerTextTests(MoneyTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        PhoneNumber.objects.create(
            user=cls.farmer, mobile_number=FARMER_PHONE, is_verified=1
        )
        SmsSetting.objects.create(user=cls.farmer, enabled=True, sms_only=True)

    def setUp(self):
        super().setUp()
        fake_sms.clear()

    def farmer_texts(self):
        return [sent.text for sent in fake_sms.OUTBOX if sent.phone == FARMER_PHONE]

    def texted(self, phrase):
        return [text for text in self.farmer_texts() if phrase in text]

    def proposed(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.propose()
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["order_id"]

    def withdraw(self, order_id):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.buyer_api.post(
                f"/api/businesses/v3/orders/{order_id}/withdraw/"
            )
        self.assertEqual(response.status_code, 200, response.data)

    def cancelled(self):
        with self.captureOnCommitCallbacks(execute=True):
            order_id = self.accepted_order()
        self.assertEqual(self.cancel(order_id, "buyer").status_code, 302)
        return order_id

    def completed(self):
        """A Mover's Delivery, paid on arrival: Completed."""
        with self.captureOnCommitCallbacks(execute=True):
            order_id, payment = self.arrived_and_paying()
        self.assertEqual(self.clear(payment).data["outcome"], "paid")
        return order_id

    def test_an_sms_only_farmer_is_texted_a_withdrawn_order(self):
        order_id = self.proposed()
        self.withdraw(order_id)
        [text] = self.texted("withdrew")
        self.assertIn(f"Order {order_id}", text)

    def test_an_sms_only_farmer_is_texted_a_cancelled_order(self):
        order_id = self.cancelled()
        [text] = self.texted("cancelled")
        self.assertIn(f"Order {order_id}", text)

    def test_an_sms_only_farmer_is_texted_the_mover_pickup_and_completion(self):
        # payout.sent waits for the gateway's confirmation, so not here.
        order_id = self.completed()
        for phrase in ("will carry", "picked up", "is complete"):
            with self.subTest(phrase):
                [text] = self.texted(phrase)
                self.assertIn(f"Order {order_id}", text)
                self.assertLessEqual(len(text), 160)

    def test_a_farmer_with_the_app_keeps_the_two_defaults(self):
        SmsSetting.objects.filter(user=self.farmer).update(sms_only=False)
        self.withdraw(self.proposed())
        self.cancelled()
        self.completed()
        for phrase in ("withdrew", "cancelled", "will carry", "picked up", "complete"):
            with self.subTest(phrase):
                self.assertEqual(self.texted(phrase), [])
        self.assertTrue(self.texted("proposes"))

    def test_the_sms_setting_of_an_sms_only_account_stays_editable(self):
        response = self.farmer_api.get("/api/farmers/sms-settings/")
        self.assertEqual(response.data["kinds"], FARMER_KINDS)
        self.assertEqual(response.data["default_kinds"], FARMER_KINDS)
        response = self.farmer_api.patch(
            "/api/farmers/sms-settings/", {"kinds": ["payout.sent"]}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["kinds"], ["payout.sent"])
        self.withdraw(self.proposed())
        self.assertEqual(self.farmer_texts(), [])

    def test_the_farmer_hears_of_a_mover_pickup_in_the_app_too(self):
        from shared.models import Notification

        order_id = self.completed()
        [notice] = Notification.objects.filter(user=self.farmer, kind="order.picked_up")
        self.assertEqual(notice.data["order_id"], order_id)
        self.assertIn("Haul Co", notice.title)
