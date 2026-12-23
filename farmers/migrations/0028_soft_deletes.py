"""Soft deletes ticket 01 (the owner's rule: nothing a person gave us is
erased). A crop growth photo and a Listing expense line the Farmer deletes
are marked (``deleted_at``) and kept; every row already there has none.
``PAST_PHOTOS`` records a Crop's or a Farm's main photo the Farmer replaced
or removed, whose file stays in storage; it starts empty."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0032_user_verification_code_copy"),
        ("farmers", "0027_listing_deleted_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="cropstagephoto",
            name="deleted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="listingoperatingexpense",
            name="deleted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name="PastPhoto",
            fields=[
                ("past_photo_id", models.AutoField(primary_key=True, serialize=False)),
                ("storage_key", models.CharField(max_length=255)),
                (
                    "reason",
                    models.CharField(
                        choices=[("replaced", "Replaced"), ("removed", "Removed")],
                        max_length=10,
                    ),
                ),
                ("ended_at", models.DateTimeField()),
                (
                    "crop",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="past_photos",
                        to="farmers.crop",
                    ),
                ),
                (
                    "farm",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="past_photos",
                        to="farmers.farm",
                    ),
                ),
                (
                    "owner",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="past_photos",
                        to="api.user",
                    ),
                ),
            ],
            options={
                "db_table": "PAST_PHOTOS",
                "ordering": ("ended_at", "past_photo_id"),
            },
        ),
    ]
