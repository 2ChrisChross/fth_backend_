"""Database checks for users, orders and order items; index on phone numbers.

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
        ("api", "0019_create_cache_table"),
    ]

    operations = [
        # Verification, recovery and code requests look users up by number.
        migrations.AlterField(
            model_name="phonenumber",
            name="mobile_number",
            field=models.CharField(
                blank=True, db_index=True, max_length=255, null=True
            ),
        ),
        check_not_valid(
            "user",
            "USERS",
            "user_is_verified_state",
            models.Q(is_verified__in=[0, 1, 2]),
            '"is_verified" IN (0, 1, 2)',
        ),
        check_not_valid(
            "order",
            "ORDERS",
            "order_total_nonnegative",
            models.Q(total_payment__gte=0),
            '"total_payment" >= 0',
        ),
        check_not_valid(
            "orderitem",
            "ORDER_ITEMS",
            "order_item_quantity_positive",
            models.Q(quantity_ordered_kg__gt=0),
            '"quantity_ordered_kg" > 0',
        ),
        check_not_valid(
            "orderitem",
            "ORDER_ITEMS",
            "order_item_price_nonnegative",
            models.Q(price_at_purchase__gte=0),
            '"price_at_purchase" >= 0',
        ),
    ]
