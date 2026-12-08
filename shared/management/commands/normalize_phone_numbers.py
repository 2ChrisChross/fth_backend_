"""Rewrite stored PH mobile numbers to the canonical +639XXXXXXXXX form.

Dry run by default: prints how many rows would change. With --apply it
updates them, skipping any row whose canonical form already belongs to a
different user (reported by phone ID so staff can resolve it). Numbers that
are not recognisable PH mobiles are left untouched.

Lookups already match every spelling (shared/phones.py), so running this is
optional cleanup, not required for logins or verification to work.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from shared.models import PhoneNumber
from shared.phones import normalize_phone


class Command(BaseCommand):
    help = "Normalise stored PH mobile numbers to +639XXXXXXXXX (dry run by default)."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write changes.")

    def handle(self, *args, **options):
        changes, conflicts = [], []
        for phone in PhoneNumber.objects.exclude(mobile_number=None).only(
            "phone_id", "user_id", "mobile_number"
        ):
            canonical = normalize_phone(phone.mobile_number)
            if canonical == phone.mobile_number:
                continue
            taken = (
                PhoneNumber.objects.filter(mobile_number=canonical)
                .exclude(user_id=phone.user_id)
                .exists()
            )
            (conflicts if taken else changes).append((phone, canonical))

        self.stdout.write(
            f"{len(changes)} numbers to normalise, {len(conflicts)} conflicts."
        )
        for phone, _ in conflicts:
            self.stdout.write(
                f"  conflict: phone_id {phone.phone_id} (user {phone.user_id}) "
                "matches another user's number"
            )
        if not options["apply"]:
            self.stdout.write("Dry run: nothing changed. Re-run with --apply.")
            return
        with transaction.atomic():
            for phone, canonical in changes:
                PhoneNumber.objects.filter(pk=phone.pk).update(mobile_number=canonical)
        self.stdout.write(self.style.SUCCESS(f"Normalised {len(changes)} numbers."))
