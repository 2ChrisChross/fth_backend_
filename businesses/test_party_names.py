"""UI refresh ticket 19: notifications and the Orders APIs name the parties of
an Order (the Farmer as "<first> <last> of <Farm>", the Buyer by their
Business, the Mover by its name), and each Order notification carries the
Order as its reader sees it now. Tested through the notification API."""

import os
from datetime import timedelta
from unittest import skipUnless

from django.utils import timezone

from businesses.models import BulkBuyer
from farmers.models import Farm
from movers.models import Mover
from movers.test_trips_v3 import TripsV3TestBase
from shared.models import Address, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class NamedPartiesTestBase(TripsV3TestBase):
    """Ana Dela Cruz of Dela Cruz Farm (Arayat, Pampanga) sells to Reyes
    Grocery; Bautista Hauling carries."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        User.objects.filter(pk=cls.farmer.pk).update(
            first_name="Ana", last_name="Dela Cruz"
        )
        Farm.objects.filter(user=cls.farmer).update(farm_name="Dela Cruz Farm")
        Address.objects.filter(pk=cls.farm_address.pk).update(
            municipality_city="Arayat", province="Pampanga"
        )
        BulkBuyer.objects.filter(user=cls.buyer).update(business_name="Reyes Grocery")
        Mover.objects.filter(pk=cls.haul.pk).update(mover_name="Bautista Hauling")

    def notes(self, api, section):
        response = api.get(f"/api/{section}/notifications/")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def note(self, api, section, kind):
        found = [item for item in self.notes(api, section) if item["kind"] == kind]
        self.assertEqual(len(found), 1, [item["kind"] for item in found])
        return found[0]

    def carried_and_arrived(self):
        """A Mover-delivered Order of 10 kg, chosen by Bautista Hauling, on a
        Trip, picked up and arrived."""
        order_id = self.chosen_order(quantity="10.00")
        self.assertEqual(self.plan([order_id]).status_code, 201)
        self.assertEqual(self.mover_step(order_id, "picked-up").status_code, 200)
        self.assertEqual(self.arrive(order_id).status_code, 200)
        return order_id

    def pickup_day(self, days=3):
        return (timezone.localdate() + timedelta(days=days)).isoformat()


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class NamedNotificationTests(NamedPartiesTestBase):
    def test_the_buyer_hears_the_farmer_by_name_and_farm(self):
        order_id = self.accepted_order(quantity="10.00")
        note = self.note(self.buyer_api, "businesses", "order.accepted")
        self.assertEqual(
            note["title"],
            "Ana Dela Cruz of Dela Cruz Farm accepted your order of 10.00 kg of "
            "V3 tomato",
        )
        self.assertIn(f"Order #{order_id}", note["body"])

    def test_a_missing_name_falls_back_to_the_farm_then_the_role_never_the_username(
        self,
    ):
        User.objects.filter(pk=self.farmer.pk).update(first_name="", last_name=None)
        self.accepted_order(quantity="10.00")
        Farm.objects.filter(user=self.farmer).update(farm_name="")
        self.accepted_order(quantity="5.00")
        titles = [
            item["title"]
            for item in self.notes(self.buyer_api, "businesses")
            if item["kind"] == "order.accepted"
        ]
        self.assertEqual(
            titles,
            [
                "The Farmer accepted your order of 5.00 kg of V3 tomato",
                "Dela Cruz Farm accepted your order of 10.00 kg of V3 tomato",
            ],
        )
        self.assertFalse(any(self.farmer.username in title for title in titles))

    def test_the_buyer_hears_who_carries_and_delivers_it(self):
        order_id = self.carried_and_arrived()
        notes = {
            item["kind"]: item for item in self.notes(self.buyer_api, "businesses")
        }
        self.assertEqual(
            notes["delivery.chosen"]["title"],
            f"Bautista Hauling will carry Order #{order_id}",
        )
        self.assertEqual(
            notes["order.picked_up"]["title"],
            "Bautista Hauling picked up your 10.00 kg of V3 tomato",
        )
        self.assertEqual(
            notes["order.picked_up"]["body"],
            f"Order #{order_id} has left Dela Cruz Farm.",
        )
        self.assertEqual(
            notes["order.payment_requested"]["title"],
            "Bautista Hauling delivered your 10.00 kg of V3 tomato: pay for it",
        )

    def test_the_farmer_hears_the_buyer_by_business_and_the_mover_by_name(self):
        order_id = self.carried_and_arrived()
        self.assertEqual(
            self.buyer_api.post(
                f"/api/businesses/v3/orders/{order_id}/report-problem/",
                {"kind": "damaged", "note": "Bruised"},
                format="json",
            ).status_code,
            200,
        )
        notes = {item["kind"]: item for item in self.notes(self.farmer_api, "farmers")}
        self.assertEqual(
            notes["order.proposed"]["title"],
            "Reyes Grocery proposed an order of 10.00 kg of V3 tomato",
        )
        self.assertEqual(
            notes["delivery.chosen"]["body"],
            "Bautista Hauling chose the delivery of 10.00 kg of V3 tomato to "
            f"Reyes Grocery. Pickup Date: {self.pickup_day()}.",
        )
        self.assertEqual(
            notes["order.problem"]["body"],
            "Reyes Grocery reported damaged produce. Farm to Home Staff will "
            "review it and settle what they pay.",
        )
        for item in notes.values():
            self.assertNotIn("Ana", item["title"] + item["body"])

    def test_the_mover_hears_the_buyer_and_the_farmer_by_name(self):
        order_id = self.carried_and_arrived()
        from businesses.order_flow import mark_paid

        with self.captureOnCommitCallbacks(execute=True):
            mark_paid(order_id, "pay_ref")
        withdrawn = self.chosen_order(quantity="5.00")
        self.assertEqual(
            self.buyer_api.post(
                f"/api/businesses/v3/orders/{withdrawn}/withdraw/"
            ).status_code,
            200,
        )
        notes = {item["kind"]: item for item in self.notes(self.haul_api, "movers")}
        self.assertEqual(
            notes["order.completed"]["body"],
            "Reyes Grocery's order of 10.00 kg of V3 tomato from Ana Dela Cruz of "
            "Dela Cruz Farm is complete.",
        )
        self.assertEqual(
            notes["order.withdrawn"]["title"],
            "Reyes Grocery withdrew their order of 5.00 kg of V3 tomato",
        )
        self.assertEqual(
            notes["order.withdrawn"]["body"],
            f"Order #{withdrawn}. You no longer carry it.",
        )
        for item in notes.values():
            self.assertNotIn("Bautista", item["title"] + item["body"])


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class NotificationOrderTests(NamedPartiesTestBase):
    """Each Order notification carries the Order as its reader sees it now,
    with the other parties' names, so the page can show what it is about."""

    def test_an_old_notification_shows_the_order_as_it_is_now(self):
        order_id = self.chosen_order(quantity="10.00")
        self.assertEqual(self.plan([order_id]).status_code, 201)
        self.assertEqual(self.mover_step(order_id, "picked-up").status_code, 200)
        accepted = self.note(self.buyer_api, "businesses", "order.accepted")
        order = accepted["order"]
        self.assertEqual(order["order_id"], order_id)
        self.assertEqual(order["status"], "picked_up")
        self.assertEqual(order["farm_name"], "Dela Cruz Farm")
        self.assertEqual(order["farm_area"]["municipality_city"], "Arayat")
        self.assertEqual(order["farmer_name"], "Ana Dela Cruz")
        self.assertEqual(order["farmer_first_name"], "Ana")
        self.assertEqual(order["mover"]["name"], "Bautista Hauling")
        self.assertIn("payment", order)

    def test_each_party_gets_the_order_from_its_own_side(self):
        order_id = self.chosen_order(quantity="10.00")
        farmer_order = self.note(self.farmer_api, "farmers", "order.proposed")["order"]
        self.assertEqual(farmer_order["buyer_name"], "Reyes Grocery")
        self.assertIn("buyer_record", farmer_order)
        self.assertNotIn("payment", farmer_order)

        from businesses.order_flow import mark_paid

        self.assertEqual(self.plan([order_id]).status_code, 201)
        self.assertEqual(self.mover_step(order_id, "picked-up").status_code, 200)
        self.assertEqual(self.arrive(order_id).status_code, 200)
        with self.captureOnCommitCallbacks(execute=True):
            mark_paid(order_id, "pay_ref")
        mover_order = self.note(self.haul_api, "movers", "order.completed")["order"]
        self.assertEqual(mover_order["status"], "completed")
        self.assertEqual(mover_order["buyer_name"], "Reyes Grocery")
        self.assertEqual(mover_order["farmer_name"], "Ana Dela Cruz")
        self.assertEqual(mover_order["farm_name"], "Dela Cruz Farm")
        self.assertIn("delivery_fee", mover_order)
        self.assertNotIn("payment", mover_order)

    def test_no_order_once_the_reader_is_no_longer_a_party_or_without_one(self):
        order_id = self.chosen_order(quantity="5.00")
        self.buyer_api.post(f"/api/businesses/v3/orders/{order_id}/withdraw/")
        withdrawn = self.note(self.haul_api, "movers", "order.withdrawn")
        self.assertIsNone(withdrawn["order"])
        from shared.notifications import notify

        notify(self.buyer, "account.verified", "Your account is verified")
        verified = self.note(self.buyer_api, "businesses", "account.verified")
        self.assertIsNone(verified["order"])

    def test_the_orders_apis_name_the_other_parties(self):
        order_id = self.chosen_order(quantity="10.00")
        bought = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data
        self.assertEqual(bought["farmer_name"], "Ana Dela Cruz")
        sold = self.farmer_api.get(f"/api/farmers/v3/orders/{order_id}/").data
        self.assertEqual(sold["buyer_name"], "Reyes Grocery")
        self.assertEqual(sold["mover"]["name"], "Bautista Hauling")
        carried = self.haul_api.get("/api/movers/v3/deliveries/").data
        self.assertEqual(
            (carried[0]["buyer_name"], carried[0]["farmer_name"]),
            ("Reyes Grocery", "Ana Dela Cruz"),
        )
        # An Open Delivery's Mover is not yet a party: no names.
        other = self.accepted_order(quantity="3.00")
        listed = self.rival_api.get("/api/movers/open-deliveries/").data
        open_one = [item for item in listed if item["order_id"] == other][0]
        self.assertNotIn("buyer_name", open_one)
        self.assertNotIn("farmer_name", open_one)

    def test_a_message_notification_names_the_sender_never_by_username(self):
        def send(api, section, recipient):
            started = api.post(
                f"/api/{section}/conversations/",
                {"recipient_id": recipient.pk},
                format="json",
            )
            self.assertIn(started.status_code, (200, 201), started.data)
            url = f"/api/{section}/conversations/{started.data['conversation_id']}/"
            sent = api.post(url + "messages/", {"body": "Hello"}, format="json")
            self.assertEqual(sent.status_code, 201, sent.data)

        send(self.buyer_api, "businesses", self.farmer)
        send(self.haul_api, "movers", self.farmer)
        User.objects.filter(pk=self.farmer.pk).update(first_name="", last_name="")
        send(self.farmer_api, "farmers", self.buyer)
        to_farmer = [
            item["title"]
            for item in self.notes(self.farmer_api, "farmers")
            if item["kind"] == "message.received"
        ]
        self.assertEqual(
            to_farmer,
            ["New message from Bautista Hauling", "New message from Reyes Grocery"],
        )
        to_buyer = self.note(self.buyer_api, "businesses", "message.received")
        self.assertEqual(to_buyer["title"], "New message from Dela Cruz Farm")
