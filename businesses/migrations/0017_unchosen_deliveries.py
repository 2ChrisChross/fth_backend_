"""Ticket 32: an Open Delivery no Mover has *chosen* (GLOSSARY.md), so the
``unclaimed_*`` timestamps become ``unchosen_*``. RenameField keeps the data."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("businesses", "0016_unclaimed_deliveries"),
    ]

    operations = [
        migrations.RenameField(
            model_name="orderterms",
            old_name="unclaimed_alerted_at",
            new_name="unchosen_alerted_at",
        ),
        migrations.RenameField(
            model_name="orderterms",
            old_name="unclaimed_offered_at",
            new_name="unchosen_offered_at",
        ),
    ]
