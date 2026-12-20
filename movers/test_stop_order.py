"""The Suggested Stop Order on fixed travel-time matrices (capstone ticket 13).

Places are indexes into the matrix; `seconds[a][b]` is the drive from a to b.
"""

import itertools
import math

from django.test import SimpleTestCase

from movers.stop_order import MAX_STOPS, StopOrderError, suggest_stop_order


def line(*positions):
    """Places on a straight road, a minute per unit apart."""
    return [[abs(a - b) * 60 for b in positions] for a in positions]


def path_seconds(path, seconds):
    return sum(seconds[a][b] for a, b in zip(path, path[1:]))


class StopOrderTests(SimpleTestCase):
    def test_one_pickup_and_one_drop_off(self):
        plan = suggest_stop_order([0], [1], line(0, 5))
        self.assertEqual((plan.pickups, plan.dropoffs, plan.seconds), ([0], [1], 300))

    def test_every_pickup_comes_before_any_drop_off(self):
        # Farm 0 and Business 2 are next to each other; Farm 1 is far out.
        # Dropping off at 2 on the way would be shorter, but nothing is
        # dropped off before everything is on the truck: fetch Farm 1 first.
        plan = suggest_stop_order([0, 1], [2], line(0, 100, 1))
        self.assertEqual(plan.pickups, [1, 0])
        self.assertEqual(plan.dropoffs, [2])
        self.assertEqual(plan.seconds, 101 * 60)

    def test_pickups_end_at_the_farm_nearest_the_drop_offs(self):
        # Farms at km 20, 0 and 10 along one road; Businesses at 30 and 40.
        plan = suggest_stop_order([0, 1, 2], [3, 4], line(20, 0, 10, 30, 40))
        self.assertEqual(plan.pickups, [1, 2, 0])
        self.assertEqual(plan.dropoffs, [3, 4])
        self.assertEqual(plan.seconds, 40 * 60)

    def test_drop_offs_follow_travel_time_from_the_last_pickup(self):
        plan = suggest_stop_order([0], [1, 2, 3], line(0, 30, 10, 20))
        self.assertEqual(plan.dropoffs, [2, 3, 1])

    def test_two_opt_improves_on_nearest_neighbour(self):
        # Nearest neighbour from the Farm (0) goes 4, 3, 2, 1: 2,519 s. The
        # best order is 2, 4, 3, 1: 1,795 s.
        seconds = [
            [0, 1082, 379, 350, 134],
            [1082, 0, 1401, 732, 1022],
            [379, 1401, 0, 684, 384],
            [350, 732, 684, 0, 300],
            [134, 1022, 384, 300, 0],
        ]
        plan = suggest_stop_order([0], [1, 2, 3, 4], seconds)
        self.assertEqual(plan.dropoffs, [2, 4, 3, 1])
        self.assertEqual(plan.seconds, 1795)

    def test_one_way_roads_count(self):
        # From 1 to 2 is quick, from 2 to 1 a long way round.
        seconds = [[0, 60, 600], [60, 0, 60], [600, 6000, 0]]
        plan = suggest_stop_order([0], [1, 2], seconds)
        self.assertEqual(plan.dropoffs, [1, 2])
        self.assertEqual(plan.seconds, 120)

    def test_the_same_trip_always_gets_the_same_order(self):
        # Every order of these drop-offs takes as long: ties keep the order given.
        seconds = [[0 if a == b else 60 for b in range(4)] for a in range(4)]
        first = suggest_stop_order([0], [1, 2, 3], seconds)
        self.assertEqual(first.dropoffs, [1, 2, 3])
        self.assertEqual(suggest_stop_order([0], [1, 2, 3], seconds), first)
        self.assertEqual(
            suggest_stop_order([0], [3, 2, 1], seconds).dropoffs, [3, 2, 1]
        )

    def test_small_trips_get_the_best_order(self):
        # Towns of Central Luzon as rough (x, y) km; a road is 1.3 times the
        # straight line at a km a minute. Checked against every order.
        towns = {
            "Tarlac": (0, 60),
            "Capas": (5, 45),
            "Arayat": (25, 35),
            "San Jose": (40, 80),
            "Malolos": (30, 5),
            "Meycauayan": (38, 0),
            "Valenzuela": (40, -5),
            "Baliuag": (40, 20),
        }
        trips = [
            (["Tarlac", "Capas", "San Jose"], ["Malolos", "Valenzuela", "Baliuag"]),
            (
                ["Arayat", "Tarlac", "San Jose", "Capas"],
                ["Meycauayan", "Malolos", "Baliuag", "Valenzuela"],
            ),
            (["San Jose", "Arayat"], ["Capas", "Valenzuela", "Malolos"]),
        ]
        for farms, businesses in trips:
            places = [towns[name] for name in farms + businesses]
            seconds = [
                [round(1.3 * 60 * math.dist(a, b)) for b in places] for a in places
            ]
            pickups = list(range(len(farms)))
            dropoffs = list(range(len(farms), len(places)))
            plan = suggest_stop_order(pickups, dropoffs, seconds)
            best = min(
                path_seconds(list(p) + list(d), seconds)
                for p in itertools.permutations(pickups)
                for d in itertools.permutations(dropoffs)
            )
            with self.subTest(farms=farms):
                self.assertEqual(
                    plan.seconds, path_seconds(plan.pickups + plan.dropoffs, seconds)
                )
                self.assertEqual(plan.seconds, best)

    def test_a_leg_with_no_road_is_refused_not_guessed(self):
        seconds = [[0, None], [None, 0]]
        with self.assertRaises(StopOrderError):
            suggest_stop_order([0], [1], seconds)

    def test_a_leg_with_no_road_is_avoided_when_another_order_works(self):
        seconds = line(0, 10, 20)
        seconds[0][2] = None  # no way from the Farm straight to Business 2
        plan = suggest_stop_order([0], [1, 2], seconds)
        self.assertEqual(plan.dropoffs, [1, 2])

    def test_at_most_100_stops(self):
        self.assertEqual(MAX_STOPS, 100)
        size = MAX_STOPS + 1
        seconds = [[0] * size for _ in range(size)]
        with self.assertRaisesMessage(StopOrderError, "100"):
            suggest_stop_order(list(range(51)), list(range(51, size)), seconds)
