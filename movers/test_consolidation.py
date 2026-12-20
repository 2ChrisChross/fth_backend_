"""The consolidation grouping rule on fixed Open Deliveries (capstone ticket
10, ADR 0009): same drop-off area, pickups in the same province, and Pickup
Dates within 3 days or the shortest shelf life if shorter."""

from datetime import date, timedelta
from decimal import Decimal

from django.test import SimpleTestCase

from movers.consolidation import (
    Candidate,
    consolidation_groups,
    one_group,
    pooling_partners,
    readiness,
    threshold_for,
)

MONDAY = date(2027, 3, 1)


def candidate(order_id, days=0, **fields):
    """An Open Delivery from a Farm in Tarlac to a Business in San Fernando,
    Pampanga, picked up ``days`` after Monday."""
    values = {
        "order_id": order_id,
        "pickup_date": MONDAY + timedelta(days=days),
        "shelf_life_days": None,
        "pickup_province": "Tarlac",
        "pickup_place_id": 100 + order_id,
        "dropoff_municipality": "San Fernando",
        "dropoff_province": "Pampanga",
        "business_id": 200 + order_id,
        "weight_kg": Decimal("100"),
        "delivery_fee": Decimal("500"),
    }
    return Candidate(**(values | fields))


def grouped(*candidates):
    return [
        [item.order_id for item in group.members]
        for group in consolidation_groups(candidates)
    ]


class ConsolidationWindowTests(SimpleTestCase):
    def test_pickups_within_three_days_to_one_town_make_a_group(self):
        self.assertEqual(grouped(candidate(1, 0), candidate(2, 2)), [[1, 2]])

    def test_a_window_of_three_days_leaves_out_a_pickup_on_the_fourth_day(self):
        self.assertEqual(grouped(candidate(1, 0), candidate(2, 3)), [])

    def test_the_shortest_shelf_life_narrows_the_window(self):
        for shelf_life, apart, expected in (
            (1, 0, [[1, 2]]),
            (1, 1, []),
            (2, 1, [[1, 2]]),
            (2, 2, []),
            (5, 2, [[1, 2]]),
            (5, 3, []),
        ):
            with self.subTest(shelf_life=shelf_life, apart=apart):
                short = candidate(2, apart, shelf_life_days=shelf_life)
                self.assertEqual(grouped(candidate(1, 0), short), expected)

    def test_a_run_of_daily_pickups_splits_into_back_to_back_windows(self):
        days = [candidate(order_id, order_id - 1) for order_id in range(1, 7)]
        self.assertEqual(grouped(*days), [[1, 2, 3], [4, 5, 6]])

    def test_a_short_shelf_life_starts_its_own_window(self):
        # Monday's long-keeping Delivery can't wait for Tuesday's one-day one,
        # so the one-day Delivery waits with Tuesday's other Delivery instead.
        self.assertEqual(
            grouped(
                candidate(1, 0),
                candidate(2, 1, shelf_life_days=1),
                candidate(3, 1),
            ),
            [[2, 3]],
        )


class ConsolidationAreaTests(SimpleTestCase):
    def test_businesses_in_the_same_town_share_a_drop_off_area(self):
        self.assertEqual(
            grouped(
                candidate(1, business_id=7),
                candidate(2, business_id=8, dropoff_municipality=" san  FERNANDO "),
            ),
            [[1, 2]],
        )

    def test_different_towns_or_a_namesake_town_elsewhere_do_not(self):
        for fields in (
            {"dropoff_municipality": "Angeles"},
            {"dropoff_province": "La Union"},
        ):
            with self.subTest(fields):
                self.assertEqual(grouped(candidate(1), candidate(2, **fields)), [])

    def test_without_a_town_only_the_same_business_shares_a_drop_off_area(self):
        townless = {"dropoff_municipality": "", "dropoff_province": None}
        same = grouped(
            candidate(1, business_id=7, **townless),
            candidate(2, business_id=7, **townless),
        )
        self.assertEqual(same, [[1, 2]])
        other = grouped(
            candidate(1, business_id=7, **townless),
            candidate(2, business_id=8, **townless),
        )
        self.assertEqual(other, [])

    def test_pickups_must_be_in_the_same_province(self):
        self.assertEqual(
            grouped(candidate(1), candidate(2, pickup_province="tarlac ")), [[1, 2]]
        )
        self.assertEqual(
            grouped(candidate(1), candidate(2, pickup_province="Nueva Ecija")), []
        )

    def test_without_a_province_only_the_same_pickup_place_groups(self):
        same = grouped(
            candidate(1, pickup_province="", pickup_place_id=5),
            candidate(2, pickup_province=None, pickup_place_id=5),
        )
        self.assertEqual(same, [[1, 2]])
        self.assertEqual(
            grouped(
                candidate(1, pickup_province="", pickup_place_id=5),
                candidate(2, pickup_province="", pickup_place_id=6),
            ),
            [],
        )
        nowhere = {"pickup_province": None, "pickup_place_id": None}
        self.assertEqual(grouped(candidate(1, **nowhere), candidate(2, **nowhere)), [])

    def test_groups_come_soonest_first_and_areas_never_mix(self):
        self.assertEqual(
            grouped(
                candidate(1, 4, dropoff_municipality="Angeles"),
                candidate(2, 0),
                candidate(3, 5, dropoff_municipality="Angeles"),
                candidate(4, 1),
                candidate(5, 0, pickup_province="Bulacan"),
            ),
            [[2, 4], [1, 3]],
        )


class OneGroupTests(SimpleTestCase):
    """What a Mover may choose as one group: any Deliveries that would make a
    group together, even if the list cut them differently."""

    def test_deliveries_that_fit_one_window_and_area_make_one_group(self):
        self.assertTrue(one_group([candidate(1, 0), candidate(2, 2)]))
        # Days 1 and 3 fit one window, though the list put day 1 with day 0.
        self.assertTrue(one_group([candidate(2, 1), candidate(3, 3)]))

    def test_others_do_not(self):
        for members in (
            [candidate(1)],
            [candidate(1, 0), candidate(2, 3)],
            [candidate(1, 0), candidate(2, 1, shelf_life_days=1)],
            [candidate(1), candidate(2, dropoff_municipality="Angeles")],
            [candidate(1), candidate(2, pickup_province="Bulacan")],
        ):
            with self.subTest([item.order_id for item in members]):
                self.assertFalse(one_group(members))


class ThresholdTests(SimpleTestCase):
    """Ticket 11: the kg at which a group is worth dispatching, per
    destination province, with a default."""

    THRESHOLDS = {"": Decimal("1000"), "pampanga": Decimal("400")}

    def test_a_province_uses_its_own_threshold_else_the_default(self):
        self.assertEqual(threshold_for(" PAMPANGA", self.THRESHOLDS), Decimal("400"))
        self.assertEqual(threshold_for("Bulacan", self.THRESHOLDS), Decimal("1000"))
        self.assertEqual(threshold_for(None, self.THRESHOLDS), Decimal("1000"))

    def test_a_group_at_or_over_its_threshold_is_a_ready_load(self):
        for total, ready, short in (
            ("399.99", False, "0.01"),
            ("400", True, "0"),
            ("650", True, "0"),
            ("0", False, "400"),
        ):
            with self.subTest(total=total):
                self.assertEqual(
                    readiness(Decimal(total), Decimal("400")),
                    (ready, Decimal(short)),
                )


class SharedPickupTests(SimpleTestCase):
    """Ticket 12: groups with a Farmer open to a shared pickup come first."""

    def test_groups_with_a_farmer_open_to_a_shared_pickup_come_first(self):
        self.assertEqual(
            grouped(
                candidate(1, 0),
                candidate(2, 0),
                candidate(3, 1, dropoff_municipality="Angeles"),
                candidate(4, 1, dropoff_municipality="Angeles", open_to_share=True),
            ),
            [[3, 4], [1, 2]],
        )


class PoolingTests(SimpleTestCase):
    """Ticket 12: the other Farms in the same town shipping to the same
    drop-off area within one window."""

    def own(self, **fields):
        return candidate(1, 1, farm_id=10, pickup_municipality="Capas", **fields)

    def other(self, order_id, days=1, **fields):
        values = {"farm_id": 10 + order_id, "pickup_municipality": "Capas"}
        return candidate(order_id, days, **(values | fields))

    def partners(self, *others, own=None):
        found = pooling_partners(own or self.own(), list(others))
        return [item.order_id for item in found]

    def test_farms_in_the_same_town_to_the_same_area_within_the_window(self):
        self.assertEqual(
            self.partners(
                self.other(2, 0),
                self.other(3, 3),
                self.other(4, 4),
                self.other(5, 1, pickup_municipality=" capas"),
            ),
            [2, 3, 5],
        )

    def test_not_another_town_another_drop_off_area_or_the_same_farm(self):
        self.assertEqual(
            self.partners(
                self.other(2, pickup_municipality="Tarlac City"),
                self.other(3, dropoff_municipality="Angeles"),
                self.other(4, farm_id=10),
                self.other(5, pickup_municipality=None),
            ),
            [],
        )

    def test_a_short_shelf_life_narrows_the_window(self):
        own = self.own(shelf_life_days=1)
        self.assertEqual(
            self.partners(self.other(2, 1), self.other(3, 2), own=own), [2]
        )
