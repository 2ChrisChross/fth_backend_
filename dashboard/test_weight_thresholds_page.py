"""The Staff Weight thresholds page (capstone ticket 11): the kg at which a
Consolidation Group is a Ready Load, one per destination province with a
default. Permission-guarded and audited."""

import os
from decimal import Decimal
from unittest import skipUnless

from django.test import TestCase

from dashboard.test_needs_attention import staff_user
from dashboard.test_produce_pages import audit, signed_in
from movers.models import WeightThreshold

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PAGE = "/dashboard/weight-thresholds/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class WeightThresholdsPageTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        self.staff = staff_user("load_clerk", "logistics.manage_weight_thresholds")
        self.page = signed_in(self.staff)

    def save(self, **post):
        return self.page.post(PAGE, post, follow=True)

    def kg(self, province=""):
        return WeightThreshold.objects.get(province=province).threshold_kg

    def test_the_default_starts_at_1000_kg_and_staff_change_it(self):
        page = self.page.get(PAGE)
        self.assertContains(page, "Every other province")
        self.assertContains(page, "1,000 kg")
        done = self.save(province="", threshold_kg="800")
        self.assertContains(done, "Weight threshold saved.")
        self.assertEqual(self.kg(), Decimal("800.00"))
        old, new = audit("WEIGHT_THRESHOLD_UPDATED")
        self.assertEqual(
            (old["threshold_kg"], new["threshold_kg"]), ("1000.00", "800.00")
        )

    def test_staff_set_a_provinces_threshold_and_remove_it(self):
        self.save(province="Pampanga", threshold_kg="450.5")
        self.assertEqual(self.kg("Pampanga"), Decimal("450.50"))
        _, new = audit("WEIGHT_THRESHOLD_CREATED")
        self.assertEqual(new, {"province": "Pampanga", "threshold_kg": "450.50"})
        self.assertContains(self.page.get(PAGE), "450.5 kg")
        # Saving the same province again changes it rather than adding one.
        self.save(province="pampanga", threshold_kg="500")
        self.assertEqual(WeightThreshold.objects.filter(province="Pampanga").count(), 1)
        self.assertEqual(self.kg("Pampanga"), Decimal("500.00"))
        threshold = WeightThreshold.objects.get(province="Pampanga")
        removed = self.save(remove=threshold.pk)
        self.assertContains(removed, "Weight threshold removed.")
        self.assertFalse(WeightThreshold.objects.filter(province="Pampanga").exists())
        audit("WEIGHT_THRESHOLD_DELETED")

    def test_the_default_cannot_be_removed(self):
        default = WeightThreshold.objects.get(province="")
        self.assertContains(
            self.save(remove=default.pk), "The default cannot be removed"
        )
        self.assertTrue(WeightThreshold.objects.filter(province="").exists())

    def test_wrong_values_are_refused(self):
        for post, error in (
            (
                {"province": "Pampanga", "threshold_kg": "x"},
                "Enter the threshold in kg",
            ),
            ({"province": "Pampanga", "threshold_kg": "0"}, "more than 0 kg"),
            ({"province": "Pampanga", "threshold_kg": "-5"}, "more than 0 kg"),
            (
                {"province": "Cebu", "threshold_kg": "100"},
                "Choose a Region III province",
            ),
        ):
            with self.subTest(post):
                self.assertContains(self.save(**post), error)
        self.assertEqual(WeightThreshold.objects.count(), 1)

    def test_staff_without_the_permission_cannot_open_it(self):
        other = signed_in(staff_user("rate_clerk", "businesses.manage_rate_card"))
        self.assertEqual(other.get(PAGE).status_code, 403)
        self.assertEqual(other.post(PAGE, {"threshold_kg": "1"}).status_code, 403)
