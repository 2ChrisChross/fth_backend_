"""Ticket 32: stored notification kinds take the glossary's word for a Mover
choosing a Delivery. ``delivery.claimed`` becomes ``delivery.chosen`` and
``delivery.unclaimed`` becomes ``delivery.unchosen``, so notifications sent
before the rename read the same as new ones. Reversible."""

from django.db import migrations

RENAMED = {
    "delivery.claimed": "delivery.chosen",
    "delivery.unclaimed": "delivery.unchosen",
}


def rename(apps, renamed):
    Notification = apps.get_model("api", "Notification")
    for old, new in renamed.items():
        Notification.objects.filter(kind=old).update(kind=new)


def forwards(apps, schema_editor):
    rename(apps, RENAMED)


def backwards(apps, schema_editor):
    rename(apps, {new: old for old, new in RENAMED.items()})


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0023_payout_numbers"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
