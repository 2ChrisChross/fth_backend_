"""SMS Orders (capstone ticket 18): ACCEPT, DECLINE and PICKED by text, each
confirmed with a Confirmation Code and carried out through order_flow, the
same rules as the Farmer API."""

import os
import re
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from farmers.models import CropType, MarketplaceListing
from farmers.sms_commands import COMMANDS, NEXT_STEPS
from shared.models import PhoneNumber, SmsConfirmation
from shared.sms_catalogue import CATALOGUE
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


# Architecture ticket 10: ORDERS names each Order's next SMS Commands, taken
# from the Farmer's Available Actions, and still fits one Text.
LONG_CROP = "Sweet potato (camote) premium grade"
CUT_CROP = "Sweet potato (camote"  # the catalogue's 20 characters of a crop


class OrdersNextStepsTests(SmsOrderTestBase):
    def setUp(self):
        super().setUp()
        CropType.objects.filter(pk=self.crop.crop_type_id).update(crop_name=LONG_CROP)

    def orders_reply(self):
        """The one Text that answers ORDERS."""
        before = len(self.replies(FARMER_PHONE))
        text = self.reply(FARMER_PHONE, "ORDERS")
        self.assertEqual(len(self.replies(FARMER_PHONE)), before + 1)
        return text

    def test_a_proposed_order_names_accept_and_decline(self):
        order_id = self.propose().data["order_id"]
        self.assertEqual(
            self.orders_reply(),
            f"FTH Orders: {order_id} {CUT_CROP} 10kg P35.00: "
            f"ACCEPT {order_id} MM/DD or DECLINE {order_id}",
        )

    def test_an_accepted_buyer_pickup_names_picked(self):
        order_id = self.propose(delivery_choice="buyer_pickup").data["order_id"]
        self.accept(order_id, days=3)
        self.assertEqual(
            self.orders_reply(),
            f"FTH Orders: {order_id} {CUT_CROP} 10kg P35.00 pickup "
            f"{self.accept_date(3)}: PICKED {order_id}",
        )

    def test_an_accepted_order_the_farmer_delivers_names_picked(self):
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(
            farmer_delivers=True
        )
        order_id = self.propose().data["order_id"]
        self.accept(order_id, days=2)
        self.assertEqual(
            self.orders_reply(),
            f"FTH Orders: {order_id} {CUT_CROP} 10kg P35.00 pickup "
            f"{self.accept_date(2)}: PICKED {order_id}",
        )

    def test_a_mover_order_names_no_command(self):
        """The Mover marks it picked up: the Farmer has no Available Action,
        so no command is named."""
        order_id = self.propose(delivery_choice="delivery").data["order_id"]
        self.accept(order_id, days=3)
        self.assertEqual(self.order(order_id)["actions"], [])
        self.assertEqual(
            self.orders_reply(),
            f"FTH Orders: {order_id} {CUT_CROP} 10kg P35.00 pickup "
            f"{self.accept_date(3)}",
        )

    def test_the_commands_come_from_the_available_actions(self):
        from businesses import order_policy

        order_id = self.propose().data["order_id"]
        refused = {"decline": lambda *args: order_policy.Refused("Not now.")}
        with patch.dict(order_policy.RULES[order_policy.FARMER], refused):
            text = self.orders_reply()
        self.assertEqual(
            text,
            f"FTH Orders: {order_id} {CUT_CROP} 10kg P35.00: ACCEPT {order_id} MM/DD",
        )

    def test_orders_and_commands_together_in_one_text(self):
        CropType.objects.filter(pk=self.crop.crop_type_id).update(crop_name="Okra")
        accepted = self.propose(delivery_choice="buyer_pickup").data["order_id"]
        self.accept(accepted, days=3)
        proposed = self.propose(quantity="5.50", price="38.00").data["order_id"]
        text = self.orders_reply()
        newest = (
            f"{proposed} Okra 5.5kg P38.00: ACCEPT {proposed} MM/DD or "
            f"DECLINE {proposed}"
        )
        older = (
            f"{accepted} Okra 10kg P35.00 pickup {self.accept_date(3)}: "
            f"PICKED {accepted}"
        )
        self.assertEqual(text, f"FTH Orders: {newest}; {older}")

    def test_help_orders_says_it_names_the_commands(self):
        self.assertEqual(
            self.reply(FARMER_PHONE, "HELP ORDERS"),
            "FTH: Send ORDERS for your proposed and accepted Orders: number, crop, "
            "kg, price, the Pickup Date once accepted, and what you can reply. "
            "ORDERS 2 for more.",
        )

    def test_fewer_orders_with_their_commands_rather_than_more_without(self):
        """Three Orders with long crop names: without commands two would fit
        one Text; with them only the newest does, and the count says there
        are more and how to see them (architecture ticket 12). Still one
        Text."""
        ids = [self.propose().data["order_id"] for _ in range(3)]
        newest = ids[-1]
        self.assertEqual(
            self.orders_reply(),
            f"FTH 3 Orders, newest: {newest} {CUT_CROP} 10kg P35.00: "
            f"ACCEPT {newest} MM/DD or DECLINE {newest}. More: ORDERS 2",
        )


class OrdersPagingTests(SmsOrderTestBase):
    """Architecture ticket 12: ``ORDERS 2``, ``ORDERS 3``... show the Orders
    that didn't fit, in the same order and as many a Text as ``ORDERS``, so
    a Farmer without the app can see every Order."""

    def setUp(self):
        super().setUp()
        CropType.objects.filter(pk=self.crop.crop_type_id).update(crop_name=LONG_CROP)

    def page(self, body):
        before = len(self.replies(FARMER_PHONE))
        text = self.reply(FARMER_PHONE, body)
        self.assertEqual(len(self.replies(FARMER_PHONE)), before + 1)
        return text

    def item(self, order_id):
        return (
            f"{order_id} {CUT_CROP} 10kg P35.00: ACCEPT {order_id} MM/DD or "
            f"DECLINE {order_id}"
        )

    def every_page(self):
        """ORDERS, then each page its reply names, to the last."""
        texts, body = [], "ORDERS"
        while body and len(texts) < 20:
            texts.append(self.page(body))
            more = re.search(r"More: (ORDERS \d+)$", texts[-1])
            body = more.group(1) if more else None
        return texts

    def test_each_page_ends_with_the_command_for_the_next(self):
        """How many fit a page after the first depends on the Order
        numbers' length; the order and the endings don't."""
        oldest, middle, newest = [self.propose().data["order_id"] for _ in range(3)]
        texts = self.every_page()
        self.assertEqual(
            texts[0], f"FTH 3 Orders, newest: {self.item(newest)}. More: ORDERS 2"
        )
        self.assertEqual(self.page("ORDERS 1"), texts[0])
        self.assertEqual(self.page("FTH orders 2"), texts[1])
        self.assertTrue(
            texts[1].startswith(f"FTH 3 Orders, page 2: {self.item(middle)}")
        )
        for number, text in enumerate(texts[:-1], start=1):
            self.assertTrue(text.endswith(f". More: ORDERS {number + 1}"), text)
        self.assertTrue(texts[-1].startswith(f"FTH 3 Orders, page {len(texts)}: "))
        self.assertTrue(texts[-1].endswith(self.item(oldest)), texts[-1])
        self.assertNotIn("More", texts[-1])

    def test_a_page_after_the_last_says_where_they_end(self):
        for _ in range(3):
            self.propose()
        pages = len(self.every_page())
        self.assertEqual(
            self.page(f"ORDERS {pages + 1}"),
            f"FTH: No page {pages + 1}: your Orders end on page {pages}. Send "
            "ORDERS for the newest.",
        )

    def test_orders_that_fit_one_text_have_one_page(self):
        CropType.objects.filter(pk=self.crop.crop_type_id).update(crop_name="Okra")
        order_id = self.propose().data["order_id"]
        self.assertNotIn("More", self.page("ORDERS"))
        self.assertEqual(
            self.page("ORDERS 2"),
            "FTH: No page 2: your Orders end on page 1. Send ORDERS for the newest.",
        )
        self.assertIn(str(order_id), self.page("ORDERS 1"))

    def test_no_orders_on_any_page(self):
        self.assertEqual(
            self.page("ORDERS 2"), "FTH: You have no proposed or accepted Orders."
        )

    def test_the_pages_show_every_order_once_newest_first(self):
        CropType.objects.filter(pk=self.crop.crop_type_id).update(crop_name="Okra")
        ids = [self.propose(quantity="1.00").data["order_id"] for _ in range(9)]
        texts = self.every_page()
        self.assertGreater(len(texts), 1)
        seen = []
        for text in texts:
            self.assertLessEqual(len(text), 160)
            seen += [int(n) for n in re.findall(r"ACCEPT (\d+)", text)]
        self.assertEqual(seen, sorted(ids, reverse=True))

    def test_a_page_that_is_not_a_number_explains_the_command(self):
        usage = self.reply(FARMER_PHONE, "HELP ORDERS")
        for body in ("ORDERS 0", "ORDERS two", "ORDERS 2 3", "ORDERS -1"):
            with self.subTest(body=body):
                self.assertEqual(self.reply(FARMER_PHONE, body), usage)


class NextStepTableTests(SimpleTestCase):
    """ORDERS never names a command that isn't one."""

    def test_every_next_step_is_an_sms_command(self):
        for action, message_id in NEXT_STEPS.items():
            word = CATALOGUE["en"][message_id].split()[0]
            with self.subTest(action=action):
                self.assertIn(word, COMMANDS)

    def test_every_farmer_action_has_a_command_or_is_done_in_the_app(self):
        """A new Farmer action needs its SMS Command here, or a word that it
        is done in the app."""
        from businesses.order_policy import ACTIONS, FARMER

        self.assertEqual(set(ACTIONS[FARMER]) - set(NEXT_STEPS), {"arrived", "photo"})
