"""Seed the Rate Card with the starting rates from ADR 0004.

They follow Lalamove's published Philippine rates for a vehicle that carries
that weight; Staff can change them on the dashboard at any time. Only fills an
empty Rate Card, so it never overwrites rates Staff have edited.
"""

from decimal import Decimal

from django.db import migrations

STARTING_RATES = (
    # (max weight kg, base fee ₱, per km ₱)
    ("20", "49", "6"),
    ("300", "115", "20"),
    ("600", "200", "20"),
    ("1000", "280", "20"),
    ("5000", "1600", "36"),
)


def seed(apps, schema_editor):
    RateCardBand = apps.get_model("businesses", "RateCardBand")
    if RateCardBand.objects.exists():
        return
    RateCardBand.objects.bulk_create(
        RateCardBand(
            max_weight_kg=Decimal(weight),
            base_fee=Decimal(base),
            per_km_rate=Decimal(per_km),
        )
        for weight, base, per_km in STARTING_RATES
    )


class Migration(migrations.Migration):
    dependencies = [("businesses", "0012_rate_card_and_delivery_fee")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
