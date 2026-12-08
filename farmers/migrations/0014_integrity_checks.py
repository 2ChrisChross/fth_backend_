"""Database checks for crops and listings.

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
        ("farmers", "0013_listing_markup_per_kg"),
    ]

    operations = [
        check_not_valid(
            "crop",
            "CROPS",
            "crop_stock_nonnegative",
            models.Q(available_stock_kg__gte=0),
            '"available_stock_kg" >= 0',
        ),
        check_not_valid(
            "crop",
            "CROPS",
            "crop_price_nonnegative",
            models.Q(price_per_kg__gte=0),
            '"price_per_kg" >= 0',
        ),
        check_not_valid(
            "marketplacelisting",
            "MARKETPLACE_LISTINGS",
            "listing_price_nonnegative",
            models.Q(listing_price_per_kg__gte=0),
            '"listing_price_per_kg" >= 0',
        ),
        check_not_valid(
            "marketplacelisting",
            "MARKETPLACE_LISTINGS",
            "listing_is_active_flag",
            models.Q(is_active__in=[0, 1]),
            '"is_active" IN (0, 1)',
        ),
    ]
