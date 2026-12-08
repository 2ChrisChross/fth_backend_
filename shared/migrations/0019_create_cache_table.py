from django.core.management import call_command
from django.db import migrations


def create_cache_table(apps, schema_editor):
    # Creates the DatabaseCache table named in settings.CACHES (fth_cache).
    # Idempotent, and a no-op when the configured cache is not a database cache.
    call_command("createcachetable", database=schema_editor.connection.alias)


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0018_mockbuyer_mockbuyerreply"),
    ]

    operations = [
        migrations.RunPython(create_cache_table, migrations.RunPython.noop),
    ]
