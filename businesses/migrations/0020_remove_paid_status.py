"""Ticket 41: there is no Paid Order Status any more. The Buyer pays on
receipt (ADR 0005), and paying completes the Order.

An Order left Paid by the old pay-first flow (only ever in the Payments
sandbox) goes back to Accepted and keeps its Payment, so it can still be
cancelled and refunded until tickets 46-47. Its history keeps the Paid step.
"""

from django.db import migrations, models

STATUSES = [
    ("proposed", "Proposed"),
    ("accepted", "Accepted"),
    ("picked_up", "Picked Up"),
    ("arrived", "Arrived"),
    ("completed", "Completed"),
    ("declined", "Declined"),
    ("withdrawn", "Withdrawn"),
    ("lapsed", "Lapsed"),
    ("cancelled", "Cancelled"),
]


def paid_back_to_accepted(apps, schema_editor):
    OrderTerms = apps.get_model("businesses", "OrderTerms")
    OrderTerms.objects.filter(status="paid").update(status="accepted")


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0024_delivery_chosen_kinds"),
        ("businesses", "0019_payment_requested"),
        ("farmers", "0015_who_carries_the_order"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="orderterms",
            name="order_terms_status_valid",
        ),
        migrations.RunPython(paid_back_to_accepted, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="orderstatuschange",
            name="status",
            field=models.CharField(choices=STATUSES, max_length=16),
        ),
        migrations.AlterField(
            model_name="orderterms",
            name="status",
            field=models.CharField(choices=STATUSES, default="proposed", max_length=16),
        ),
        migrations.AddConstraint(
            model_name="orderterms",
            constraint=models.CheckConstraint(
                condition=models.Q(status__in=[key for key, _ in STATUSES]),
                name="order_terms_status_valid",
            ),
        ),
    ]
