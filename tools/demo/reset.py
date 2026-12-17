"""Drop and rebuild the demo database: historical schema, migrations, seed."""

from pathlib import Path

import django
import psycopg2
from django.conf import settings
from django.core.management import call_command
from django.db import connections, transaction
from psycopg2 import sql

from .cli import REPO

SCHEMA = REPO / "database_migrations" / "20260930_local_dev_schema.sql"


def reset(options):
    database = settings.DATABASES["default"]
    params = {
        "user": database.get("USER"),
        "password": database.get("PASSWORD"),
        "host": database.get("HOST") or None,
        "port": database.get("PORT") or None,
    }
    name = sql.Identifier(database["NAME"])
    admin = psycopg2.connect(dbname="postgres", **params)
    admin.autocommit = True
    with admin.cursor() as cursor:
        cursor.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        cursor.execute(sql.SQL("CREATE DATABASE {}").format(name))
    admin.close()

    demo = psycopg2.connect(dbname=database["NAME"], **params)
    with demo, demo.cursor() as cursor:
        cursor.execute(Path(SCHEMA).read_text(encoding="utf-8"))
    demo.close()

    django.setup()
    call_command("migrate", "--noinput", verbosity=0)
    from .seed import seed

    with transaction.atomic():
        seed()
    connections.close_all()
    print(f"Demo database {database['NAME']} is ready.")
