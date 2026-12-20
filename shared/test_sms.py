"""The SMS port (capstone ticket 15): texts go out through one provider chosen
by SMS_PROVIDER. Tests use the fake provider, which records what it sent."""

import os
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from shared import fake_sms
from shared.models import FakeSmsText, SmsMessage
from shared.sms import send_message

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PHONE = "+639171234567"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake")
class SmsPortTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        fake_sms.clear()

    def test_the_fake_provider_records_the_text(self):
        sent = send_message(PHONE, "payout.sent", "en", order="12", amount="1,200.00")
        self.assertIsNotNone(sent)
        self.assertEqual(len(fake_sms.OUTBOX), 1)
        text = fake_sms.OUTBOX[0]
        self.assertEqual(text.phone, PHONE)
        self.assertEqual(
            text.text, "FTH: Payout of P1,200.00 for Order 12 was sent to your GCash."
        )
        row = SmsMessage.objects.get()
        self.assertEqual(row.direction, SmsMessage.Direction.OUT)
        self.assertEqual(row.message_id, "payout.sent")
        self.assertEqual(row.status, SmsMessage.Status.SENT)
        self.assertEqual(row.provider_message_id, text.provider_message_id)

    @override_settings(SMS_PROVIDER="")
    def test_with_no_provider_sms_is_off_and_nothing_breaks(self):
        with self.assertLogs("shared.sms", "INFO") as logs:
            self.assertIsNone(
                send_message(PHONE, "payout.sent", "en", order="12", amount="5.00")
            )
        self.assertEqual(fake_sms.OUTBOX, [])
        self.assertFalse(SmsMessage.objects.exists())
        self.assertNotIn(PHONE, "\n".join(logs.output))

    def test_a_provider_failure_is_logged_never_raised(self):
        with (
            patch.object(
                fake_sms.FakeSmsProvider, "send", side_effect=RuntimeError("down")
            ),
            self.assertLogs("shared.sms", "ERROR") as logs,
        ):
            self.assertIsNone(
                send_message(PHONE, "payout.sent", "en", order="12", amount="5.00")
            )
        self.assertEqual(SmsMessage.objects.get().status, SmsMessage.Status.FAILED)
        self.assertNotIn(PHONE, "\n".join(logs.output))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake")
class FakeProviderCopyTests(TestCase):
    """The fake provider keeps the full text of what it sent, code included,
    in its own table for the Staff SMS tester (capstone ticket 29)."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def send_code(self, code="4821"):
        return send_message(
            PHONE,
            "confirm.list",
            "en",
            secret=("code",),
            code=code,
            kg="5",
            crop="Tomato",
            price="45.00",
            farm="Dela Cruz Farm",
        )

    def test_the_full_text_is_kept_but_never_in_the_sms_log(self):
        logged = self.send_code()
        fake_sms.clear()
        [full] = fake_sms.full_texts([logged]).values()
        self.assertIn("Reply YES 4821 within 10 min", full)
        self.assertEqual(FakeSmsText.objects.get().phone, PHONE)
        self.assertFalse(SmsMessage.objects.filter(text__contains="4821").exists())

    def test_texts_older_than_a_day_are_deleted_as_new_ones_come(self):
        self.send_code("1111")
        FakeSmsText.objects.update(
            created_at=timezone.now() - fake_sms.KEEP_FOR - timedelta(minutes=1)
        )
        self.send_code("2222")
        [kept] = FakeSmsText.objects.all()
        self.assertIn("2222", kept.text)

    def test_texts_received_never_show_a_text_sent(self):
        logged = self.send_code()
        received = SmsMessage.objects.create(
            direction=SmsMessage.Direction.IN,
            phone=PHONE,
            text="HELP",
            provider="fake",
            provider_message_id=logged.provider_message_id,
            status=SmsMessage.Status.RECEIVED,
        )
        self.assertEqual(list(fake_sms.full_texts([received, logged])), [logged.pk])

    def test_the_fake_provider_is_on_only_when_configured(self):
        self.assertTrue(fake_sms.fake_provider_on())
        with override_settings(SMS_PROVIDER=""):
            self.assertFalse(fake_sms.fake_provider_on())
        with override_settings(SMS_PROVIDER="someday"):
            self.assertFalse(fake_sms.fake_provider_on())


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake")
class FakeSmsPageTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()
    url = "/api/sms/fake/"

    def test_the_page_shows_texts_sent_with_debug_on(self):
        send_message(PHONE, "payout.sent", "en", order="77", amount="5.00")
        with override_settings(DEBUG=True):
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Payout of P5.00 for Order 77")

    def test_the_page_shows_a_texted_code_that_the_log_masks(self):
        """The log never keeps a Confirmation Code; the fake provider's own
        copy (FAKE_SMS_TEXTS, ticket 29) lets a demo reply YES with it, from
        any process."""
        fake_sms.clear()
        sent = send_message(
            PHONE,
            "confirm.list",
            "en",
            secret=("code",),
            code="4821",
            kg="5",
            crop="Tomato",
            price="45.00",
            farm="Dela Cruz Farm",
        )
        self.assertIn("YES ****", sent.text)
        fake_sms.clear()  # as if another worker had sent it
        with override_settings(DEBUG=True):
            response = self.client.get(self.url)
        self.assertContains(response, "Reply YES 4821 within 10 min")

    def test_the_page_is_hidden_without_debug_or_the_fake_provider(self):
        self.assertEqual(self.client.get(self.url).status_code, 404)
        with override_settings(DEBUG=True, SMS_PROVIDER=""):
            self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_the_page_texts_the_server_as_any_phone(self):
        with override_settings(DEBUG=True):
            response = self.client.post(self.url, {"phone": PHONE, "text": "HELP"})
        self.assertEqual(response.status_code, 302)
        inbound = SmsMessage.objects.get(direction=SmsMessage.Direction.IN)
        self.assertEqual((inbound.phone, inbound.text), (PHONE, "HELP"))
        with override_settings(DEBUG=False):
            response = self.client.post(self.url, {"phone": PHONE, "text": "HELP"})
        self.assertEqual(response.status_code, 404)
