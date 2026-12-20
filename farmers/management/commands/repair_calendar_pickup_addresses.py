"""Move crop calendars left on an old Farm address to their Farm's address.

Before capstone ticket 30, editing a Farm's address gave the Farm a new
address row and left its crop calendars' pickup address on the old one,
which may have no map pin, so Buyers could not order. This finds every crop
calendar of an active Farm whose pickup address is a Farm address that is not
its own Farm's current one, and moves it to the Farm's address.

Dry run by default (or with --dry-run): prints counts only. With --apply it
moves them in one transaction and writes one audit entry per calendar. Never
prints names or addresses. A calendar with its own pickup address (not a Farm
address), or none, is left alone.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from farmers.farm_addresses import calendars_left_behind
from farmers.models import CropCalendar
from shared.audit import _log_audit_change


def _calendars(count):
    return f"{count} crop calendar{'' if count == 1 else 's'}"


def _farms(count):
    return f"{count} Farm{'' if count == 1 else 's'}"


class Command(BaseCommand):
    help = (
        "Move crop calendars left on an old Farm address to their Farm's "
        "address (dry run by default)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true", help="Count only (the default)."
        )
        parser.add_argument("--apply", action="store_true", help="Write changes.")

    def handle(self, *args, **options):
        if options["dry_run"] and options["apply"]:
            raise CommandError("Choose --dry-run or --apply, not both.")
        with transaction.atomic():
            calendars = list(calendars_left_behind().select_for_update(of=("self",)))
            farms = len({calendar.crop.farm_id for calendar in calendars})
            found = f"{_calendars(len(calendars))} on {_farms(farms)}"
            if not options["apply"]:
                self.stdout.write(
                    f"{found} point at an address their Farm no longer uses."
                )
                self.stdout.write("Dry run: nothing changed. Re-run with --apply.")
                return
            for calendar in calendars:
                farm = calendar.crop.farm
                old_id = calendar.pickup_address_id
                CropCalendar.objects.filter(pk=calendar.pk).update(
                    pickup_address_id=farm.address_id
                )
                _log_audit_change(
                    user=farm.user,
                    action_type="CALENDAR_PICKUP_ADDRESS_REPAIRED",
                    target_table="CROP_CALENDARS",
                    target_id=calendar.pk,
                    old_values={"pickup_address_id": old_id},
                    new_values={"pickup_address_id": farm.address_id},
                )
        self.stdout.write(self.style.SUCCESS(f"Moved {found} to their Farm's address."))
