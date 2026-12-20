"""Push notifications to phones (capstone ticket 35, ADR 0010).

The device endpoints and the push switch over HTTP for each role, and the
push port with the fake provider. Tests never reach FCM."""

import os
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from shared import fake_push
from shared.models import User
from shared.notifications import Kind, notify
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "TestPassword!482"
SECTIONS = {
    "farmers": "Farmer",
    "businesses": "Bulk_Buyer",
    "movers": "Mover_Manager",
}
CHANNELS = ["shared.push.PushChannel"]
TOKEN = "fGx1:APA91bH-phone-one_token"
OTHER_TOKEN = "dQw4:APA91bH-phone-two_token"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(PUSH_PROVIDER="fake", NOTIFICATION_CHANNELS=CHANNELS)
class PushDeviceApiTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        cls.accounts = {}
        for section, role in SECTIONS.items():
            cls.accounts[section] = User.objects.create(
                username=f"push_{section}",
                password_hash=make_password(PASSWORD),
                role=resolve_enum_order_id("role", role),
                is_verified=1,
            )

    def setUp(self):
        fake_push.clear()
        self.addCleanup(fake_push.clear)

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

    def notify(self, section, title="Order #12 was accepted", body="", data=None):
        with self.captureOnCommitCallbacks(execute=True):
            return notify(
                self.accounts[section],
                Kind.ORDER_ACCEPTED,
                title,
                body,
                data or {"order_id": 12},
            )

    def pushed_to(self, token):
        return [sent for sent in fake_push.OUTBOX if sent.token == token]

    def test_each_role_registers_a_device_that_then_gets_its_notifications(self):
        for section in SECTIONS:
            with self.subTest(section):
                fake_push.clear()
                token = f"{TOKEN}-{section}"
                response = self.api(section).post(
                    f"/api/{section}/devices/",
                    {"token": token, "platform": "android"},
                    format="json",
                )
                self.assertEqual(response.status_code, 201, response.data)
                self.assertEqual(response.data["token"], token)
                self.assertEqual(response.data["platform"], "android")

                notification = self.notify(section, "Order #12 was accepted", "Pay")

                [sent] = self.pushed_to(token)
                self.assertEqual(sent.title, "Order #12 was accepted")
                self.assertEqual(sent.body, "Pay")
                self.assertEqual(
                    sent.data,
                    {
                        "notification_id": str(notification.pk),
                        "kind": "order.accepted",
                        "order_id": "12",
                    },
                )

    def register(self, section, token=TOKEN, platform="android"):
        response = self.api(section).post(
            f"/api/{section}/devices/",
            {"token": token, "platform": platform},
            format="json",
        )
        self.assertIn(response.status_code, (200, 201), response.data)
        return response

    def devices(self, section):
        response = self.api(section).get(f"/api/{section}/push-settings/")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["devices"]

    def test_registering_a_token_again_keeps_one_row(self):
        self.register("farmers")
        again = self.register("farmers", platform="ios")
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.data["platform"], "ios")
        self.assertEqual(self.devices("farmers"), 1)

        self.notify("farmers")

        self.assertEqual(len(self.pushed_to(TOKEN)), 1)

    def test_a_token_moves_to_the_account_that_registered_it_last(self):
        self.register("farmers")
        self.register("businesses")

        self.notify("farmers")
        self.assertEqual(self.pushed_to(TOKEN), [])
        self.notify("businesses")
        self.assertEqual(len(self.pushed_to(TOKEN)), 1)
        self.assertEqual(self.devices("farmers"), 0)

    def test_signing_out_removes_the_token(self):
        self.register("movers")
        self.register("movers", OTHER_TOKEN)
        response = self.api("movers").delete(
            "/api/movers/devices/", {"token": TOKEN}, format="json"
        )
        self.assertEqual(response.status_code, 204)

        self.notify("movers")

        self.assertEqual(self.pushed_to(TOKEN), [])
        self.assertEqual(len(self.pushed_to(OTHER_TOKEN)), 1)

    def test_the_token_can_also_be_removed_by_query(self):
        self.register("movers")
        response = self.api("movers").delete(f"/api/movers/devices/?token={TOKEN}")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.devices("movers"), 0)

    def test_an_account_cannot_remove_another_accounts_token(self):
        self.register("farmers")
        response = self.api("businesses").delete(
            "/api/businesses/devices/", {"token": TOKEN}, format="json"
        )
        # The same answer, so it does not tell whose token it is.
        self.assertEqual(response.status_code, 204)

        self.notify("farmers")

        self.assertEqual(len(self.pushed_to(TOKEN)), 1)

    def test_push_is_on_by_default_and_an_account_turns_it_off(self):
        api = self.api("businesses")
        self.register("businesses")
        data = api.get("/api/businesses/push-settings/").data
        self.assertEqual(data, {"enabled": True, "devices": 1, "push_available": True})

        response = api.put(
            "/api/businesses/push-settings/", {"enabled": False}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIs(response.data["enabled"], False)
        notification = self.notify("businesses")

        self.assertEqual(fake_push.OUTBOX, [])
        # The inbox still has it.
        self.assertEqual(
            api.get("/api/businesses/notifications/").data[0]["notification_id"],
            notification.pk,
        )

        api.patch("/api/businesses/push-settings/", {"enabled": True}, format="json")
        self.notify("businesses")
        self.assertEqual(len(self.pushed_to(TOKEN)), 1)

    def test_a_token_fcm_no_longer_knows_is_removed_and_the_others_still_get_it(self):
        self.register("farmers")
        self.register("farmers", OTHER_TOKEN)
        fake_push.forget(TOKEN)

        self.notify("farmers")

        self.assertEqual(self.pushed_to(TOKEN), [])
        self.assertEqual(len(self.pushed_to(OTHER_TOKEN)), 1)
        self.assertEqual(self.devices("farmers"), 1)

    def test_a_provider_failure_never_breaks_the_request(self):
        self.register("farmers")
        self.register("farmers", OTHER_TOKEN)
        original = fake_push.FakePushProvider.send

        def flaky(provider, token, *args):
            if token == TOKEN:
                raise RuntimeError("down")
            return original(provider, token, *args)

        with patch.object(fake_push.FakePushProvider, "send", flaky):
            with self.assertLogs("shared.push", "ERROR"):
                self.notify("farmers")

        self.assertEqual(len(self.pushed_to(OTHER_TOKEN)), 1)
        # A failure is not a sign the token is wrong: it is kept.
        self.assertEqual(self.devices("farmers"), 2)

    def test_while_push_is_off_nothing_is_sent_and_it_is_logged(self):
        self.register("farmers")
        with override_settings(PUSH_PROVIDER=""):
            data = self.api("farmers").get("/api/farmers/push-settings/").data
            self.assertIs(data["push_available"], False)
            with self.assertLogs("shared.push", "INFO") as logs:
                notification = self.notify("farmers")

        self.assertIsNotNone(notification.pk)
        self.assertEqual(fake_push.OUTBOX, [])
        self.assertIn("Push is off", logs.output[0])
        self.assertNotIn(TOKEN, logs.output[0])

    def test_an_account_keeps_its_ten_most_recent_phones(self):
        for number in range(11):
            self.register("businesses", f"{TOKEN}-{number}")

        self.notify("businesses")

        self.assertEqual(self.devices("businesses"), 10)
        self.assertEqual(self.pushed_to(f"{TOKEN}-0"), [])
        self.assertEqual(len(self.pushed_to(f"{TOKEN}-10")), 1)

    def test_a_token_must_be_one_the_phone_gave(self):
        api = self.api("farmers")
        for body in (
            {},
            {"token": ""},
            {"token": "two words"},
            {"token": "x" * 1025},
            {"token": TOKEN, "platform": "toaster"},
        ):
            with self.subTest(body):
                response = api.post("/api/farmers/devices/", body, format="json")
                self.assertEqual(response.status_code, 400)
        self.assertEqual(
            api.delete("/api/farmers/devices/", {}, format="json").status_code, 400
        )
        self.assertEqual(self.devices("farmers"), 0)

    def test_the_push_endpoints_need_a_signed_in_account_of_that_role(self):
        anonymous = APIClient()
        self.assertEqual(
            anonymous.post(
                "/api/farmers/devices/", {"token": TOKEN}, format="json"
            ).status_code,
            401,
        )
        self.assertEqual(anonymous.get("/api/movers/push-settings/").status_code, 401)
        # A Buyer's token does not sign in to the Farmer API.
        buyer = self.api("businesses")
        self.assertIn(
            buyer.post(
                "/api/farmers/devices/", {"token": TOKEN}, format="json"
            ).status_code,
            (401, 403),
        )

    def test_the_push_carries_the_notification_data_as_strings(self):
        self.register("farmers")
        notification = self.notify(
            "farmers",
            data={"order_id": 7, "rate_by": "2026-12-27", "items": [1, 2], "from": "x"},
        )

        [sent] = self.pushed_to(TOKEN)
        self.assertEqual(
            sent.data,
            {
                "order_id": "7",
                "rate_by": "2026-12-27",
                "items": "[1, 2]",
                "notification_id": str(notification.pk),
                "kind": "order.accepted",
            },
        )
