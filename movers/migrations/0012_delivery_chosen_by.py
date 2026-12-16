"""Ticket 32: a Mover *chooses* an Open Delivery (GLOSSARY.md), so the
Delivery's ``claimed_by`` / ``claimed_at`` become ``chosen_by`` / ``chosen_at``.
RenameField keeps every existing row and value."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("logistics", "0011_strikes"),
        ("api", "0023_payout_numbers"),
    ]

    operations = [
        migrations.RenameField(
            model_name="delivery", old_name="claimed_by", new_name="chosen_by"
        ),
        migrations.RenameField(
            model_name="delivery", old_name="claimed_at", new_name="chosen_at"
        ),
        migrations.AlterField(
            model_name="delivery",
            name="chosen_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="chosen_deliveries",
                to="api.user",
            ),
        ),
    ]
