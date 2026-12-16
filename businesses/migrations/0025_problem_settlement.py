"""Ticket 44: what kind of problem the Buyer reported, and how Staff settled
it: what the Buyer owes and the shortfall each Payout bears."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0024_delivery_chosen_kinds'),
        ('businesses', '0024_payment_window_and_unpaid'),
        ('farmers', '0015_who_carries_the_order'),
    ]

    operations = [
        migrations.AddField(
            model_name='orderterms',
            name='delivery_fee_shortfall',
            field=models.DecimalField(db_default=0, decimal_places=2, default=0, max_digits=12),
        ),
        migrations.AddField(
            model_name='orderterms',
            name='farmer_shortfall',
            field=models.DecimalField(db_default=0, decimal_places=2, default=0, max_digits=12),
        ),
        migrations.AddField(
            model_name='orderterms',
            name='problem_kind',
            field=models.CharField(blank=True, choices=[('short', 'Short'), ('damaged', 'Damaged'), ('wrong', 'Wrong produce')], max_length=16),
        ),
        migrations.AddField(
            model_name='orderterms',
            name='problem_settled_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='orderterms',
            name='settled_amount',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True),
        ),
        migrations.AddConstraint(
            model_name='orderterms',
            constraint=models.CheckConstraint(condition=models.Q(('farmer_shortfall__gte', 0), ('delivery_fee_shortfall__gte', 0), ('delivery_fee_shortfall__lte', models.F('delivery_fee')), models.Q(('settled_amount__isnull', True), ('settled_amount__gte', 0), _connector='OR')), name='order_terms_problem_settled_within_amounts'),
        ),
    ]
