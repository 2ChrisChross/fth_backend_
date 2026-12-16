"""Ticket 05: Movers use the glossary's names in the database.

Renames only: every row is kept. LOGISTICS_COMPANIES becomes MOVERS, its
"business" columns become Mover columns (Business is reserved for Buyers), the
Logistics_Manager role value becomes Mover_Manager (its ordering, and so every
Account's role, is unchanged) and Mover addresses get the "mover" type.
"""

import django.db.models.deletion
from django.db import migrations, models

ROLE_RENAMES = (("Logistics_Manager", "Mover_Manager"),)
ADDRESS_TYPES = (("logistics_business", "mover"),)


def rename_values(apps, renames, address_types):
    EnumeratedValue = apps.get_model("api", "EnumeratedValue")
    Address = apps.get_model("api", "Address")
    for old, new in renames:
        roles = EnumeratedValue.objects.filter(type__iexact="role")
        if not roles.filter(value__iexact=new).exists():
            roles.filter(value__iexact=old).update(value=new)
    for old, new in address_types:
        Address.objects.filter(address_type=old).update(address_type=new)


def forwards(apps, schema_editor):
    rename_values(apps, ROLE_RENAMES, ADDRESS_TYPES)


def backwards(apps, schema_editor):
    rename_values(
        apps,
        [(new, old) for old, new in ROLE_RENAMES],
        [(new, old) for old, new in ADDRESS_TYPES],
    )


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0021_notifications"),
        ("logistics", "0007_remove_mover_verified_flag"),
    ]

    operations = [
        migrations.RenameModel(old_name="LogisticsCompany", new_name="Mover"),
        migrations.AlterModelTable(name="mover", table="MOVERS"),
        migrations.AlterModelOptions(
            name="mover",
            options={
                "managed": True,
                "verbose_name": "mover",
                "verbose_name_plural": "movers",
            },
        ),
        migrations.RenameField(
            model_name="mover", old_name="logistics_business_id", new_name="mover_id"
        ),
        migrations.RenameField(
            model_name="mover", old_name="business_name", new_name="mover_name"
        ),
        migrations.AlterField(
            model_name="mover",
            name="user",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="mover",
                to="api.user",
            ),
        ),
        migrations.AlterField(
            model_name="mover",
            name="address",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="movers",
                to="api.address",
            ),
        ),
        migrations.RenameField(
            model_name="vehicle", old_name="logistics_business", new_name="mover"
        ),
        migrations.RenameField(
            model_name="deliveryassignment", old_name="company", new_name="mover"
        ),
        migrations.RenameModel(
            old_name="LogisticsDocumentUpload", new_name="MoverDocumentUpload"
        ),
        migrations.RunSQL(
            sql='ALTER INDEX IF EXISTS "idx_logistics_companies_address" '
            'RENAME TO "idx_movers_address"',
            reverse_sql='ALTER INDEX IF EXISTS "idx_movers_address" '
            'RENAME TO "idx_logistics_companies_address"',
        ),
        migrations.RunPython(forwards, backwards),
    ]
