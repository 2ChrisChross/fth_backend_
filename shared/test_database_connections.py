"""Database connections are kept open between requests (performance ticket
07): CONN_MAX_AGE from DB_CONN_MAX_AGE (default 60 seconds) and
CONN_HEALTH_CHECKS on, for DATABASE_URL and for the local settings alike.

Settings are read once per process, so each case runs in a fresh Python
process with its own environment.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.db import connection
from django.test import SimpleTestCase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"

SETTINGS_PROBE = """
import json
from django.conf import settings
database = settings.DATABASES["default"]
print(json.dumps({
    "max_age": database.get("CONN_MAX_AGE", 0),
    "health_checks": database.get("CONN_HEALTH_CHECKS", False),
    "host": database.get("HOST"),
}))
"""

# Three GET / through Django's real WSGI handler, as a gunicorn sync worker
# serves them: request_started/request_finished run close_old_connections.
# After each, the PostgreSQL backend this process still holds (None: closed).
REQUEST_PROBE = """
import io, json, sys
import django
django.setup()
from django.core.handlers.wsgi import WSGIHandler
from django.db import connection

handler = WSGIHandler()
held = []
for _ in range(3):
    environ = {
        "REQUEST_METHOD": "GET", "PATH_INFO": "/", "QUERY_STRING": "",
        "SERVER_NAME": "localhost", "SERVER_PORT": "80",
        "HTTP_HOST": "localhost", "wsgi.input": io.BytesIO(b""),
        "wsgi.errors": sys.stderr, "wsgi.url_scheme": "http",
    }
    statuses = []
    response = handler(environ, lambda status, headers: statuses.append(status))
    body = b"".join(response)
    response.close()
    raw = connection.connection
    held.append({
        "status": statuses[0],
        "body": body.decode(),
        "pid": raw.get_backend_pid() if raw is not None else None,
    })
print(json.dumps(held))
"""


def run_probe(script, **env):
    environment = {
        key: value
        for key, value in os.environ.items()
        if key not in ("DATABASE_URL", "DB_CONN_MAX_AGE")
    }
    environment.update(
        {
            "DEBUG": "true",
            "SECRET_KEY": "x" * 60,
            "DJANGO_SETTINGS_MODULE": "fth_backend.settings",
            "CACHE_BACKEND": "locmem",
            **env,
        }
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(settings.BASE_DIR),
        env=environment,
        capture_output=True,
        text=True,
    )
    return result


def probe(script, **env):
    result = run_probe(script, **env)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout.strip().splitlines()[-1])


URL = "postgres://fth:secret@db.example.com:5432/fth"


class ConnectionSettingsTests(SimpleTestCase):
    def test_local_settings_keep_connections_60_seconds_with_health_checks(self):
        found = probe(SETTINGS_PROBE)
        self.assertEqual(found["max_age"], 60)
        self.assertIs(found["health_checks"], True)

    def test_database_url_keeps_connections_60_seconds_with_health_checks(self):
        found = probe(SETTINGS_PROBE, DATABASE_URL=URL)
        self.assertEqual(found["host"], "db.example.com")
        self.assertEqual(found["max_age"], 60)
        self.assertIs(found["health_checks"], True)

    def test_db_conn_max_age_sets_it_for_both(self):
        self.assertEqual(probe(SETTINGS_PROBE, DB_CONN_MAX_AGE="300")["max_age"], 300)
        found = probe(SETTINGS_PROBE, DATABASE_URL=URL, DB_CONN_MAX_AGE="5")
        self.assertEqual(found["max_age"], 5)

    def test_zero_turns_it_off_and_empty_means_the_default(self):
        self.assertEqual(probe(SETTINGS_PROBE, DB_CONN_MAX_AGE="0")["max_age"], 0)
        found = probe(SETTINGS_PROBE, DATABASE_URL=URL, DB_CONN_MAX_AGE="0")
        self.assertEqual(found["max_age"], 0)
        self.assertEqual(probe(SETTINGS_PROBE, DB_CONN_MAX_AGE=" ")["max_age"], 60)

    def test_a_value_that_is_not_a_whole_number_of_seconds_stops_startup(self):
        for value in ("forever", "-1", "1.5"):
            with self.subTest(value=value):
                result = run_probe(SETTINGS_PROBE, DB_CONN_MAX_AGE=value)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("DB_CONN_MAX_AGE", result.stderr)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ConnectionReuseTests(SimpleTestCase):
    """Against the test database, through the real request cycle."""

    # So the runner sets up the test database even when only this class runs.
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def database_env(self):
        # The test runner has already pointed NAME at the test database.
        database = connection.settings_dict
        return {
            "POSTGRES_DB": database["NAME"],
            "POSTGRES_USER": database["USER"],
            "POSTGRES_PASSWORD": database["PASSWORD"],
            "POSTGRES_HOST": database["HOST"] or "localhost",
            "POSTGRES_PORT": str(database["PORT"] or "5432"),
        }

    def test_the_next_request_reuses_the_same_connection(self):
        held = probe(REQUEST_PROBE, **self.database_env())
        self.assertEqual([r["status"] for r in held], ["200 OK"] * 3)
        pids = [r["pid"] for r in held]
        self.assertIsNotNone(pids[0])
        self.assertEqual(len(set(pids)), 1, pids)

    def test_zero_closes_it_after_every_request_as_before(self):
        held = probe(REQUEST_PROBE, DB_CONN_MAX_AGE="0", **self.database_env())
        self.assertEqual([r["status"] for r in held], ["200 OK"] * 3)
        self.assertEqual([r["pid"] for r in held], [None] * 3)

    def test_the_answer_is_the_same_either_way(self):
        kept = probe(REQUEST_PROBE, **self.database_env())
        closed = probe(REQUEST_PROBE, DB_CONN_MAX_AGE="0", **self.database_env())
        self.assertEqual([r["body"] for r in kept], [r["body"] for r in closed])
        self.assertEqual(
            json.loads(kept[0]["body"]), {"message": "FTH API is running."}
        )
