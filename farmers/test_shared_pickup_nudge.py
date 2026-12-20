"""Capstone ticket 28: a Farmer whose accepted Order a Mover will carry is
told once, when nearby Farms ship to the same drop-off area in its window,
that Orders open to shared pickup are shown to Movers first. Never a
promise, never which Farms."""

import os
from unittest import skipUnless

from django.test import override_settings

from farmers.test_group_pooling import PoolingTestBase
from shared import fake_sms
from shared.models import Notification, PhoneNumber, SmsSetting

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
KIND = "order.shared_pickup_suggested"
HONEST = (
    "Orders open to shared pickup are shown to Movers first, so yours may be "
    "picked up sooner."
)
FARMER_PHONE = "+639171110081"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(
    SMS_PROVIDER="fake", NOTIFICATION_CHANNELS=["shared.sms_notifications.SmsChannel"]
)
class SharedPickupNudgeTests(PoolingTestBase):
    def setUp(self):
        super().setUp()
        fake_sms.clear()

    def mine(self, days=1, kg="10.00"):
        with self.captureOnCommitCallbacks(execute=True):
            return self.order(kg=kg, days=days)

    def neighbours(self, days=2, kg="15.00"):
        with self.captureOnCommitCallbacks(execute=True):
            return self.neighbour_order(kg=kg, days=days)

    def nudges(self, user=None, order_id=None):
        found = Notification.objects.filter(user=user or self.farmer, kind=KIND)
        if order_id is not None:
            found = found.filter(data__order_id=order_id)
        return list(found)

    def test_both_farmers_are_told_once_when_a_nearby_farm_ships_the_same_way(self):
        mine = self.mine(days=1)
        self.assertEqual(self.nudges(), [])  # alone so far
        theirs = self.neighbours(days=2)
        [nudge] = self.nudges(order_id=mine)
        self.assertEqual(nudge.data, {"order_id": mine, "version": 3})
        self.assertIn(HONEST, nudge.body)
        self.assertEqual(len(self.nudges(self.other_farmer, theirs)), 1)
        # Another nearby Order tells no one again about these Orders.
        self.neighbours(days=3)
        self.assertEqual(len(self.nudges(order_id=mine)), 1)
        self.assertEqual(len(self.nudges(self.other_farmer, theirs)), 1)

    def test_it_counts_nearby_farms_but_never_names_them(self):
        mine = self.mine(days=1)
        self.neighbours(days=2)
        [nudge] = self.nudges(order_id=mine)
        self.assertIn("1 nearby Farm", nudge.body)
        self.assertIn("San Fernando, Pampanga", nudge.body)
        shown = nudge.title + nudge.body
        for private in ("Hidden", "Neighbour", "Secret Lane", "Aranguren"):
            with self.subTest(private):
                self.assertNotIn(private, shown)
        self.assertNotIn("will be picked up", shown)

    def test_no_one_is_told_without_nearby_farms(self):
        self.mine(days=1)
        self.mine(days=2)  # the Farmer's own Orders are not nearby Farms
        self.neighbours(days=6)  # outside the window
        self.assertEqual(Notification.objects.filter(kind=KIND).count(), 0)

    def test_a_farmer_who_said_yes_is_not_told(self):
        mine = self.mine(days=1)
        response = self.farmer_api.put(
            f"/api/farmers/v3/orders/{mine}/shared-pickup/",
            {"open_to_shared_pickup": True},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.neighbours(days=2)
        self.assertEqual(self.nudges(), [])
        self.assertEqual(len(self.nudges(self.other_farmer)), 1)

    def test_only_open_deliveries_a_mover_will_carry_are_suggested(self):
        pickup = self.mine(days=1)
        self.terms_of(pickup).update(fulfilment="buyer_pickup")
        chosen = self.mine(days=1)
        response = self.haul_api.post(f"/api/movers/open-deliveries/{chosen}/choose/")
        self.assertEqual(response.status_code, 201, response.data)
        self.neighbours(days=2)
        self.assertEqual(self.nudges(), [])

    def test_an_sms_only_farmer_is_texted_how_to_say_yes(self):
        PhoneNumber.objects.create(
            user=self.farmer, mobile_number=FARMER_PHONE, is_verified=1
        )
        SmsSetting.objects.create(user=self.farmer, enabled=True, sms_only=True)
        mine = self.mine(days=1)
        self.neighbours(days=2)
        texts = [sent.text for sent in fake_sms.OUTBOX if sent.phone == FARMER_PHONE]
        [text] = [text for text in texts if "shared pickup" in text]
        self.assertIn(f"Order {mine}", text)
        self.assertIn(HONEST, text)
        self.assertIn(f"SHARE {mine}", text)

    def test_a_farmer_with_the_app_is_not_texted_it_by_default(self):
        PhoneNumber.objects.create(
            user=self.farmer, mobile_number=FARMER_PHONE, is_verified=1
        )
        SmsSetting.objects.create(user=self.farmer, enabled=True)
        self.mine(days=1)
        self.neighbours(days=2)
        self.assertEqual(len(self.nudges()), 1)
        texts = [sent.text for sent in fake_sms.OUTBOX if sent.phone == FARMER_PHONE]
        self.assertEqual([text for text in texts if "shared pickup" in text], [])
