"""The SMS Command parser (capstone ticket 16 onward), tested directly: case
and extra spaces never matter, an optional service keyword may come first,
and a wrong command answers with a catalogue message."""

from datetime import date

from django.test import SimpleTestCase, override_settings

from shared.sms_catalogue import CATALOGUE
from shared.sms_parser import Command, ParseError, parse, pickup_date


def error_of(text, **kwargs):
    try:
        parse(text, **kwargs)
    except ParseError as error:
        return error
    raise AssertionError(f"{text!r} parsed")


class ParserTests(SimpleTestCase):
    def test_case_and_extra_spaces_do_not_matter(self):
        for text in ("YES 4821", "yes 4821", "  Yes   4821  ", "yes\t4821\n"):
            with self.subTest(text=text):
                self.assertEqual(parse(text), Command("YES", {"code": "4821"}))

    def test_the_service_keyword_may_come_first(self):
        for text in ("FTH YES 4821", "fth yes 4821", "Fth  YES 4821"):
            with self.subTest(text=text):
                self.assertEqual(parse(text), Command("YES", {"code": "4821"}))
        self.assertEqual(parse("FTH ORDERS"), parse("ORDERS"))

    @override_settings(SMS_KEYWORD="farm")
    def test_the_keyword_is_a_setting(self):
        self.assertEqual(parse("FARM ORDERS"), Command("ORDERS", {"page": 1}))
        self.assertEqual(error_of("FTH ORDERS").message_id, "reply.unknown")

    @override_settings(SMS_KEYWORD="")
    def test_an_empty_keyword_means_none(self):
        self.assertEqual(error_of("FTH ORDERS").message_id, "reply.unknown")
        self.assertEqual(parse("ORDERS"), Command("ORDERS", {"page": 1}))

    def test_the_keyword_or_nothing_alone_asks_for_help(self):
        for text in ("FTH", "", "   "):
            with self.subTest(text=text):
                self.assertEqual(parse(text), Command("HELP", {"topic": None}))

    def test_help_may_name_a_command(self):
        self.assertEqual(parse("help orders"), Command("HELP", {"topic": "ORDERS"}))

    def test_yes_needs_a_four_digit_code(self):
        for text in ("YES", "YES 482", "YES 48210", "YES abcd"):
            with self.subTest(text=text):
                self.assertEqual(error_of(text).message_id, "usage.yes")

    def test_rate_names_the_order_who_and_the_stars(self):
        """Capstone ticket 41: the Buyer unless MOVER (or BUYER) is named."""
        cases = {
            "RATE 12 5": {"order": 12, "rated": "buyer", "stars": 5},
            "rate #12 1": {"order": 12, "rated": "buyer", "stars": 1},
            "RATE 12 mover 4": {"order": 12, "rated": "mover", "stars": 4},
            "FTH RATE 12 BUYER 3": {"order": 12, "rated": "buyer", "stars": 3},
        }
        for text, args in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse(text), Command("RATE", args))
        for text in (
            "RATE",
            "RATE 12",
            "RATE 12 0",
            "RATE 12 6",
            "RATE 12 4.5",
            "RATE 12 FARMER 5",
            "RATE x 5",
            "RATE 12 MOVER 5 great",
        ):
            with self.subTest(text=text):
                self.assertEqual(error_of(text).message_id, "usage.rate")

    def test_skip_names_one_order_or_all(self):
        self.assertEqual(parse("SKIP 12"), Command("SKIP", {"order": 12}))
        self.assertEqual(parse("skip #12"), Command("SKIP", {"order": 12}))
        self.assertEqual(parse("Skip All"), Command("SKIP", {"order": None}))
        for text in ("SKIP", "SKIP 12 13", "SKIP everything"):
            with self.subTest(text=text):
                self.assertEqual(error_of(text).message_id, "usage.skip")

    def test_an_unknown_command_is_named_back(self):
        error = error_of("HELLO there")
        self.assertEqual(error.message_id, "reply.unknown")
        self.assertEqual(error.values["word"], "HELLO")

    def test_every_answer_of_the_parser_is_in_the_catalogue(self):
        for text in ("YES", "HELLO"):
            self.assertIn(error_of(text).message_id, CATALOGUE["en"])


class ListingCommandParserTests(SimpleTestCase):
    """Ticket 17: LIST, STOCK, PRICE, EXP and SUGGEST."""

    def test_list_takes_a_crop_of_any_words_then_kg_and_price(self):
        self.assertEqual(
            parse("LIST tomato 100 45"),
            Command(
                "LIST", {"crop": "tomato", "kg": "100", "price": "45", "farm": None}
            ),
        )
        self.assertEqual(
            parse("fth list  Sweet Potato 1,000kg P45.50"),
            Command(
                "LIST",
                {"crop": "Sweet Potato", "kg": "1000", "price": "45.50", "farm": None},
            ),
        )

    def test_list_may_name_a_farm_last(self):
        self.assertEqual(
            parse("LIST okra 20 30 f15").args,
            {"crop": "okra", "kg": "20", "price": "30", "farm": 15},
        )

    def test_list_needs_a_crop_kg_and_price(self):
        for text in (
            "LIST",
            "LIST tomato",
            "LIST tomato 100",
            "LIST 100 45",
            "LIST tomato x 45",
            "LIST tomato 100 -5",
            "LIST tomato 1.234 5",
        ):
            with self.subTest(text=text):
                self.assertEqual(error_of(text).message_id, "usage.list")

    def test_stock_price_and_suggest_take_a_listing_number(self):
        self.assertEqual(
            parse("STOCK 12 80"), Command("STOCK", {"listing": 12, "kg": "80"})
        )
        self.assertEqual(
            parse("price #12 p52"), Command("PRICE", {"listing": 12, "price": "52"})
        )
        self.assertEqual(parse("SUGGEST 12"), Command("SUGGEST", {"listing": 12}))
        self.assertEqual(parse("STOCK 12 0").args["kg"], "0")
        for text, usage in (
            ("STOCK", "usage.stock"),
            ("STOCK 12", "usage.stock"),
            ("STOCK x 5", "usage.stock"),
            ("PRICE 12", "usage.price"),
            ("SUGGEST", "usage.suggest"),
            ("SUGGEST tomato", "usage.suggest"),
        ):
            with self.subTest(text=text):
                self.assertEqual(error_of(text).message_id, usage)

    def test_exp_takes_an_amount_and_a_note(self):
        self.assertEqual(
            parse("EXP 12 350 2 sacks fertilizer"),
            Command(
                "EXP", {"listing": 12, "amount": "350", "note": "2 sacks fertilizer"}
            ),
        )
        for text in ("EXP 12 350", "EXP 12", "EXP 12 abc seeds"):
            with self.subTest(text=text):
                self.assertEqual(error_of(text).message_id, "usage.exp")

    def test_off_takes_one_listing_number(self):
        """Architecture ticket 08: OFF takes a Listing down."""
        self.assertEqual(parse("OFF 12"), Command("OFF", {"listing": 12}))
        self.assertEqual(parse("fth off #12"), Command("OFF", {"listing": 12}))
        for text in ("OFF", "OFF 12 13", "OFF tomato"):
            with self.subTest(text=text):
                self.assertEqual(error_of(text).message_id, "usage.off")

    def test_on_takes_one_listing_number(self):
        """Architecture ticket 12: ON puts a Listing back on sale."""
        self.assertEqual(parse("ON 12"), Command("ON", {"listing": 12}))
        self.assertEqual(parse("fth on #12"), Command("ON", {"listing": 12}))
        for text in ("ON", "ON 12 13", "ON tomato"):
            with self.subTest(text=text):
                self.assertEqual(error_of(text).message_id, "usage.on")

    def test_orders_takes_an_optional_page_number(self):
        """Architecture ticket 12: ORDERS 2, ORDERS 3..."""
        self.assertEqual(parse("ORDERS"), Command("ORDERS", {"page": 1}))
        self.assertEqual(parse("orders 1"), Command("ORDERS", {"page": 1}))
        self.assertEqual(parse("FTH ORDERS 12"), Command("ORDERS", {"page": 12}))
        for text in ("ORDERS 0", "ORDERS two", "ORDERS 2 3", "ORDERS #2", "ORDERS -1"):
            with self.subTest(text=text):
                self.assertEqual(error_of(text).message_id, "usage.orders")

    def test_every_usage_is_in_the_catalogue(self):
        for text in ("LIST", "STOCK", "PRICE", "OFF", "ON", "EXP", "SUGGEST"):
            self.assertIn(error_of(text).message_id, CATALOGUE["en"])


class OrderCommandParserTests(SimpleTestCase):
    """Ticket 18: ACCEPT, DECLINE and PICKED."""

    def test_accept_takes_an_order_and_a_date(self):
        self.assertEqual(
            parse("ACCEPT 12 12/24"),
            Command("ACCEPT", {"order": 12, "date": "12/24"}),
        )
        self.assertEqual(
            parse("fth accept #12 2026-12-24").args, {"order": 12, "date": "2026-12-24"}
        )
        for text in ("ACCEPT", "ACCEPT 12", "ACCEPT 12 tomorrow", "ACCEPT x 12/24"):
            with self.subTest(text=text):
                self.assertEqual(error_of(text).message_id, "usage.accept")

    def test_decline_takes_an_order_and_any_reason(self):
        self.assertEqual(
            parse("DECLINE 12"), Command("DECLINE", {"order": 12, "reason": ""})
        )
        self.assertEqual(
            parse("decline 12 sold  out today").args,
            {"order": 12, "reason": "sold out today"},
        )
        self.assertEqual(error_of("DECLINE").message_id, "usage.decline")

    def test_picked_takes_an_order(self):
        self.assertEqual(parse("PICKED #7"), Command("PICKED", {"order": 7}))
        for text in ("PICKED", "PICKED 7 8"):
            with self.subTest(text=text):
                self.assertEqual(error_of(text).message_id, "usage.picked")

    def test_share_and_noshare_take_an_order(self):
        """Ticket 28: Shared pickup by text."""
        self.assertEqual(parse("SHARE 12"), Command("SHARE", {"order": 12}))
        self.assertEqual(parse("fth noshare #12"), Command("NOSHARE", {"order": 12}))
        for word in ("SHARE", "NOSHARE"):
            for text in (word, f"{word} 7 8", f"{word} tomato"):
                with self.subTest(text=text):
                    self.assertEqual(error_of(text).message_id, f"usage.{word.lower()}")

    def test_arrived_stays_in_the_app(self):
        self.assertEqual(error_of("ARRIVED 7").message_id, "reply.arrived_in_app")


class PickupDateTests(SimpleTestCase):
    """Month/day dates take the year that puts them nearest today (Philippine
    time); full dates are taken as written."""

    TODAY = date(2026, 12, 20)

    def test_a_month_and_day_this_year(self):
        self.assertEqual(pickup_date("12/24", self.TODAY), date(2026, 12, 24))
        self.assertEqual(pickup_date("12/20", self.TODAY), date(2026, 12, 20))

    def test_early_next_year(self):
        self.assertEqual(pickup_date("1/5", self.TODAY), date(2027, 1, 5))
        self.assertEqual(pickup_date("01/05", self.TODAY), date(2027, 1, 5))

    def test_a_day_just_gone_stays_in_the_past(self):
        self.assertEqual(pickup_date("12/19", self.TODAY), date(2026, 12, 19))
        self.assertEqual(pickup_date("12/30", date(2027, 1, 3)), date(2026, 12, 30))

    def test_a_full_date(self):
        self.assertEqual(pickup_date("2027-02-01", self.TODAY), date(2027, 2, 1))

    def test_dates_that_do_not_exist(self):
        for word in ("02/30", "13/01", "2026-02-29", "0/5", "2/29x"):
            with self.subTest(word=word):
                self.assertIsNone(pickup_date(word, self.TODAY))
        self.assertEqual(pickup_date("2/29", date(2028, 1, 10)), date(2028, 2, 29))


class VerifyParserTests(SimpleTestCase):
    """Ticket 19: VERIFY <code>, the code as printed or typed with spaces."""

    def test_verify_keeps_the_code_without_spaces(self):
        self.assertEqual(
            parse("FTH verify abcd 2345"), Command("VERIFY", {"code": "abcd2345"})
        )
        self.assertEqual(parse("VERIFY ABCD-2345").args, {"code": "ABCD-2345"})

    def test_an_empty_code_is_left_to_the_handler(self):
        self.assertEqual(parse("VERIFY"), Command("VERIFY", {"code": ""}))
