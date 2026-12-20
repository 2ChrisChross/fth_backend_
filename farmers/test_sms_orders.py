"""SMS Orders (capstone ticket 18): ACCEPT, DECLINE and PICKED by text, each
confirmed with a Confirmation Code and carried out through order_flow, the
same rules as the Farmer API."""

import os
import re
from datetime import timedelta
from unittest import skipUnless

from django.test import override_settings
from django.utils import timezone

from farmers.models import MarketplaceListing
from shared.models import PhoneNumber, SmsConfirmation
from shared.test_sms_inbound import FARMER_PHONE, TOKEN, InboundSmsTestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
OTHER_PHONE = "+639173330003"


def code_in(text):
    match = re.search(r"YES (\d{4})", text)
    assert match, text
    return match.group(1)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(SMS_PROVIDER="fake", SMS_INBOUND_TOKEN=TOKEN)
class SmsOrderTestBase(InboundSmsTestBase):
    def order(self, order_id):
        response = self.farmer_api.get(f"/api/farmers/v3/orders/{order_id}/")
        self.assertEqual(response.status_code, 200)
        return response.data

    def confirm(self, body, phone=FARMER_PHONE):
        asked = self.reply(phone, body)
        self.assertIn("Reply YES", asked)
        return asked, self.reply(phone, f"YES {code_in(asked)}")

    def in_days(self, days):
        return timezone.localdate() + timedelta(days=days)


class AcceptTests(SmsOrderTestBase):
    def test_accept_with_a_month_and_day(self):
        order_id = self.propose().data["order_id"]
        day = self.in_days(3)
        asked = self.reply(FARMER_PHONE, f"ACCEPT {order_id} {day:%m/%d}")
        self.assertIn(f"Accept Order {order_id}: 10kg V3 tomato at P35.00/kg", asked)
        self.assertIn(f"pickup {day:%m/%d/%Y}", asked)
        self.assertEqual(self.order(order_id)["status"], "proposed")  # not yet
        done = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")
        self.assertIn(f"Order {order_id} accepted: pickup {day:%m/%d}", done)
        order = self.order(order_id)
        self.assertEqual(order["status"], "accepted")
        self.assertEqual(str(order["pickup_date"]), day.isoformat())

    def test_accept_with_a_full_date_and_a_hash(self):
        order_id = self.propose().data["order_id"]
        day = self.in_days(2)
        self.confirm(f"fth accept #{order_id} {day.isoformat()}")
        self.assertEqual(str(self.order(order_id)["pickup_date"]), day.isoformat())

    def test_a_past_pickup_date_is_refused_before_any_code(self):
        order_id = self.propose().data["order_id"]
        text = self.reply(FARMER_PHONE, f"ACCEPT {order_id} {self.in_days(-1):%m/%d}")
        self.assertIn("Pickup date cannot be in the past", text)
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_a_date_that_does_not_exist_explains_the_command(self):
        order_id = self.propose().data["order_id"]
        text = self.reply(FARMER_PHONE, f"ACCEPT {order_id} 02/30")
        self.assertIn("ACCEPT <Order no.> <pickup date>", text)

    def test_only_a_proposed_order_can_be_accepted(self):
        order_id = self.propose().data["order_id"]
        self.accept(order_id)
        text = self.reply(FARMER_PHONE, f"ACCEPT {order_id} {self.in_days(3):%m/%d}")
        self.assertIn(f"Order {order_id} is Accepted", text)
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_the_order_flow_checks_again_at_yes(self):
        order_id = self.propose().data["order_id"]
        asked = self.reply(FARMER_PHONE, f"ACCEPT {order_id} {self.in_days(3):%m/%d}")
        self.buyer_api.post(f"/api/businesses/v3/orders/{order_id}/withdraw/")
        text = self.reply(FARMER_PHONE, f"YES {code_in(asked)}")
        self.assertIn("Only a proposed Order can be accepted", text)
        self.assertEqual(self.order(order_id)["status"], "withdrawn")

    def test_another_farmers_order_is_not_found(self):
        order_id = self.propose().data["order_id"]
        PhoneNumber.objects.create(
            user=self.other_farmer, mobile_number=OTHER_PHONE, is_verified=1
        )
        for body in (
            f"ACCEPT {order_id} {self.in_days(3):%m/%d}",
            f"DECLINE {order_id}",
            f"PICKED {order_id}",
        ):
            with self.subTest(body=body):
                text = self.reply(OTHER_PHONE, body)
                self.assertIn(f"no Order {order_id}", text)
        self.assertFalse(SmsConfirmation.objects.exists())
        self.assertEqual(self.order(order_id)["status"], "proposed")


class DeclineTests(SmsOrderTestBase):
    def test_decline_with_a_reason(self):
        order_id = self.propose().data["order_id"]
        asked, done = self.confirm(f"DECLINE {order_id} sold out at the market")
        self.assertIn(f"Decline Order {order_id}", asked)
        self.assertIn(f"Order {order_id} declined", done)
        order = self.order(order_id)
        self.assertEqual(order["status"], "declined")
        self.assertEqual(order["decline_reason"], "sold out at the market")

    def test_decline_without_a_reason(self):
        order_id = self.propose().data["order_id"]
        self.confirm(f"DECLINE {order_id}")
        self.assertEqual(self.order(order_id)["status"], "declined")

    def test_only_a_proposed_order_can_be_declined(self):
        order_id = self.propose().data["order_id"]
        self.accept(order_id)
        self.assertIn(
            f"Order {order_id} is Accepted",
            self.reply(FARMER_PHONE, f"DECLINE {order_id}"),
        )


class PickedTests(SmsOrderTestBase):
    def test_a_buyer_pickup_collected_asks_the_buyer_to_pay(self):
        order_id = self.propose(delivery_choice="buyer_pickup").data["order_id"]
        self.accept(order_id)
        asked, done = self.confirm(f"PICKED {order_id}")
        self.assertIn(f"Did the Buyer collect Order {order_id}", asked)
        self.assertIn("asked to pay", done)
        self.assertEqual(self.order(order_id)["status"], "picked_up")

    def test_a_farmer_delivered_order_is_on_its_way(self):
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(
            farmer_delivers=True
        )
        order_id = self.propose().data["order_id"]
        self.accept(order_id)
        asked, done = self.confirm(f"PICKED {order_id}")
        self.assertIn(f"Set off with Order {order_id}", asked)
        self.assertIn("Arrived in the app", done)
        self.assertEqual(self.order(order_id)["status"], "picked_up")

    def test_a_mover_order_is_marked_by_the_mover(self):
        order_id = self.propose(delivery_choice="delivery").data["order_id"]
        self.accept(order_id)
        text = self.reply(FARMER_PHONE, f"PICKED {order_id}")
        self.assertIn("Mover marks it", text)
        self.assertFalse(SmsConfirmation.objects.exists())

    def test_only_an_accepted_order_can_be_picked_up(self):
        order_id = self.propose(delivery_choice="buyer_pickup").data["order_id"]
        self.assertIn(
            f"Order {order_id} is Proposed",
            self.reply(FARMER_PHONE, f"PICKED {order_id}"),
        )
        self.assertFalse(SmsConfirmation.objects.exists())
