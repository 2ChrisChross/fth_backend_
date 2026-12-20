"""VERIFY by text (capstone ticket 19): a Farmer Staff registered verifies
their Account by texting the mailed Verification Code from the registered
phone. It is the same check, and the same per-phone limit, as verify-code/."""

import os
from unittest import skipUnless

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings

from farmers.models import FarmerCodeRequest
from farmers.workflows import (
    document_type_choices,
    issue_farmer_code,
    mark_farmer_code_mailed,
    request_farmer_documents,
    review_farmer_code_request,
)
from shared.models import PhoneNumber, SmsMessage, User
from shared.registration import resolve_enum_order_id
from shared.test_sms_inbound import FARMER_PHONE, TOKEN, InboundSmsTestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
NEW_PHONE = "+639173330010"


def rates(**overrides):
    merged = {**settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], **overrides}
    return override_settings(
        REST_FRAMEWORK={**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": merged}
    )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake", SMS_INBOUND_TOKEN=TOKEN)
class VerifyByTextTests(InboundSmsTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.staff = get_user_model().objects.create_superuser(
            username="sms_verify_staff", password="LocalStaff!482"
        )

    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.new = User.objects.create(
            username="sms_only_farmer",
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=0,
        )
        PhoneNumber.objects.create(
            user=self.new, mobile_number=NEW_PHONE, is_verified=0
        )
        self.code_request = FarmerCodeRequest.objects.create(
            user=self.new, purpose=FarmerCodeRequest.Purpose.VERIFICATION
        )
        review_farmer_code_request(self.code_request.pk, self.staff, "approve")
        _, self.code, _ = issue_farmer_code(self.code_request.pk, self.staff)

    def mailed(self):
        mark_farmer_code_mailed(self.code_request.pk, self.staff)

    def verified(self):
        self.new.refresh_from_db()
        return self.new.is_verified == 1

    def test_the_mailed_code_verifies_the_account_and_its_phone(self):
        self.mailed()
        typed = f"{self.code[:4].lower()} {self.code[4:].lower()}"
        text = self.reply(NEW_PHONE, f"FTH VERIFY {typed}")
        self.assertIn("is Verified", text)
        self.assertTrue(self.verified())
        self.assertEqual(PhoneNumber.objects.get(user=self.new).is_verified, 1)
        # Now a known sender, it can use the commands.
        self.assertIn("ORDERS", self.reply(NEW_PHONE, "HELP"))

    def test_the_code_is_never_kept_in_the_sms_log(self):
        self.mailed()
        self.reply(NEW_PHONE, f"VERIFY {self.code}")
        logged = SmsMessage.objects.get(direction="in", phone=NEW_PHONE)
        self.assertEqual(logged.text, "VERIFY ****")

    def test_a_wrong_code_changes_nothing(self):
        self.mailed()
        self.assertIn("not right", self.reply(NEW_PHONE, "VERIFY ZZZZ-ZZZZ"))
        self.assertFalse(self.verified())

    def test_a_code_not_yet_mailed_does_not_verify(self):
        self.assertIn("not right", self.reply(NEW_PHONE, f"VERIFY {self.code}"))
        self.assertFalse(self.verified())

    def test_the_code_works_only_from_the_registered_phone(self):
        self.mailed()
        text = self.reply("+639173339998", f"VERIFY {self.code}")
        self.assertIn("not right", text)
        self.assertFalse(self.verified())

    def test_documents_staff_asked_for_come_first(self):
        request_farmer_documents(
            self.new.pk,
            self.staff,
            [document_type_choices()[0][0]],
            "Please send a clearer ID.",
        )
        self.mailed()
        self.assertIn("documents", self.reply(NEW_PHONE, f"VERIFY {self.code}"))
        self.assertFalse(self.verified())

    @rates(code_account="2/hour")
    def test_tries_share_the_verify_code_limit_per_phone(self):
        self.mailed()
        for _ in range(2):
            self.assertIn("not right", self.reply(NEW_PHONE, "VERIFY ZZZZ-ZZZZ"))
        self.assertIn("Too many tries", self.reply(NEW_PHONE, f"VERIFY {self.code}"))
        self.assertFalse(self.verified())

    def test_an_account_already_verified_is_told_so(self):
        self.assertIn(
            "already Verified", self.reply(FARMER_PHONE, f"VERIFY {self.code}")
        )

    def test_a_wrong_verify_command_explains_itself(self):
        self.assertIn(
            "Send VERIFY and the Verification Code", self.reply(NEW_PHONE, "VERIFY")
        )
