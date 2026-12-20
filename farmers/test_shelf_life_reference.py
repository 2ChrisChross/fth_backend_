"""The suggested shelf life Staff see (capstone ticket 24): a room-temperature
range from a published trial, or a labelled cold-storage figure that is never
suggested, matched by a crop type's name or Crop Alias."""

from datetime import date
from urllib.parse import urlparse

from django.test import SimpleTestCase

from farmers.shelf_life_reference import COLD, ROOM, TABLE, suggestion_for


class SuggestionTests(SimpleTestCase):
    def test_a_matched_crop_gets_its_room_temperature_range_and_source(self):
        pechay = suggestion_for(["Pechay"])
        self.assertEqual((pechay.low_days, pechay.high_days), (2, 2))
        [figure] = pechay.room
        self.assertEqual(figure.figure, "2.3 days")
        self.assertEqual(figure.temperature, "29.1 °C, 78% RH")
        self.assertIn("Acedo", figure.source)
        self.assertEqual(figure.checked, date(2026, 12, 20))

    def test_the_range_runs_from_the_lowest_figure_to_the_highest(self):
        mango = suggestion_for(["Carabao mango"])
        self.assertEqual((mango.low_days, mango.high_days), (5, 10))
        kangkong = suggestion_for(["KANGKONG"])
        self.assertEqual((kangkong.low_days, kangkong.high_days), (1, 3))

    def test_a_crop_type_is_matched_by_a_crop_alias_case_and_spaces_ignored(self):
        # The crop type's own name is unknown; its alias is.
        by_alias = suggestion_for(["Purple long eggplant", "  Talong "])
        self.assertEqual((by_alias.low_days, by_alias.high_days), (5, 5))

    def test_a_cold_storage_only_crop_is_labelled_and_never_suggested(self):
        calamansi = suggestion_for(["Calamansi"])
        self.assertIsNone(calamansi.low_days)
        self.assertIsNone(calamansi.high_days)
        self.assertEqual(calamansi.room, ())
        [cold] = calamansi.cold
        self.assertEqual((cold.kind, cold.figure), (COLD, "2 weeks"))
        self.assertEqual(cold.temperature, "9–10 °C, 90% RH")

    def test_an_unknown_crop_has_no_suggestion(self):
        self.assertIsNone(suggestion_for(["Dragon fruit"]))
        self.assertIsNone(suggestion_for([None]))
        self.assertIsNone(suggestion_for([]))


class ReferenceTableTests(SimpleTestCase):
    """Every row keeps what Staff need to check it."""

    def test_every_figure_has_its_conditions_source_url_and_date_checked(self):
        for reference in TABLE:
            for figure in reference.figures:
                with self.subTest(reference.names[0], figure=figure.figure):
                    self.assertIn(figure.kind, (ROOM, COLD))
                    for text in (figure.figure, figure.temperature, figure.source):
                        self.assertTrue(text.strip())
                    self.assertTrue(figure.conditions.strip())
                    self.assertEqual(urlparse(figure.url).scheme, "https")
                    self.assertIsInstance(figure.checked, date)

    def test_only_room_temperature_figures_carry_days_to_suggest(self):
        for reference in TABLE:
            for figure in reference.figures:
                with self.subTest(reference.names[0], figure=figure.figure):
                    if figure.kind == ROOM:
                        self.assertGreaterEqual(figure.low_days, 1)
                        self.assertGreaterEqual(figure.high_days, figure.low_days)
                    else:
                        self.assertIsNone(figure.low_days)
                        self.assertIsNone(figure.high_days)

    def test_a_name_belongs_to_one_row_only(self):
        names = [name.casefold() for row in TABLE for name in row.names]
        self.assertEqual(len(names), len(set(names)))

    def test_figures_the_research_could_not_confirm_are_left_out(self):
        # Okra's room figure is an uncited claim in a review, and tomato's
        # room figure is illegible in the scan: only cold storage is shown.
        for name in ("Okra", "Tomato", "Onion"):
            with self.subTest(name):
                self.assertEqual(suggestion_for([name]).room, ())
        # Mushrooms (the figure is for button mushrooms) and peanut (no days
        # figure) are not in the table.
        for name in ("Oyster Mushroom", "Peanut", "Rice"):
            with self.subTest(name):
                self.assertIsNone(suggestion_for([name]))
