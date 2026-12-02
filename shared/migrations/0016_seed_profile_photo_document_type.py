from django.db import migrations

from shared.enums import TABLE, order_column

PROFILE_PHOTO = ("document_type", "Profile_Photo", 15)


def seed_profile_photo(apps, schema_editor):
    """Add the row only when neither the value nor its ordering already exists."""
    connection = schema_editor.connection
    column = order_column(connection_=connection)
    if column is None:
        print("\n  Skipped Profile_Photo seed: no ordering column found.")
        return
    table = connection.ops.quote_name(TABLE)
    quoted = connection.ops.quote_name(column)
    type_, value, ordering = PROFILE_PHOTO
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT 1 FROM {table} WHERE type = %s AND LOWER(value) = LOWER(%s)",
            [type_, value],
        )
        if cursor.fetchone():
            return
        cursor.execute(
            f"SELECT 1 FROM {table} WHERE type = %s AND {quoted} = %s",
            [type_, ordering],
        )
        if cursor.fetchone():
            cursor.execute(
                f"SELECT COALESCE(MAX({quoted}), 0) + 1 FROM {table} WHERE type = %s",
                [type_],
            )
            ordering = cursor.fetchone()[0]
        cursor.execute(
            f"INSERT INTO {table} (type, value, {quoted}) VALUES (%s, %s, %s)",
            [type_, value, ordering],
        )


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0015_user_preferred_area_unit"),
    ]

    operations = [
        migrations.RunPython(seed_profile_photo, migrations.RunPython.noop),
    ]
