"""Order notices (architecture ticket 06): one table says, for each Order
event, who is told, the in-app wording, the Text and the default (Q33, Q37).

The table tests need no database: every party an event names has its in-app
wording in the catalogue, every Text fits one SMS with long realistic names,
the texted kinds match what the SMS Setting offers each role, and every
event the Order code raises is in the table. The end-to-end tests show an
event reaching the in-app inbox, the SMS port (fake) and the push port
(fake), with the Text's values handed over by the event itself."""

import os
import re
import string
from datetime import date
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from businesses.models import OrderTerms
from businesses.order_flow import close_unpaid, lapse_uncollected
from businesses.order_notices import (
    BUYER,
    EVENTS,
    FARMER,
    MOVER,
    OrderEvent,
    app_message_ids,
)
from businesses.test_cancellation import MoneyTestBase
from movers.releases import offer_unchosen_choice
from shared import fake_push, fake_sms
from shared.models import Notification, PhoneNumber, PushDevice, SmsSetting
from shared.notifications import Kind
from shared.sms_catalogue import CATALOGUE, IN_APP, render, render_in_app
from shared.sms_notifications import BUYER as BUYER_ROLE
from shared.sms_notifications import FARMER as FARMER_ROLE
from shared.sms_notifications import MOVER as MOVER_ROLE
from shared.sms_notifications import SMS_KINDS
from shared.test_sms_catalogue import LONG_VALUES

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
ROLE = {BUYER: BUYER_ROLE, FARMER: FARMER_ROLE, MOVER: MOVER_ROLE}
ROOT = Path(settings.BASE_DIR)
# The modules that raise Order events. None of them composes a notice.
ORDER_CODE = (
    "businesses/order_flow.py",
    "businesses/payment_window.py",
    "businesses/problems.py",
    "businesses/ratings.py",
    "businesses/ratings_due.py",
    "movers/open_deliveries.py",
    "movers/releases.py",
    "farmers/shared_pickup.py",
)
# Long, realistic in-app values: names as long as their columns allow.
LONG_APP = {
    name: "Reyes Wholesale Grocery and Fresh Produce Trading Corporation"
    for name in (
        "buyer",
        "Buyer",
        "Buyer_s",
        "farmer",
        "Farmer",
        "farm",
        "mover",
        "Mover",
        "Carrier",
        "released",
    )
}
# The seven events with no Text before ticket 06 (Q34), and who is texted.
NEWLY_TEXTED = {
    OrderEvent.LAPSED: {FARMER, BUYER},
    OrderEvent.PROBLEM_REPORTED: {FARMER, MOVER},
    OrderEvent.PROBLEM_SETTLED: {FARMER, BUYER, MOVER},
    OrderEvent.PROBLEM_SETTLED_AT_NOTHING: {FARMER, BUYER, MOVER},
    OrderEvent.CLOSED_UNPAID: {FARMER, BUYER, MOVER},
    OrderEvent.DELIVERY_GIVEN_BACK: {FARMER, BUYER},
    OrderEvent.NO_MOVER_CHOSE: {BUYER, FARMER},
    OrderEvent.PREORDER_SHORT: {BUYER, FARMER},
}
NEW_KINDS = (
    Kind.ORDER_LAPSED,
    Kind.ORDER_PROBLEM,
    Kind.ORDER_PROBLEM_SETTLED,
    Kind.ORDER_UNPAID,
    Kind.DELIVERY_RELEASED,
    Kind.DELIVERY_UNCHOSEN,
    Kind.PREORDER_SHORT,
)


def placeholders(template):
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


def every_notice():
    for event, spec in EVENTS.items():
        for party, notice in spec.notices.items():
            yield event, spec, party, notice


class OrderNoticeTableTests(SimpleTestCase):
    def test_every_party_an_event_names_has_its_in_app_wording(self):
        for event, spec, party, notice in every_notice():
            for message_id in app_message_ids(event, party):
                with self.subTest(event=event, party=party, message_id=message_id):
                    self.assertIn(message_id, IN_APP["en"])
                    names = placeholders(IN_APP["en"][message_id])
                    # Every value the wording asks for is one the event gives.
                    self.assertLessEqual(names, spec.provides, message_id)
            title_id, body_id = app_message_ids(event, party)
            values = {name: LONG_APP.get(name, "12345678") for name in spec.provides}
            title = render_in_app(title_id, **values)
            with self.subTest(event=event, party=party, title=title):
                self.assertTrue(title)
                self.assertTrue(render_in_app(body_id, **values))
                # The NOTIFICATIONS.title column holds 200 characters.
                self.assertLessEqual(len(title), 200)

    def test_every_in_app_message_belongs_to_an_event_or_is_a_part(self):
        used = {
            message_id
            for event, _, party, _ in every_notice()
            for message_id in app_message_ids(event, party)
        }
        for message_id in IN_APP["en"]:
            with self.subTest(message_id=message_id):
                self.assertTrue(
                    message_id in used or message_id.startswith("notice.part."),
                    message_id,
                )

    def test_every_text_fits_one_sms_with_long_names(self):
        for event, spec, party, notice in every_notice():
            if notice.text is None:
                continue
            with self.subTest(event=event, party=party, text=notice.text):
                self.assertIn(notice.text, CATALOGUE["en"])
                names = placeholders(CATALOGUE["en"][notice.text])
                self.assertFalse(names - set(LONG_VALUES), notice.text)
                self.assertLessEqual(names - {"name"}, spec.provides_sms)
                if "name" in names:
                    self.assertIn(notice.name, spec.provides_sms)
                text = render(notice.text, "en", **LONG_VALUES)
                self.assertLessEqual(len(text), 160)
                self.assertTrue(text.isascii())
                # Only names are cut: the text ends as written.
                template = CATALOGUE["en"][notice.text]
                self.assertTrue(text.endswith(template[template.rfind("}") + 1 :]))
                # Numbers are never cut: the Order number is whole.
                if "order" in names:
                    self.assertIn(LONG_VALUES["order"], text)

    def test_what_is_texted_is_what_the_sms_setting_offers(self):
        texted = {}
        for _, _, party, notice in every_notice():
            if notice.text is not None:
                texted.setdefault(notice.kind, set()).add(ROLE[party])
        order_kinds = {notice.kind for *_, notice in every_notice()}
        for kind, roles in texted.items():
            with self.subTest(kind=kind):
                self.assertIn(kind, SMS_KINDS)
                self.assertEqual(roles, set(SMS_KINDS[kind].roles))
        for kind in set(SMS_KINDS) & order_kinds:
            with self.subTest(kind=kind):
                self.assertIn(kind, texted, f"{kind} is offered but never texted")

    def test_the_seven_events_without_a_text_now_have_one(self):
        for event, parties in NEWLY_TEXTED.items():
            notices = EVENTS[event].notices
            with self.subTest(event=event):
                self.assertEqual(
                    {party for party, n in notices.items() if n.text}, parties
                )

    def test_new_texts_are_off_for_app_users_except_no_mover_for_buyers(self):
        for kind in NEW_KINDS:
            with self.subTest(kind=kind):
                expected = (BUYER_ROLE,) if kind == Kind.DELIVERY_UNCHOSEN else ()
                self.assertEqual(SMS_KINDS[kind].defaults, expected)

    def test_every_event_the_order_code_raises_is_in_the_table(self):
        raised = set()
        for path in ORDER_CODE:
            source = (ROOT / path).read_text(encoding="utf-8")
            with self.subTest(path=path):
                # Callers name the event; they never compose a notice.
                self.assertNotRegex(source, r"\bnotify(_order)?\(")
            raised |= set(re.findall(r"OrderEvent\.([A-Z_]+)", source))
        constants = {
            name: value
            for name, value in vars(OrderEvent).items()
            if not name.startswith("_")
        }
        self.assertEqual({constants[name] for name in raised}, set(EVENTS))
        self.assertEqual(set(constants.values()), set(EVENTS))

    def test_shared_reads_no_order_for_a_text(self):
        source = (ROOT / "shared/sms_notifications.py").read_text(encoding="utf-8")
        imports = re.findall(r"^\s*(?:from|import) (\S+)", source, re.MULTILINE)
        self.assertFalse([name for name in imports if name.startswith("businesses")])


PHONES = {"farmer": "+639171110601", "buyer": "+639171110602"}
CHANNELS = ["shared.sms_notifications.SmsChannel", "shared.push.PushChannel"]


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(
    SMS_PROVIDER="fake", PUSH_PROVIDER="fake", NOTIFICATION_CHANNELS=CHANNELS
)
class OrderNoticeEndToEndTests(MoneyTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # An SMS-only Farmer (every kind on) and a Buyer with the app.
        PhoneNumber.objects.create(
            user=cls.farmer, mobile_number=PHONES["farmer"], is_verified=1
        )
        SmsSetting.objects.create(user=cls.farmer, enabled=True, sms_only=True)
        PhoneNumber.objects.create(
            user=cls.buyer, mobile_number=PHONES["buyer"], is_verified=1
        )
        SmsSetting.objects.create(user=cls.buyer, enabled=True)
        PushDevice.objects.create(user=cls.buyer, token="buyer-phone")

    def setUp(self):
        super().setUp()
        fake_sms.clear()
        fake_push.clear()

    def texts_to(self, who):
        return [sent.text for sent in fake_sms.OUTBOX if sent.phone == PHONES[who]]

    def test_closed_unpaid_reaches_the_inbox_sms_and_push(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.arrive(order_id)
        OrderTerms.objects.filter(order_id=order_id).update(
            payment_overdue_at=timezone.now()
        )
        fake_sms.clear()
        fake_push.clear()
        with self.captureOnCommitCallbacks(execute=True):
            close_unpaid(order_id, self.staff)
        for user in (self.buyer, self.farmer, self.haul.user):
            with self.subTest(user=user.username):
                [notice] = Notification.objects.filter(
                    user=user, kind=Kind.ORDER_UNPAID
                )
                self.assertEqual(notice.title, f"Order #{order_id} closed as Unpaid")
                self.assertEqual(notice.data, {"order_id": order_id, "version": 3})
        # The SMS-only Farmer is texted; the Buyer has the app, so is not.
        self.assertEqual(
            self.texts_to("farmer"),
            [
                f"FTH Order {order_id}: V3 Buyer never paid for 10kg V3 tomato, "
                "so Farm to Home closed it as Unpaid. No Payout is made."
            ],
        )
        self.assertEqual(self.texts_to("buyer"), [])
        # The push carries the in-app title and body (ADR 0010).
        [push] = fake_push.OUTBOX
        notice = Notification.objects.get(user=self.buyer, kind=Kind.ORDER_UNPAID)
        self.assertEqual((push.title, push.body), (notice.title, notice.body))
        self.assertEqual(push.data["kind"], Kind.ORDER_UNPAID)

    def test_no_mover_chose_is_texted_to_a_buyer_with_the_app_by_default(self):
        order_id = self.accepted_order(days=0)
        fake_sms.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(offer_unchosen_choice(timezone.now()), 1)
        [to_buyer] = self.texts_to("buyer")
        self.assertTrue(to_buyer.startswith(f"FTH Order {order_id}: no Mover"))
        self.assertIn("cancelled free", to_buyer)
        [to_farmer] = self.texts_to("farmer")
        self.assertIn("will cancel it or collect it from your Farm", to_farmer)
        [push] = fake_push.OUTBOX
        self.assertEqual(push.title, f"No Mover for Order #{order_id}")

    def test_the_text_says_what_the_event_handed_over_not_the_order_now(self):
        """Q36: nothing re-reads the Order after commit. A change made after
        the event but before the channels run does not show in the Text."""
        order_id = self.propose(quantity="7.00").data["order_id"]
        fake_sms.clear()
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            self.assertEqual(self.accept(order_id, days=3).status_code, 200)
        OrderTerms.objects.filter(order_id=order_id).update(
            quantity_kg="99.00", pickup_date=date(2031, 5, 6)
        )
        for callback in callbacks:
            callback()
        [text] = self.texts_to("buyer")
        self.assertIn("7kg V3 tomato", text)
        self.assertNotIn("99kg", text)
        self.assertNotIn("05/06", text)

    def test_a_lapse_texts_the_sms_only_farmer_only(self):
        order_id = self.accepted_order(delivery_choice="buyer_pickup")
        terms = OrderTerms.objects.select_related(
            "crop__crop_type", "listing", "order__buyer", "farmer"
        ).get(order_id=order_id)
        fake_sms.clear()
        with self.captureOnCommitCallbacks(execute=True):
            lapse_uncollected(terms, timezone.now())
        [text] = self.texts_to("farmer")
        self.assertTrue(text.startswith(f"FTH Order {order_id}: V3 Buyer did not"))
        self.assertIn("lapsed", text)
        # Buyers with the app have lapses off by default.
        self.assertEqual(self.texts_to("buyer"), [])
