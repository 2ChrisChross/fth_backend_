from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("farmers", "0011_farm_crop_photos"),
    ]

    operations = [
        migrations.AddField(
            model_name="listingoperatingexpense",
            name="expense_date",
            field=models.DateField(blank=True, null=True),
        ),
    ]
