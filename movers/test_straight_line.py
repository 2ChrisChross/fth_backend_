"""Straight-line km for the Open Delivery distance-from filters (capstone
ticket 09). Never used for a fee (ADR 0003)."""

from django.test import SimpleTestCase

from movers.open_delivery_filters import straight_line_km


class StraightLineTests(SimpleTestCase):
    def test_one_degree_along_a_meridian_is_about_111_km(self):
        self.assertAlmostEqual(straight_line_km((15, 120), (16, 120)), 111.19, 2)

    def test_a_degree_of_longitude_shrinks_away_from_the_equator(self):
        self.assertAlmostEqual(straight_line_km((0, 120), (0, 121)), 111.19, 2)
        # At 60° north a degree of longitude is about half as long.
        self.assertAlmostEqual(straight_line_km((60, 10), (60, 11)), 55.6, 1)

    def test_the_same_place_is_no_distance(self):
        self.assertEqual(straight_line_km((15.145, 120.5887), (15.145, 120.5887)), 0)
