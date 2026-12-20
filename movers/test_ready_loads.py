"""Capstone ticket 11: Staff set weight thresholds per destination province;
a Consolidation Group at or over its threshold is a Ready Load, marked in the
groups list and announced once to each Mover whose saved filters match."""

import os
from decimal import Decimal
from unittest import skipUnless

from movers.models import WeightThreshold
from movers.test_consolidation_groups import ConsolidationTestBase
from shared.models import Notification

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ReadyLoadListTests(ConsolidationTestBase):
    def test_a_group_under_the_default_threshold_says_how_many_kg_it_needs(self):
        self.order(kg="10.00", days=1)
        self.order(kg="25.00", days=2)
        [group] = self.groups()
        self.assertEqual(group["threshold_kg"], Decimal("1000.00"))
        self.assertFalse(group["ready"])
        self.assertEqual(group["kg_to_threshold"], Decimal("965.00"))

    def test_a_group_at_its_provinces_threshold_is_a_ready_load(self):
        WeightThreshold.objects.create(province="Pampanga", threshold_kg="35.00")
        WeightThreshold.objects.create(province="Bulacan", threshold_kg="5.00")
        self.order(kg="10.00", days=1)
        self.order(kg="25.00", days=2)
        [group] = self.groups()
        self.assertEqual(group["threshold_kg"], Decimal("35.00"))
        self.assertTrue(group["ready"])
        self.assertEqual(group["kg_to_threshold"], Decimal("0"))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ReadyLoadNotificationTests(ConsolidationTestBase):
    def setUp(self):
        super().setUp()
        WeightThreshold.objects.create(province="Pampanga", threshold_kg="30.00")

    def accepted(self, **order):
        """Accept an Order, running what happens once it is saved."""
        with self.captureOnCommitCallbacks(execute=True):
            return self.order(**order)

    def notes(self, mover):
        notes = Notification.objects.filter(user=mover.user, kind="load.ready")
        return list(notes.order_by("pk"))

    def test_movers_hear_once_when_a_group_becomes_a_ready_load(self):
        first = self.accepted(kg="20.00", days=1)
        self.assertEqual(self.notes(self.haul), [])
        second = self.accepted(kg="20.00", days=2)
        [note] = self.notes(self.haul)
        self.assertEqual(note.data["order_ids"], [first, second])
        self.assertIn("40 kg", note.title)
        self.assertIn("San Fernando, Pampanga", note.title)
        # Something else happening does not announce the same group again.
        with self.captureOnCommitCallbacks(execute=True):
            self.propose()
        self.accepted(kg="20.00", days=9)
        self.assertEqual(len(self.notes(self.haul)), 1)

    def test_a_group_that_changes_is_announced_again(self):
        self.accepted(kg="20.00", days=1)
        self.accepted(kg="20.00", days=2)
        third = self.accepted(kg="5.00", days=3)
        notes = self.notes(self.haul)
        self.assertEqual(len(notes), 2)
        self.assertIn(third, notes[-1].data["order_ids"])

    def test_only_movers_whose_saved_filters_match_hear(self):
        self.rival.open_delivery_filters = {"max_kg": "5"}
        self.rival.save(update_fields=["open_delivery_filters"])
        self.accepted(kg="20.00", days=1)
        self.accepted(kg="20.00", days=2)
        self.assertEqual(len(self.notes(self.haul)), 1)
        self.assertEqual(self.notes(self.rival), [])

    def test_a_delivery_given_back_can_complete_a_ready_load(self):
        first = self.accepted(kg="20.00", days=1)
        self.haul_api.post(f"/api/movers/open-deliveries/{first}/choose/")
        self.accepted(kg="20.00", days=2)
        self.assertEqual(self.notes(self.rival), [])
        with self.captureOnCommitCallbacks(execute=True):
            released = self.haul_api.post(f"/api/movers/v3/deliveries/{first}/release/")
        self.assertEqual(released.status_code, 200, released.data)
        self.assertEqual(len(self.notes(self.rival)), 1)

    def test_staff_lowering_a_threshold_announces_what_is_now_ready(self):
        from dashboard.test_needs_attention import staff_user
        from dashboard.test_produce_pages import signed_in

        self.accepted(kg="10.00", days=1)
        self.accepted(kg="10.00", days=2)
        self.assertEqual(self.notes(self.haul), [])
        staff = signed_in(
            staff_user("load_clerk", "logistics.manage_weight_thresholds")
        )
        with self.captureOnCommitCallbacks(execute=True):
            staff.post(
                "/dashboard/weight-thresholds/",
                {"province": "Pampanga", "threshold_kg": "20"},
            )
        self.assertEqual(len(self.notes(self.haul)), 1)
