"""Capstone ticket 48: registering without a map pin, adding it later, and
the reminders.

The address rule is tested directly (``farmers.web_views.check_address``,
``shared.map_pins``); the Account holder's endpoint over HTTP.
"""

import os
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from businesses.models import BulkBuyer
from dashboard.test_region3 import BALER
from farmers.models import Farm
from farmers.web_views import check_address
from farmers.workflows import manually_verify_farmer
from movers.models import Mover
from shared import fake_sms
from shared.map_pins import needed_pins, remind_missing_pins
from shared.models import (
    Address,
    AuditLog,
    Notification,
    PhoneNumber,
    SmsSetting,
    User,
)
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "uncommon-password-83915"
PIN = BALER["gps_coordinates"]
CHANNELS = ["shared.sms_notifications.SmsChannel"]
NO_PIN = {**BALER, "gps_coordinates": "", "no_pin": True}


class NoPinAddressRuleTests(SimpleTestCase):
    def test_an_explicit_no_pin_is_accepted_with_a_region_iii_place(self):
        for pin in ("", None, "   "):
            with self.subTest(pin=pin):
                address = {**NO_PIN, "gps_coordinates": pin}
                if pin is None:
                    del address["gps_coordinates"]
                self.assertIsNone(check_address(address, allow_no_pin=True))

    def test_no_pin_still_needs_the_barangay_town_and_province(self):
        for field in ("barangay", "municipality_city", "province"):
            with self.subTest(field=field):
                address = {**NO_PIN, field: ""}
                self.assertEqual(
                    check_address(address, allow_no_pin=True),
                    f"Provide {field.replace('_', ' ')} for the complete address.",
                )
        self.assertEqual(
            check_address({**NO_PIN, "barangay": "Nowhere"}, allow_no_pin=True),
            "Select a valid Region III province, city or municipality, and barangay.",
        )
        self.assertEqual(
            check_address({**NO_PIN, "postal_code": "9999"}, allow_no_pin=True),
            "The postal code for Baler is 3200.",
        )

    def test_without_the_explicit_skip_a_missing_pin_is_still_refused(self):
        for no_pin in (False, None, "", "no", 0):
            with self.subTest(no_pin=no_pin):
                error = check_address({**NO_PIN, "no_pin": no_pin}, allow_no_pin=True)
                self.assertIn("Confirm pin", error)

    def test_a_path_that_does_not_allow_it_still_needs_the_pin(self):
        self.assertIn("Confirm pin", check_address(NO_PIN))

    def test_a_pin_and_no_pin_together_are_refused(self):
        self.assertEqual(
            check_address({**BALER, "no_pin": True}, allow_no_pin=True),
            "Send a map pin or no_pin, not both.",
        )

    def test_a_pin_sent_without_no_pin_is_checked_as_before(self):
        self.assertIsNone(check_address(BALER, allow_no_pin=True))
        self.assertEqual(
            check_address(
                {**BALER, "barangay": "Barangay II", "no_pin": False},
                allow_no_pin=True,
            ),
            "The pin does not match the selected province, city, and barangay.",
        )


def place(**extra):
    fields = {k: v for k, v in BALER.items() if k != "gps_coordinates"}
    return Address.objects.create(**fields, **extra)


def account(username, role, verified=1):
    return User.objects.create(
        username=username,
        password_hash=make_password(PASSWORD),
        role=resolve_enum_order_id("role", role),
        is_verified=verified,
    )


def signed_in(section, user):
    client = APIClient()
    response = client.post(
        f"/api/{section}/login/",
        {"username": user.username, "password": PASSWORD},
        format="json",
    )
    assert response.status_code == 200, response.data
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    return client


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class NeededPinsTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def test_only_the_addresses_a_distance_needs_are_listed(self):
        farmer = account("t48_needs_farmer", "Farmer")
        farmer.personal_address = place(gps_coordinates="")
        farmer.save(update_fields=["personal_address"])
        unpinned = Farm.objects.create(
            user=farmer, address=place(gps_coordinates=""), farm_name="Hilltop"
        )
        Farm.objects.create(user=farmer, address=place(gps_coordinates=PIN))
        Farm.objects.create(
            user=farmer, address=place(gps_coordinates="Region III"), farm_name="Old"
        )
        buyer = account("t48_needs_buyer", "Bulk_Buyer")
        BulkBuyer.objects.create(user=buyer, address=place(gps_coordinates=None))
        mover = account("t48_needs_mover", "Mover_Manager")
        Mover.objects.create(user=mover, mover_name="M", address=place())

        self.assertEqual(
            [(item.kind, item.label) for item in needed_pins(farmer)],
            [("farm", "Hilltop"), ("farm", "Old")],
        )
        self.assertEqual(needed_pins(farmer)[0].farm_id, unpinned.pk)
        self.assertEqual([item.kind for item in needed_pins(buyer)], ["business"])
        self.assertEqual([item.kind for item in needed_pins(mover)], ["company"])


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class AddMapPinApiTests(TestCase):
    """The Account holder adds a pin later: ``map-pins/`` in each role's API."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        cls.farmer = account("t48_pin_farmer", "Farmer")
        cls.farm = Farm.objects.create(
            user=cls.farmer, address=place(gps_coordinates=""), farm_name="Hilltop"
        )
        cls.buyer = account("t48_pin_buyer", "Bulk_Buyer")
        cls.business = BulkBuyer.objects.create(
            user=cls.buyer, address=place(gps_coordinates="")
        )
        cls.mover = account("t48_pin_mover", "Mover_Manager")
        cls.company = Mover.objects.create(
            user=cls.mover, mover_name="M", address=place(gps_coordinates="")
        )

    def test_each_role_lists_what_needs_a_pin_and_adds_it(self):
        for section, user, address in (
            ("farmers", self.farmer, self.farm.address),
            ("businesses", self.buyer, self.business.address),
            ("movers", self.mover, self.company.address),
        ):
            with self.subTest(section=section):
                api = signed_in(section, user)
                listed = api.get(f"/api/{section}/map-pins/")
                self.assertEqual(listed.status_code, 200, listed.data)
                [needed] = listed.data["needed"]
                self.assertEqual(needed["address_id"], address.pk)

                response = api.post(
                    f"/api/{section}/map-pins/",
                    {"address_id": address.pk, "gps_coordinates": PIN},
                    format="json",
                )

                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual(response.data["needed"], [])
                address.refresh_from_db()
                self.assertEqual(address.gps_coordinates, "15.7599900, 121.5608700")
                self.assertFalse(AuditLog.objects.filter(target_id=address.pk).exists())

    def test_a_pin_outside_the_addresss_barangay_is_refused_with_how_to_fix_it(self):
        api = signed_in("farmers", self.farmer)
        response = api.post(
            "/api/farmers/map-pins/",
            {
                "address_id": self.farm.address.pk,
                "gps_coordinates": "15.1450, 120.5887",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn(
            "but this address is in Barangay I, Baler, Aurora", str(response.data)
        )
        self.assertIn("ask Farm to Home to correct the address", str(response.data))

    def test_a_pinned_address_or_someone_elses_is_refused(self):
        api = signed_in("farmers", self.farmer)
        url = "/api/farmers/map-pins/"
        response = api.post(
            url,
            {"address_id": self.business.address.pk, "gps_coordinates": PIN},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        api.post(
            url,
            {"address_id": self.farm.address.pk, "gps_coordinates": PIN},
            format="json",
        )
        response = api.post(
            url,
            {"address_id": self.farm.address.pk, "gps_coordinates": PIN},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["gps_coordinates"], ["This address already has a map pin."]
        )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake", NOTIFICATION_CHANNELS=CHANNELS)
class MapPinReminderTests(TestCase):
    """An Account that becomes Verified with a pin still to add is reminded
    once, in the app; an SMS-only Farmer is texted too."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        fake_sms.clear()
        self.staff = get_user_model().objects.create_user(
            "t48_staff", password="unused", is_staff=True
        )

    def farmer(self, username, phone, sms_only=False, gps=""):
        user = account(username, "Farmer", verified=0)
        Farm.objects.create(
            user=user, address=place(gps_coordinates=gps), farm_name="Hilltop"
        )
        PhoneNumber.objects.create(user=user, mobile_number=phone, is_verified=0)
        if sms_only:
            SmsSetting.objects.create(user=user, enabled=True, sms_only=True)
        return user

    def verify(self, user):
        with self.captureOnCommitCallbacks(execute=True):
            manually_verify_farmer(user.pk, self.staff, "Checked by phone")

    def reminders(self, user):
        return Notification.objects.filter(user=user, kind="map_pin.missing")

    def test_a_farmer_verified_without_a_farm_pin_is_reminded_once(self):
        user = self.farmer("t48_remind_app", "+639175550201")

        self.verify(user)
        with self.captureOnCommitCallbacks(execute=True):
            remind_missing_pins(user)

        [reminder] = self.reminders(user)
        self.assertEqual(reminder.title, "Add your map pin")
        self.assertIn(
            "Hilltop has no map pin yet, so it can't be listed", reminder.body
        )
        self.assertEqual(reminder.data["needed"][0]["kind"], "farm")
        self.assertEqual(fake_sms.OUTBOX, [])  # app Farmers are not texted

    def test_an_sms_only_farmer_is_texted_the_reminder_within_one_text(self):
        user = self.farmer("t48_remind_sms", "+639175550202", sms_only=True)

        self.verify(user)

        [text] = [sent.text for sent in fake_sms.OUTBOX if "map pin" in sent.text]
        self.assertIn("Hilltop has no map pin yet", text)
        self.assertIn("call Farm to Home", text)
        self.assertLessEqual(len(text), 160)

    def test_no_reminder_when_every_needed_pin_is_there(self):
        user = self.farmer("t48_remind_none", "+639175550203", gps=PIN)

        self.verify(user)

        self.assertFalse(self.reminders(user).exists())
