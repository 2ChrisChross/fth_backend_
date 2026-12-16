"""Ticket 43: the 24-hour payment window (reminder and overdue times), the
Unpaid Order Status Staff close an unpaid Order with, and the late_payment
Buyer Strike reason."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0024_delivery_chosen_kinds"),
        ("businesses", "0023_uncollected_pickup_strikes"),
        ("farmers", "0015_who_carries_the_order"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="orderterms",
            name="order_terms_status_valid",
        ),
        migrations.AddField(
            model_name="orderterms",
            name="payment_overdue_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="orderterms",
            name="payment_reminded_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="buyerstrike",
            name="reason",
            field=models.CharField(
                choices=[
                    ("late_withdrawal", "Withdrew within 24 hours of the Pickup Date"),
                    (
                        "late_payment",
                        "Did not pay within 24 hours of the Payment request",
                    ),
                    ("staff_cancellation", "Cancelled by Staff with a Strike"),
                    ("uncollected_pickup", "Did not collect a Buyer Pickup"),
                ],
                max_length=32,
            ),
        ),
        migrations.AlterField(
            model_name="orderstatuschange",
            name="status",
            field=models.CharField(
                choices=[
                    ("proposed", "Proposed"),
                    ("accepted", "Accepted"),
                    ("picked_up", "Picked Up"),
                    ("arrived", "Arrived"),
                    ("completed", "Completed"),
                    ("declined", "Declined"),
                    ("withdrawn", "Withdrawn"),
                    ("lapsed", "Lapsed"),
                    ("cancelled", "Cancelled"),
                    ("unpaid", "Unpaid"),
                ],
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name="orderterms",
            name="status",
            field=models.CharField(
                choices=[
                    ("proposed", "Proposed"),
                    ("accepted", "Accepted"),
                    ("picked_up", "Picked Up"),
                    ("arrived", "Arrived"),
                    ("completed", "Completed"),
                    ("declined", "Declined"),
                    ("withdrawn", "Withdrawn"),
                    ("lapsed", "Lapsed"),
                    ("cancelled", "Cancelled"),
                    ("unpaid", "Unpaid"),
                ],
                default="proposed",
                max_length=16,
            ),
        ),
        migrations.AddConstraint(
            model_name="orderterms",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        [
                            "proposed",
                            "accepted",
                            "picked_up",
                            "arrived",
                            "completed",
                            "declined",
                            "withdrawn",
                            "lapsed",
                            "cancelled",
                            "unpaid",
                        ],
                    )
                ),
                name="order_terms_status_valid",
            ),
        ),
    ]
