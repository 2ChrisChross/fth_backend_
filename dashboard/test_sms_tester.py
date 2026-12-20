"""The Staff SMS tester (capstone ticket 29): while the fake provider is on,
Staff with ``api.test_sms`` text the server as any phone and read the latest
Texts, Confirmation Codes in full, through a page and JSON endpoints."""

import json
import os
import re
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import override_settings

from dashboard.frame import staff_frame
from dashboard.test_needs_attention import staff_user
from farmers.test_sms_listings import SmsListingTestBase, code_in
from shared import fake_sms
from shared.models import AuditLog, SmsMessage
from shared.test_sms_inbound import FARMER_PHONE, TOKEN

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PERMISSION = "api.test_sms"
PAGE = "/dashboard/sms-tester/"
SEND = "/dashboard/sms-tester/send/"
TEXTS = "/dashboard/sms-tester/texts/"


class RealProvider:
    """Stands in for ticket 21's adapter; never sends anything."""

    name = "real"

    def send(self, phone, text):
        raise AssertionError("a test reached a real provider")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake", SMS_INBOUND_TOKEN=TOKEN, DEBUG=False)
class SmsTesterTests(SmsListingTestBase):
    def setUp(self):
        super().setUp()
        self.staff = staff_user("sms_tester", PERMISSION)
        self.client.force_login(self.staff)

    def send(self, phone, text):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                SEND,
                json.dumps({"phone": phone, "text": text}),
                content_type="application/json",
            )

    def texts(self, phone=FARMER_PHONE):
        response = self.client.get(TEXTS, {"phone": phone})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["texts"]

    def latest_reply(self, phone=FARMER_PHONE):
        return next(t for t in self.texts(phone) if t["direction"] == "out")["text"]

    def test_a_list_then_yes_round_trip_through_the_endpoints(self):
        before = set(self.listings())
        self.assertEqual(
            self.send(FARMER_PHONE, "LIST v3 tomato 5 30").status_code, 200
        )
        # Another worker or a cron process: nothing in this process's outbox.
        fake_sms.clear()
        asked = self.latest_reply()
        code = code_in(asked)
        self.assertFalse(SmsMessage.objects.filter(text__contains=code).exists())
        self.assertEqual(self.send(FARMER_PHONE, f"YES {code}").status_code, 200)
        self.assertIn("is up", self.latest_reply())
        [_new] = set(self.listings()) - before
        received = [t["text"] for t in self.texts() if t["direction"] == "in"]
        self.assertEqual(received, ["YES ****", "LIST v3 tomato 5 30"])

    def test_texts_name_the_sender_and_come_newest_first(self):
        self.send(FARMER_PHONE, "HELP")
        newest, oldest = self.texts()
        self.assertEqual((newest["direction"], oldest["direction"]), ("out", "in"))
        self.assertEqual(oldest["user_id"], self.farmer.pk)
        self.assertEqual(newest["phone"], FARMER_PHONE)
        self.assertEqual(newest["message_id"], "reply.help")

    def test_a_text_is_handled_like_the_inbound_webhook(self):
        """Another spelling of the number is the same phone, and an unknown
        number gets the same help text as by the webhook."""
        self.send("0917 333 0001", "HELP")
        self.assertEqual(self.latest_reply(), self.latest_reply("09173330001"))
        self.assertTrue(self.texts(FARMER_PHONE))
        self.send("+639170000000", "ORDERS")
        self.assertIn("not on a verified", self.latest_reply("+639170000000"))

    def test_a_text_without_a_phone_is_refused(self):
        for body in ({"text": "HELP"}, {"phone": " ", "text": "HELP"}, []):
            with self.subTest(body=body):
                response = self.client.post(
                    SEND, json.dumps(body), content_type="application/json"
                )
                self.assertEqual(response.status_code, 400)
        response = self.client.post(SEND, "{", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(SmsMessage.objects.exists())

    def test_every_use_is_audited_without_the_code(self):
        self.send(FARMER_PHONE, "LIST v3 tomato 5 30")
        code = code_in(self.latest_reply())
        self.send(FARMER_PHONE, f"YES {code}")
        sent = AuditLog.objects.filter(action_type="SMS_TESTER_TEXTED")
        self.assertEqual(sent.count(), 2)
        for entry in sent:
            self.assertEqual(entry.staff_user, self.staff)
            self.assertEqual(entry.target_table, "SMS_MESSAGES")
            self.assertEqual(json.loads(entry.new_values)["phone"], FARMER_PHONE)
        read = AuditLog.objects.filter(action_type="SMS_TESTER_READ").first()
        self.assertEqual(read.staff_user, self.staff)
        self.assertEqual(json.loads(read.new_values)["phone"], FARMER_PHONE)
        # Who and which phone, never the text or the code.
        for entry in AuditLog.objects.filter(action_type__startswith="SMS_TESTER"):
            values = json.loads(entry.new_values)
            self.assertLessEqual(set(values), {"phone", "texts"})
            self.assertNotIn(code, json.dumps(values).replace(FARMER_PHONE, ""))

    def test_only_staff_with_the_permission_use_it(self):
        self.client.force_login(staff_user("no_sms_tester"))
        for url in (PAGE, TEXTS):
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.send(FARMER_PHONE, "HELP").status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(PAGE).status_code, 302)
        self.assertEqual(self.send(FARMER_PHONE, "HELP").status_code, 302)
        self.assertFalse(SmsMessage.objects.exists())

    def test_the_permission_is_in_no_group(self):
        permission = Permission.objects.get(
            content_type__app_label="api", codename="test_sms"
        )
        others = Group.objects.exclude(user=self.staff)  # setUp's own group
        self.assertTrue(others.exists())  # the role groups are there
        self.assertFalse(others.filter(permissions=permission).exists())

    def test_it_answers_404_unless_the_fake_provider_is_on(self):
        boss = get_user_model().objects.create_superuser("sms_boss", password="x!9")
        self.client.force_login(boss)
        for debug in (False, True):
            with override_settings(DEBUG=debug):
                self.assertEqual(self.client.get(PAGE).status_code, 200)
            with self.subTest(debug=debug), override_settings(DEBUG=debug):
                with override_settings(SMS_PROVIDER=""):
                    for url in (PAGE, TEXTS):
                        self.assertEqual(self.client.get(url).status_code, 404)
                    self.assertEqual(self.send(FARMER_PHONE, "HELP").status_code, 404)
                with patch("shared.fake_sms.get_provider", return_value=RealProvider()):
                    for url in (PAGE, TEXTS):
                        self.assertEqual(self.client.get(url).status_code, 404)
                    self.assertEqual(self.send(FARMER_PHONE, "HELP").status_code, 404)
                    self.assertNotIn(
                        "sms_tester", [item.key for item in staff_frame(boss).items]
                    )
        self.assertFalse(SmsMessage.objects.exists())

    def test_the_page_texts_as_a_phone_and_shows_codes_in_full(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                PAGE, {"phone": FARMER_PHONE, "text": "LIST v3 tomato 5 30"}
            )
        self.assertRedirects(
            response, f"{PAGE}?phone=%2B639173330001", fetch_redirect_response=False
        )
        fake_sms.clear()
        page = self.client.get(PAGE, {"phone": FARMER_PHONE})
        self.assertContains(page, 'data-menu-key="sms_tester" aria-current="page"')
        self.assertContains(page, "for test servers only")
        self.assertTrue(re.search(r"Reply YES \d{4}", page.content.decode()))
        self.assertTrue(AuditLog.objects.filter(action_type="SMS_TESTER_READ"))
