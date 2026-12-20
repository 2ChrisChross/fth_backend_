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
