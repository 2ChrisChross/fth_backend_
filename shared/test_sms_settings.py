"""The SMS setting in each role's profile API (capstone ticket 15)."""

import os
from unittest import skipUnless

from django.contrib.auth.hashers import make_password
from django.test import TestCase
from rest_framework.test import APIClient

from shared.models import PhoneNumber, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "TestPassword!482"
SECTIONS = {
    "farmers": "Farmer",
    "businesses": "Bulk_Buyer",
    "movers": "Mover_Manager",
}


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class SmsSettingApiTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        cls.accounts = {}
        for number, (section, role) in enumerate(SECTIONS.items()):
            user = User.objects.create(
                username=f"sms_{section}",
                password_hash=make_password(PASSWORD),
                role=resolve_enum_order_id("role", role),
                is_verified=1,
            )
            PhoneNumber.objects.create(
                user=user, mobile_number=f"+63917222000{number}", is_verified=1
            )
            cls.accounts[section] = user

    def api(self, section):
        client = APIClient()
        response = client.post(
            f"/api/{section}/login/",
            {"username": self.accounts[section].username, "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return client

    def test_sms_is_off_by_default_with_the_default_kinds_for_the_role(self):
        response = self.api("farmers").get("/api/farmers/sms-settings/")
        self.assertEqual(response.status_code, 200)
        data = response.data
        self.assertIs(data["enabled"], False)
        self.assertEqual(data["language"], "en")
        self.assertEqual(data["languages"], ["en"])
        self.assertEqual(data["phone_number"], "+639172220000")
        # Capstone ticket 37 added the ask to rate a Completed Order, and
        # ticket 40 the day-3 reminder.
        self.assertEqual(
            data["kinds"],
            ["order.proposed", "order.rate_requested", "rating.due", "payout.sent"],
        )
        offered = [item["kind"] for item in data["available_kinds"]]
        self.assertIn("order.proposed", offered)
        self.assertNotIn("order.accepted", offered)  # the Buyer's
        self.assertTrue(all(item["label"] for item in data["available_kinds"]))

    def test_an_account_turns_sms_on_and_chooses_kinds(self):
        api = self.api("businesses")
        response = api.put(
            "/api/businesses/sms-settings/",
            {"enabled": True, "kinds": ["order.accepted", "order.completed"]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        again = api.get("/api/businesses/sms-settings/").data
        self.assertIs(again["enabled"], True)
        self.assertEqual(again["kinds"], ["order.accepted", "order.completed"])
        off = api.patch(
            "/api/businesses/sms-settings/", {"enabled": False}, format="json"
        )
        self.assertIs(off.data["enabled"], False)
        self.assertEqual(off.data["kinds"], ["order.accepted", "order.completed"])

    def test_kinds_and_languages_are_checked(self):
        api = self.api("movers")
        for payload in (
            {"kinds": ["order.proposed"]},  # a Farmer's kind
            {"kinds": ["not.a.kind"]},
            {"language": "xx"},
            {"enabled": "maybe"},
        ):
            with self.subTest(payload=payload):
                response = api.patch(
                    "/api/movers/sms-settings/", payload, format="json"
                )
                self.assertEqual(response.status_code, 400)

    def test_each_role_has_its_own_and_no_one_elses(self):
        self.assertEqual(APIClient().get("/api/farmers/sms-settings/").status_code, 401)
        buyer = self.api("businesses")
        self.assertEqual(buyer.get("/api/farmers/sms-settings/").status_code, 401)
        self.assertEqual(
            self.api("movers").get("/api/movers/sms-settings/").status_code, 200
        )
