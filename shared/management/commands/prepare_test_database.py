"""Create the disposable test database with the historical schema preloaded.

The oldest tables come from database_migrations/20260930_local_dev_schema.sql,
not from Django migrations, so `manage.py test` cannot build a test database
from scratch. This command (re)creates `test_<NAME>`, loads that schema, and
leaves the rest to `manage.py test --keepdb`, which applies the migrations.
"""

from pathlib import Path

import psycopg2
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from psycopg2 import sql

LOCAL_HOSTS = {"", "localhost", "127.0.0.1", "::1", "postgres"}
SCHEMA = (
    Path(settings.BASE_DIR) / "database_migrations" / "20260930_local_dev_schema.sql"
)


class Command(BaseCommand):
    help = (
        "Recreate the local test database (test_<NAME>) with the historical "
        "schema, then run: python manage.py test --keepdb"
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--allow-host",
            default="",
            help="Extra database host to allow (for example a CI service name).",
        )

    def handle(self, *args, **options):
        database = settings.DATABASES["default"]
        host = database.get("HOST") or ""
        allowed = LOCAL_HOSTS | ({options["allow_host"]} - {""})
        if host not in allowed:
            raise CommandError(
                f"Refusing to touch non-local database host {host!r}."
            )
        test_name = database.get("TEST", {}).get("NAME") or (
            "test_" + database["NAME"]
        )
        if not test_name.startswith("test_"):
            raise CommandError("The test database name must start with 'test_'.")

        params = {
            "user": database.get("USER"),
            "password": database.get("PASSWORD"),
            "host": host or None,
            "port": database.get("PORT") or None,
        }
        admin = psycopg2.connect(dbname="postgres", **params)
        admin.autocommit = True
        with admin.cursor() as cursor:
            cursor.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    sql.Identifier(test_name)
                )
            )
            cursor.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(test_name))
            )
        admin.close()

        connection = psycopg2.connect(dbname=test_name, **params)
        try:
            with connection, connection.cursor() as cursor:
                cursor.execute(SCHEMA.read_text(encoding="utf-8"))
        finally:
            connection.close()
        self.stdout.write(
            self.style.SUCCESS(
                f"Created {test_name} with the historical schema. "
                "Now run: python manage.py test --keepdb"
            )
        )
