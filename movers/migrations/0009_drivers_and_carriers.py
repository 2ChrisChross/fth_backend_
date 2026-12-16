"""Ticket 08: Drivers are a Mover's own records; a Trip pairs one Driver with
one Vehicle (its Carrier). The old DeliveryTrip.driver pointed at the signed-in
Mover Manager; it is renamed planned_by so existing Trips keep that link."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0022_mover_kinds"),
        ("logistics", "0008_mover_names"),
    ]

    operations = [
        migrations.CreateModel(
            name="Driver",
            fields=[
                ("driver_id", models.AutoField(primary_key=True, serialize=False)),
                ("full_name", models.CharField(max_length=255)),
                ("phone_number", models.CharField(max_length=32)),
                ("licence_number", models.CharField(max_length=64)),
                ("licence_expiry", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                (
                    "mover",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="drivers",
                        to="logistics.mover",
                    ),
                ),
            ],
            options={
                "db_table": "DRIVERS",
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=("mover", "licence_number"),
                        name="uq_driver_licence_per_mover",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("full_name", ""), _negated=True),
                        name="driver_name_present",
                    ),
                ],
            },
        ),
        migrations.RenameField(
            model_name="deliverytrip", old_name="driver", new_name="planned_by"
        ),
        migrations.AlterField(
            model_name="deliverytrip",
            name="planned_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="planned_trips",
                to="api.user",
            ),
        ),
        migrations.AddField(
            model_name="deliverytrip",
            name="driver",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="trips",
                to="logistics.driver",
            ),
        ),
        migrations.AddConstraint(
            model_name="deliverytrip",
            constraint=models.UniqueConstraint(
                condition=models.Q(("trip_status__in", (1, 2))),
                fields=("driver",),
                name="uq_driver_one_trip_in_progress",
            ),
        ),
    ]
