"""The SMS message catalogue (capstone ticket 15): every text Farm to Home
texts comes from one catalogue keyed by message id, English for now. Each
message must fit one 160-character plain-ASCII text even with the longest
values the database allows, and a new language is catalogue entries only."""

import re
import string
from unittest.mock import patch

from django.test import SimpleTestCase

from shared import sms_catalogue
from shared.sms_catalogue import CATALOGUE, languages, render

# The longest realistic value of every placeholder: names and notes as long as
# their columns allow, a total just under the largest Order total, and weights
# and prices far beyond any real Listing. Numbers are never cut.
LONG_VALUES = {
    "order": "12345678",
    "listing": "12345678",
    "kg": "9999999.99",
    "price": "99999.99",
    "amount": "9999999999.99",
    "crop": "Sweet potato (camote) premium grade from the upland farms",
    "name": "Reyes Wholesale Grocery and Fresh Produce Trading Corporation " * 4,
    "farm": "Dela Cruz Family Integrated Organic Vegetable Farm " * 2,
    "date": "12/24/2026",
    "status": "Picked Up " * 3,
    "change": "marked Picked Up",
    "code": "4821",
    "reason": "We have no transport this week because the road is flooded " * 4,
    "note": "Fertilizer, two sacks of complete 14-14-14 and urea for the field " * 4,
    "items": "Order 1234567 Tomato 20kg P49/kg 12/24; " * 10,
    "farms": "F12 Dela Cruz Farm, F15 Upper Farm, F19 Lowland Farm; " * 6,
    "word": "SOMETHINGVERYLONGTHATISNOTACOMMAND" * 3,
    "count": "999",
    "detail": "Only a proposed Order can be accepted, and this one is not " * 4,
    "total": "9999999999.99",
    "suggested": "99999.99",
    "reference": "99999.99",
    "party": "Mover",
    "stars": "5",
    # An Order's next SMS Commands in ORDERS (architecture ticket 10).
    "steps": "ACCEPT 12345678 MM/DD or DECLINE 12345678",
    "step": "DECLINE 12345678",
    # ORDERS pages (architecture ticket 12): page numbers.
    "page": "999",
    "pages": "999",
    "next": "1000",
    # Order notices (architecture ticket 06): amounts and weights.
    "full": "9999999999.99",
    "fee": "99999.99",
    "farmer_payout": "9999999999.99",
    "fee_payout": "99999.99",
    "taken": "9999999.99",
}


def placeholders(template):
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


class MessageCatalogueTests(SimpleTestCase):
    def test_every_message_id_has_an_english_text(self):
        english = set(CATALOGUE["en"])
        self.assertTrue(english)
        for language, messages in CATALOGUE.items():
            with self.subTest(language=language):
                self.assertLessEqual(set(messages), english)

    def test_every_english_message_fits_one_plain_text_with_long_values(self):
        for message_id, template in CATALOGUE["en"].items():
            names = placeholders(template)
            missing = names - set(LONG_VALUES)
            self.assertFalse(missing, f"{message_id}: add long values for {missing}")
            text = render(message_id, "en", **{n: LONG_VALUES[n] for n in names})
            with self.subTest(message_id=message_id, text=text):
                self.assertLessEqual(len(text), 160)
                self.assertTrue(text.isascii())
                self.assertTrue(text.isprintable())

    def test_how_to_rate_by_text_is_never_cut(self):
        """Capstone ticket 41: with the longest values, the rating texts
        still end with the whole instruction."""
        order = LONG_VALUES["order"]
        rate = f"RATE {order} 5 (1-5 stars)"
        endings = {
            "order.rate_requested": f"reply {rate}. Ratings help everyone on",
            "rating.due": f"Reply {rate} or SKIP {order}.",
            "rating.first": f"reply {rate} or SKIP {order}. Then send",
            "rating.due_many": "or SKIP <Order no.>, or SKIP ALL.",
            "rating.first_many": "or SKIP ALL. Then send it again.",
            "done.rate_then_mover": f"reply RATE {order} MOVER 5 (1-5 stars).",
            "confirm.skip": f"YES 4821 within 10 min to skip Order {order} anyway.",
        }
        for message_id, ending in endings.items():
            names = placeholders(CATALOGUE["en"][message_id])
            text = render(message_id, "en", **{n: LONG_VALUES[n] for n in names})
            with self.subTest(message_id=message_id):
                self.assertIn(ending, text)

    def test_one_order_with_its_commands_always_fits_the_orders_text(self):
        """Architecture ticket 10: with the longest values, an ORDERS item
        keeps its whole next commands, and one such item fits the reply
        that says how many more there are."""
        pages = {"count": "999", "page": "999", "pages": "999", "next": "1000"}
        for message_id in ("orders.item_proposed_next", "orders.item_accepted_next"):
            names = placeholders(CATALOGUE["en"][message_id])
            item = render(message_id, "en", **{n: LONG_VALUES[n] for n in names})
            self.assertTrue(item.endswith(f": {LONG_VALUES['steps']}"), item)
            # Every page of ORDERS, too (architecture ticket 12).
            for page in ("orders.list_more", "orders.page_more", "orders.page_last"):
                with self.subTest(message_id=message_id, page=page):
                    text = render(page, "en", items=item, **pages)
                    self.assertIn(item, text)
                    if page != "orders.page_last":
                        self.assertTrue(text.endswith("More: ORDERS 1000"), text)

    def test_help_names_every_command(self):
        """``reply.help`` was reworded shorter to fit RATE and SKIP (ticket
        41), and OFF and ON still fit (architecture tickets 08 and 12): one
        Text still lists every command."""
        text = render("reply.help", "en")
        words = re.findall(r"[A-Z]{2,}", text)
        for word in (
            "ORDERS ACCEPT DECLINE PICKED SHARE NOSHARE LIST STOCK PRICE OFF ON "
            "EXP SUGGEST RATE SKIP"
        ).split():
            self.assertIn(word, words)
        self.assertTrue(text.endswith("Confirm with YES."))

    def test_values_become_plain_ascii(self):
        text = render(
            "order.accepted",
            "en",
            order="12",
            kg="20",
            crop="Sibuyas ñ ₱",
            date="12/24",
            amount="980.00",
        )
        self.assertIn("Sibuyas n", text)
        self.assertTrue(text.isascii())

    def test_a_long_value_is_cut_not_the_rest_of_the_text(self):
        text = render(
            "order.proposed",
            "en",
            order="7",
            name="N" * 200,
            kg="20",
            crop="Tomato",
            price="49.00",
        )
        self.assertIn("ACCEPT 7", text)
        self.assertIn("DECLINE 7", text)
        self.assertNotIn("N" * 30, text)

    def test_a_new_language_is_catalogue_entries_only(self):
        extra = {"xx": {"order.completed": "XX {order} {kg} {crop}"}}
        with patch.dict(sms_catalogue.CATALOGUE, extra):
            self.assertIn("xx", languages())
            self.assertEqual(
                render("order.completed", "xx", order="5", kg="2", crop="Okra"),
                "XX 5 2 Okra",
            )
            # A message the language lacks yet comes in English.
            self.assertTrue(
                render("payout.sent", "xx", order="5", amount="10").startswith("FTH")
            )
        self.assertNotIn("xx", languages())

    def test_an_unknown_language_gets_english(self):
        self.assertEqual(
            render("order.completed", "zz", order="5", kg="2", crop="Okra"),
            render("order.completed", "en", order="5", kg="2", crop="Okra"),
        )
