"""Database checks for vehicles.

Added NOT VALID: PostgreSQL enforces them for every new or updated row at once,
but does not scan existing rows, so this migration cannot fail on old data or
lock the table for long. After `manage.py audit_data_integrity` reports no
violations, `manage.py audit_data_integrity --validate` marks them VALID.
"""

from django.db import migrations, models


def check_not_valid(model_name, table, name, condition, sql):
    return migrations.SeparateDatabaseAndState(
        state_operations=[
            migrations.AddConstraint(
                model_name=model_name,
                constraint=models.CheckConstraint(condition=condition, name=name),
            )
        ],
        database_operations=[
            migrations.RunSQL(
                f'ALTER TABLE "{table}" ADD CONSTRAINT "{name}" CHECK ({sql}) NOT VALID',
                f'ALTER TABLE "{table}" DROP CONSTRAINT IF EXISTS "{name}"',
            )
        ],
    )


class Migration(migrations.Migration):
    dependencies = [
        ("logistics", "0004_deliveryassignment"),
    ]

    operations = [
        check_not_valid(
            "vehicle",
            "VEHICLES",
            "vehicle_weight_capacity_positive",
            models.Q(max_weight_capacity_kg__gt=0),
            '"max_weight_capacity_kg" > 0',
        ),
        check_not_valid(
            "vehicle",
            "VEHICLES",
            "vehicle_volume_capacity_positive",
            models.Q(max_volume_capacity_m3__gt=0),
            '"max_volume_capacity_m3" > 0',
        ),
    ]
