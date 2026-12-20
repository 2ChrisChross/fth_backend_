"""The Staff pages' Python filters mirror the shared format helper
(shared/static/shared/format.js); they are kept apart on purpose. Both sides
read the same samples, shared/format_samples.json, so a change to one side
only fails a test (code review S8; shared/test_format.js is the other side).
"""

import json
from datetime import date, datetime
from pathlib import Path

from django.test import SimpleTestCase

from dashboard.templatetags.staff_dates import day, when
from dashboard.templatetags.staff_look import kg, peso, phone, place

SAMPLES = json.loads(
    (
        Path(__file__).resolve().parent.parent / "shared" / "format_samples.json"
    ).read_text(encoding="utf-8")
)
TODAY = datetime.fromisoformat(SAMPLES["now"]).date()


def instant(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


class FormatParityTests(SimpleTestCase):
    def check(self, kind, show, read=lambda value: value):
        for value, text in SAMPLES[kind]:
            with self.subTest(kind=kind, value=value):
                self.assertEqual(show(read(value)), text)

    def test_money_weight_and_phone_read_as_the_format_helper_writes_them(self):
        self.check("money", peso)
        self.check("weight", kg)
        self.check("phone", phone)

    def test_dates_and_moments_read_as_the_format_helper_writes_them(self):
        self.check("date", lambda value: day(value, TODAY), date.fromisoformat)
        self.check("dateTime", lambda value: when(value, TODAY), instant)

    def test_an_address_reads_as_the_format_helper_writes_it(self):
        # Capstone ticket 46: no stray comma without a house number or street.
        self.check("place", place)
