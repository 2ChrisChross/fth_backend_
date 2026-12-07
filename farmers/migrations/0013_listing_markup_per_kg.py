from decimal import Decimal

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("farmers", "0012_listingoperatingexpense_expense_date"),
    ]

    operations = [
        migrations.AddField(
            model_name="marketplacelisting",
            name="markup_per_kg",
            field=models.DecimalField(
                db_default=Decimal("0.00"),
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=12,
                validators=[django.core.validators.MinValueValidator(Decimal("0"))],
            ),
        ),
        migrations.AddConstraint(
            model_name="marketplacelisting",
            constraint=models.CheckConstraint(
                condition=models.Q(markup_per_kg__gte=0),
                name="listing_markup_nonnegative",
            ),
        ),
    ]
