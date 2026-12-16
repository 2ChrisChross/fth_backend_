"""Ticket 41: a Preorder's Payout no longer waits for the Crop to be Ready
for Delivery; the Buyer pays on receipt, so there is nothing to wait for.

Any Payout still waiting becomes pending, and the next process_order_deadlines
run sends it.
"""

from django.db import migrations, models


def waiting_to_pending(apps, schema_editor):
    Payout = apps.get_model("payments", "Payout")
    Payout.objects.filter(status="waiting").update(status="pending")


class Migration(migrations.Migration):
    dependencies = [
        ("payments", "0003_refunds_and_owed"),
    ]

    operations = [
        migrations.RunPython(waiting_to_pending, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="payout",
            name="status",
            field=models.CharField(
                choices=[
                    ("no_number", "No Payout number"),
                    ("pending", "Ready to send"),
                    ("sending", "Sending"),
                    ("sent", "Sent, awaiting confirmation"),
                    ("succeeded", "Paid out"),
                    ("failed", "Failed"),
                    ("cancelled", "Cancelled"),
                ],
                max_length=10,
            ),
        ),
    ]
