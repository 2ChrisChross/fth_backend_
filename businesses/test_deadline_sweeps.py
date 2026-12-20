"""Ops-safety ticket 01: process_order_deadlines fails safe and visible.

Every sweep runs even when an earlier one raises; each failure is logged with
its traceback, and the command ends in an error (a non-zero exit code) so the
scheduler marks the run failed.
"""

import os
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
COMMAND = "businesses.management.commands.process_order_deadlines"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DeadlineSweepFailureTests(TestCase):
    def run_deadlines(self):
        out, err = StringIO(), StringIO()
        call_command("process_order_deadlines", stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()

    def test_a_clean_run_reports_every_sweep_and_succeeds(self):
        out, err = self.run_deadlines()
        self.assertIn("Payments: 0 Buyer(s) reminded, 0 overdue order(s)", out)
        self.assertIn("Uncollected Buyer Pickups: 0 lapsed.", out)
        self.assertIn("Payouts: 0 released, 0 sent, 0 resent.", out)
        self.assertIn("Ratings Due texts: 0 SMS-only Farmer(s) texted.", out)
        self.assertIn("Ratings Due: 0 reminder(s) sent.", out)
        self.assertIn("All 9 deadline sweeps ran.", out)
        self.assertEqual(err, "")

    def test_a_failing_sweep_does_not_stop_the_later_ones(self):
        with (
            patch(
                f"{COMMAND}.remind_due_payments", side_effect=RuntimeError("db hiccup")
            ),
            self.assertLogs(COMMAND, level="ERROR") as logs,
            self.assertRaises(CommandError) as raised,
        ):
            self.run_deadlines()
        self.assertEqual(raised.exception.returncode, 1)
        self.assertIn("payment reminders", str(raised.exception))
        [record] = logs.records
        self.assertIn("payment reminders", record.getMessage())
        self.assertIsNotNone(record.exc_info)  # the traceback is logged
        self.assertIs(record.exc_info[0], RuntimeError)

    def test_the_summary_still_lists_the_sweeps_that_ran(self):
        out, err = StringIO(), StringIO()
        with (
            patch(f"{COMMAND}.alert_unchosen", side_effect=RuntimeError("boom")),
            patch(f"{COMMAND}.process_payouts", side_effect=RuntimeError("boom")),
            self.assertLogs(COMMAND, level="ERROR") as logs,
            self.assertRaisesMessage(
                CommandError,
                "2 of 9 deadline sweeps failed: unchosen Delivery alerts, Payouts",
            ),
        ):
            call_command("process_order_deadlines", stdout=out, stderr=err)
        self.assertEqual(len(logs.records), 2)
        # The sweeps after each failure still ran and reported.
        self.assertIn("Payments: 0 Buyer(s) reminded", out.getvalue())
        self.assertIn("Uncollected Buyer Pickups: 0 lapsed.", out.getvalue())
        self.assertNotIn("Payouts:", out.getvalue())
        self.assertIn("unchosen Delivery alerts failed", err.getvalue())
        self.assertIn("Payouts failed", err.getvalue())
