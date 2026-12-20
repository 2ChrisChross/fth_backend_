"""The Freshness rule (capstone ticket 01), tested directly: the best-before
day from the harvest and the crop type's shelf life, and the level on a given
day, all in Philippine time."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

from farmers.freshness import best_before_for, freshness

MANILA = ZoneInfo("Asia/Manila")


def manila(year, month, day, hour=0, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=MANILA)


class BestBeforeTests(SimpleTestCase):
    def test_the_best_before_day_is_the_harvest_day_plus_the_shelf_life(self):
        expires = best_before_for(manila(2026, 12, 20, 15, 30), 7)
        self.assertEqual(expires, manila(2026, 12, 27))

    def test_a_harvest_late_at_night_counts_from_its_philippine_day(self):
        # 23:30 on Dec 20 in Manila is 15:30 UTC: still Dec 20 there.
        harvested = manila(2026, 12, 20, 23, 30).astimezone(ZoneInfo("UTC"))
        self.assertEqual(best_before_for(harvested, 1), manila(2026, 12, 21))

    def test_no_shelf_life_or_no_harvest_gives_no_best_before(self):
        self.assertIsNone(best_before_for(manila(2026, 12, 20), None))
        self.assertIsNone(best_before_for(manila(2026, 12, 20), 0))
        self.assertIsNone(best_before_for(None, 7))


class FreshnessLevelTests(SimpleTestCase):
    HARVESTED = manila(2026, 12, 20, 9)

    def level_on(self, day, shelf_life=7, hour=12):
        expires = best_before_for(self.HARVESTED, shelf_life)
        return freshness(self.HARVESTED, expires, now=day.replace(hour=hour))

    def test_a_seven_day_crop_is_fresh_then_use_soon_in_its_last_third(self):
        # Best before Dec 27: 7 days on harvest day, then one fewer each day.
        expected = {
            20: ("fresh", 7),
            23: ("fresh", 4),
            24: ("fresh", 3),
            25: ("use_soon", 2),
            26: ("use_soon", 1),
            27: ("past", 0),
            30: ("past", 0),
        }
        for day, (level, days_left) in expected.items():
            with self.subTest(day=day):
                found = self.level_on(manila(2026, 12, day))
                self.assertEqual(
                    (found["level"], found["days_left"]), (level, days_left)
                )

    def test_a_three_day_crop_is_use_soon_on_its_last_day(self):
        levels = [
            self.level_on(manila(2026, 12, day), shelf_life=3)["level"]
            for day in (20, 21, 22, 23)
        ]
        self.assertEqual(levels, ["fresh", "fresh", "use_soon", "past"])

    def test_the_day_turns_at_philippine_midnight(self):
        just_before = manila(2026, 12, 26, 23, 59)
        at_midnight = manila(2026, 12, 27, 0, 0)
        expires = best_before_for(self.HARVESTED, 7)
        self.assertEqual(
            freshness(self.HARVESTED, expires, now=just_before)["level"], "use_soon"
        )
        self.assertEqual(
            freshness(self.HARVESTED, expires, now=at_midnight)["level"], "past"
        )

    def test_it_gives_the_harvest_time_and_the_best_before_day(self):
        found = self.level_on(manila(2026, 12, 21))
        self.assertEqual(found["harvested_at"], self.HARVESTED)
        self.assertEqual(found["best_before"], date(2026, 12, 27))

    def test_no_harvest_time_or_no_best_before_gives_no_freshness(self):
        now = manila(2026, 12, 21)
        self.assertIsNone(freshness(None, manila(2026, 12, 27), now=now))
        self.assertIsNone(freshness(self.HARVESTED, None, now=now))

    def test_it_uses_the_current_time_when_none_is_given(self):
        harvested = datetime.now(MANILA) - timedelta(days=30)
        self.assertEqual(
            freshness(harvested, best_before_for(harvested, 7))["level"], "past"
        )
