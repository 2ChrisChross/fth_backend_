"""Ticket 47: v3 has no refunds and no amounts owed (ADR 0005).

- REFUNDS and OWED_AMOUNTS are dropped, with Payout.deducted: Payouts are
  never reduced by an amount owed.
- Payment.needs_refund becomes Payment.needs_attention, the one flag for "Staff
  must look at this Payment by hand" (it cleared on a closed Order, or its
  Order was cancelled with it cleared). Flagged rows stay flagged.
"""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("payments", "0004_remove_waiting_payouts"),
    ]

    operations = [
        migrations.DeleteModel(name="Refund"),
        migrations.DeleteModel(name="OwedAmount"),
        migrations.RemoveField(model_name="payout", name="deducted"),
        migrations.RenameField(
            model_name="payment", old_name="needs_refund", new_name="needs_attention"
        ),
    ]
