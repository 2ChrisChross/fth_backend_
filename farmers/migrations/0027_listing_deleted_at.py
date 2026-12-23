"""A Farmer may delete a Listing (mobile-app asks ticket 01): ``deleted_at``
says when. A deleted Listing is always taken down (``is_active`` 0); every
Listing already there has none."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("farmers", "0026_region_iii_crop_types"),
    ]

    operations = [
        migrations.AddField(
            model_name="marketplacelisting",
            name="deleted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="marketplacelisting",
            constraint=models.CheckConstraint(
                condition=models.Q(("deleted_at__isnull", True), ("is_active", 0), _connector="OR"),
                name="listing_deleted_is_inactive",
            ),
        ),
    ]
