"""Inbound SMS (capstone ticket 16): the provider's webhook, who sent a Text,
the read-only commands, and the audit of every command."""

import json
import os
import uuid
from datetime import timedelta
from unittest import skipUnless

from django.conf import settings
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from businesses.test_orders_v3 import OrderFlowTestBase
from shared import fake_sms
from shared.models import AuditLog, PhoneNumber, SmsMessage, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
TOKEN = "inbound-test-token"
FARMER_PHONE = "+639173330001"
BUYER_PHONE = "+639173330002"
UNKNOWN_PHONE = "+639173339999"
URL = "/api/sms/inbound/"


class InboundSmsTestBase(OrderFlowTestBase):
    """A Farmer and a Buyer with Verified phones, and a way to text the
    server as any phone."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        for user, number in ((cls.farmer, FARMER_PHONE), (cls.buyer, BUYER_PHONE)):
            PhoneNumber.objects.create(user=user, mobile_number=number, is_verified=1)

    def setUp(self):
        super().setUp()
        fake_sms.clear()
        self.provider = APIClient()

    def text(self, phone, body, message_id=None, token=TOKEN):
        payload = {
            "message_id": message_id or str(uuid.uuid4()),
            "from": phone,
            "text": body,
        }
        with self.captureOnCommitCallbacks(execute=True):
            return self.provider.post(
                URL,
                json.dumps(payload),
                content_type="application/json",
                HTTP_X_SMS_TOKEN=token,
            )

    def accept_date(self, days):
        return f"{timezone.localdate() + timedelta(days=days):%m/%d}"

    def replies(self, phone):
        return [sent.text for sent in fake_sms.OUTBOX if sent.phone == phone]

    def reply(self, phone, body):
        response = self.text(phone, body)
        self.assertEqual(response.status_code, 200, response.content)
        texts = self.replies(phone)
        self.assertTrue(texts, f"no reply to {body!r}")
        text = texts[-1]
        self.assertLessEqual(len(text), 160)
        self.assertTrue(text.isascii())
        return text


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake", SMS_INBOUND_TOKEN=TOKEN)
class InboundWebhookTests(InboundSmsTestBase):
    def test_a_text_without_the_right_token_is_refused(self):
        self.assertEqual(
            self.text(FARMER_PHONE, "HELP", token="wrong").status_code, 401
        )
        self.assertEqual(self.text(FARMER_PHONE, "HELP", token="").status_code, 401)
        with override_settings(SMS_INBOUND_TOKEN=""):
            self.assertEqual(self.text(FARMER_PHONE, "HELP").status_code, 401)
        self.assertFalse(SmsMessage.objects.exists())
        self.assertEqual(fake_sms.OUTBOX, [])

    def test_a_malformed_request_is_refused(self):
        response = self.provider.post(
            URL, {"text": "HELP"}, format="json", HTTP_X_SMS_TOKEN=TOKEN
        )
        self.assertEqual(response.status_code, 400)

    def test_a_repeat_of_the_same_text_is_handled_once(self):
        first = self.text(FARMER_PHONE, "HELP", message_id="m-1")
        again = self.text(FARMER_PHONE, "HELP", message_id="m-1")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(again.status_code, 200)
        self.assertEqual(first.json(), again.json())
        self.assertEqual(len(self.replies(FARMER_PHONE)), 1)

    def test_the_webhook_is_rate_limited(self):
        cache.clear()
        self.addCleanup(cache.clear)
        rates = {**settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]}
        rates["sms_inbound_ip"] = "2/minute"
        with override_settings(
            REST_FRAMEWORK={**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": rates}
        ):
            codes = [self.text(FARMER_PHONE, "HELP").status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])

    def test_the_answer_never_tells_whether_a_number_has_an_account(self):
        known = self.text(FARMER_PHONE, "HELP")
        unknown = self.text(UNKNOWN_PHONE, "HELP")
        self.assertEqual(known.status_code, unknown.status_code)
        self.assertEqual(known.json(), unknown.json())


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake", SMS_INBOUND_TOKEN=TOKEN)
class SenderTests(InboundSmsTestBase):
    def test_an_unknown_number_gets_one_help_text_a_day(self):
        self.text(UNKNOWN_PHONE, "ORDERS")
        self.text(UNKNOWN_PHONE, "LIST tomato 100 45")
        [text] = self.replies(UNKNOWN_PHONE)
        self.assertIn("not on a verified Farm to Home Account", text)

    def test_an_account_that_is_not_verified_is_treated_as_unknown(self):
        User.objects.filter(pk=self.farmer.pk).update(is_verified=0)
        text = self.reply(FARMER_PHONE, "ORDERS")
        self.assertIn("not on a verified Farm to Home Account", text)

    def test_a_number_in_another_spelling_is_the_same_phone(self):
        self.text("0917 333 0001", "HELP")
        self.assertTrue(self.replies(FARMER_PHONE))

    @override_settings(SMS_TEXTS_PER_HOUR=2)
    def test_a_phone_that_texts_too_often_is_ignored_for_a_while(self):
        for _ in range(4):
            self.text(FARMER_PHONE, "HELP")
        self.assertEqual(len(self.replies(FARMER_PHONE)), 2)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake", SMS_INBOUND_TOKEN=TOKEN)
class ReadOnlyCommandTests(InboundSmsTestBase):
    def test_help_lists_the_commands(self):
        text = self.reply(FARMER_PHONE, "help")
        self.assertIn("ORDERS", text)
        self.assertIn("YES", text)

    def test_help_explains_one_command(self):
        self.assertIn("proposed and accepted", self.reply(FARMER_PHONE, "HELP ORDERS"))

    def test_the_service_keyword_may_come_first(self):
        self.assertEqual(
            self.reply(FARMER_PHONE, "FTH HELP"), self.reply(FARMER_PHONE, "HELP")
        )

    def test_commands_are_for_farmers(self):
        self.assertIn("app under Profile", self.reply(BUYER_PHONE, "HELP"))
        self.assertIn("for Farmers", self.reply(BUYER_PHONE, "ORDERS"))

    def test_an_unknown_command_is_named_back(self):
        self.assertIn("HELLO is not a command", self.reply(FARMER_PHONE, "hello"))

    def test_orders_with_none(self):
        self.assertIn(
            "no proposed or accepted Orders", self.reply(FARMER_PHONE, "ORDERS")
        )

    def test_orders_lists_proposed_and_accepted_orders_newest_first(self):
        first = self.propose(quantity="10.00", price="35.00").data["order_id"]
        second = self.propose(quantity="5.50", price="38.00").data["order_id"]
        self.assertEqual(self.accept(first, days=3).status_code, 200)
        text = self.reply(FARMER_PHONE, "ORDERS")
        pickup = self.accept_date(days=3)
        # A proposed Order's commands say it is new (architecture ticket 10).
        self.assertIn(f"{second} V3 tomato 5.5kg P38.00: ACCEPT {second}", text)
        self.assertIn(f"{first} V3 tomato 10kg P35.00 pickup {pickup}", text)
        self.assertLess(text.index(str(second)), text.index(f"{first} V3"))

    def test_many_orders_fit_one_text_and_say_how_many(self):
        ids = [self.propose(quantity="1.00").data["order_id"] for _ in range(9)]
        text = self.reply(FARMER_PHONE, "ORDERS")
        self.assertIn("9 Orders", text)
        self.assertIn(str(ids[-1]), text)
        self.assertNotIn(f"{ids[0]} V3", text)

    def test_yes_with_nothing_to_confirm(self):
        self.assertIn("nothing to confirm", self.reply(FARMER_PHONE, "YES 1234"))

    def test_every_command_and_its_reply_is_audited_without_the_phone(self):
        self.text(FARMER_PHONE, "ORDERS")
        self.text(UNKNOWN_PHONE, "HELP")
        entries = AuditLog.objects.filter(target_table="SMS_MESSAGES").order_by(
            "log_id"
        )
        self.assertEqual(
            [entry.action_type for entry in entries],
            ["SMS_COMMAND", "SMS_FROM_UNKNOWN_NUMBER"],
        )
        command = json.loads(entries[0].new_values)
        self.assertEqual(command, {"command": "ORDERS", "reply": "orders.none"})
        self.assertEqual(entries[0].user_id, self.farmer.pk)
        for entry in entries:
            self.assertNotIn("917333", entry.new_values or "")

    def test_codes_are_masked_in_the_log(self):
        self.text(FARMER_PHONE, "YES 4821")
        self.assertEqual(
            SmsMessage.objects.get(direction=SmsMessage.Direction.IN).text, "YES ****"
        )
