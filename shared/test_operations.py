"""Ops-safety ticket 01: failures are visible in the log, and the health check
tells whether the database and the cache table work."""

import os
import subprocess
import sys
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError
from django.test import SimpleTestCase, TestCase, override_settings

MAINTENANCE = "shared.management.commands.run_daily_maintenance"
UP = {"message": "FTH API is running."}
DOWN = {"message": "FTH API is unavailable."}


def database_cache(table):
    return {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": table,
        }
    }


class HealthCheckTests(TestCase):
    """GET / is Render's health check: unauthenticated, cheap, no internals."""

    @override_settings(CACHES=database_cache("fth_cache"))
    def test_up_when_the_database_and_the_cache_table_work(self):
        # Tests use a memory cache, so the test database has no fth_cache
        # table; make it here (rolled back with the test).
        call_command("createcachetable")
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, UP)
        response = self.client.head("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"")

    def test_down_when_the_database_is_unreachable(self):
        with (
            patch(
                "django.db.backends.base.base.BaseDatabaseWrapper.ensure_connection",
                side_effect=OperationalError("could not connect to 10.0.0.5:5432"),
            ),
            self.assertLogs("shared.views", level="ERROR"),
        ):
            response = self.client.get("/")
        self.assertEqual(response.status_code, 503)
        self.assertJSONEqual(response.content, DOWN)  # nothing about the cause

    @override_settings(CACHES=database_cache("fth_no_such_cache_table"))
    def test_down_when_the_cache_table_is_missing(self):
        with self.assertLogs("shared.views", level="ERROR"):
            response = self.client.get("/")
        self.assertEqual(response.status_code, 503)
        self.assertJSONEqual(response.content, DOWN)


class DailyMaintenanceLoggingTests(TestCase):
    @patch(f"{MAINTENANCE}.call_command", side_effect=[RuntimeError("R2 down"), None])
    def test_a_failed_step_is_logged_with_its_traceback(self, purge):
        with (
            self.assertLogs(MAINTENANCE, level="ERROR") as logs,
            self.assertRaises(CommandError),
        ):
            call_command("run_daily_maintenance", stdout=StringIO(), stderr=StringIO())
        [record] = logs.records
        self.assertIn("purge_rejected_documents", record.getMessage())
        self.assertIs(record.exc_info[0], RuntimeError)
        self.assertEqual(purge.call_count, 2)


# Log from the project's own loggers the way production does (DEBUG off).
LOG_PROBE = """
import logging
import django

django.setup()
logging.getLogger("shared.notifications").info("probe info from an app")
logging.getLogger("payments.xendit").warning("probe gateway warning")
try:
    raise RuntimeError("probe failure")
except RuntimeError:
    logging.getLogger("businesses.management.commands.x").exception("probe sweep")
logging.getLogger("some.library").info("probe library chatter")
logging.getLogger("django.request").error("probe server error")
"""


class LoggingConfigurationTests(SimpleTestCase):
    def run_probe(self, **env):
        result = subprocess.run(
            [sys.executable, "-c", LOG_PROBE],
            cwd=Path(settings.BASE_DIR),
            env={
                **os.environ,
                "DEBUG": "false",
                "SECRET_KEY": "x" * 60,
                "DJANGO_SETTINGS_MODULE": "fth_backend.settings",
                **env,
            },
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stderr

    def test_app_logs_and_tracebacks_reach_stderr_in_production(self):
        logged = self.run_probe(LOG_LEVEL="")
        self.assertIn("INFO shared.notifications: probe info from an app", logged)
        self.assertIn("WARNING payments.xendit: probe gateway warning", logged)
        self.assertIn("ERROR businesses.management.commands.x: probe sweep", logged)
        self.assertIn("RuntimeError: probe failure", logged)  # the traceback
        self.assertIn("ERROR django.request: probe server error", logged)
        self.assertNotIn("probe library chatter", logged)

    def test_log_level_can_be_raised(self):
        logged = self.run_probe(LOG_LEVEL="WARNING")
        self.assertNotIn("probe info from an app", logged)
        self.assertIn("probe gateway warning", logged)
