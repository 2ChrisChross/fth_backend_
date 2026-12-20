"""The SMS Command parser (capstone ticket 16 onward), tested directly: case
and extra spaces never matter, an optional service keyword may come first,
and a wrong command answers with a catalogue message."""

from django.test import SimpleTestCase, override_settings

from shared.sms_catalogue import CATALOGUE
from shared.sms_parser import Command, ParseError, parse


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
        self.assertEqual(parse("FARM ORDERS"), Command("ORDERS", {}))
        self.assertEqual(error_of("FTH ORDERS").message_id, "reply.unknown")

    @override_settings(SMS_KEYWORD="")
    def test_an_empty_keyword_means_none(self):
        self.assertEqual(error_of("FTH ORDERS").message_id, "reply.unknown")
        self.assertEqual(parse("ORDERS"), Command("ORDERS", {}))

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

    def test_every_usage_is_in_the_catalogue(self):
        for text in ("LIST", "STOCK", "PRICE", "EXP", "SUGGEST"):
            self.assertIn(error_of(text).message_id, CATALOGUE["en"])
