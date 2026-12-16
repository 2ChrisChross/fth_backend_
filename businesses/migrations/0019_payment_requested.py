"""Ticket 39: when the Buyer was asked to pay, once the produce reached them
(ADR 0005). A Buyer Pickup sets it when the Farmer marks it Picked Up."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("businesses", "0018_unchosen_deliveries"),
    ]

    operations = [
        migrations.AddField(
            model_name="orderterms",
            name="payment_requested_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
