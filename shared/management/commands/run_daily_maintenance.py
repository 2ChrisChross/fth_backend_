"""One entry point for scheduled housekeeping (a single daily cron job).

Runs, in order, and reports every step even if an earlier one fails:

1. purge_rejected_documents          (farmer documents, rejected > --days ago)
2. purge_rejected_account_documents  (buyer and movers documents)
3. delete expired rows from FARMER_REVOKED_REFRESH_TOKENS
4. wipe the encrypted copies of expired Verification Codes (ticket 45)

Exits with an error if any step failed, so the scheduler can alert. Each
failure is logged with its traceback (to stderr, see LOGGING in settings).
"""

import logging

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from dashboard.issued_codes import expired_code_copies
from farmers.models import FarmerRevokedRefreshToken

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Run daily housekeeping: document retention and token cleanup."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=90)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        failures = []
        for name in ("purge_rejected_documents", "purge_rejected_account_documents"):
            self.stdout.write(f"Running {name}...")
            try:
                call_command(
                    name,
                    days=options["days"],
                    dry_run=options["dry_run"],
                    stdout=self.stdout,
                    stderr=self.stderr,
                )
            except Exception as exc:  # keep going; report at the end
                logger.exception("Daily maintenance step %s failed", name)
                failures.append(f"{name}: {exc}")
                self.stderr.write(f"{name} failed: {exc}")

        expired = FarmerRevokedRefreshToken.objects.filter(
            expires_at__lt=timezone.now()
        )
        if options["dry_run"]:
            self.stdout.write(f"Would delete {expired.count()} expired revoked tokens.")
        else:
            deleted, _ = expired.delete()
            self.stdout.write(f"Deleted {deleted} expired revoked tokens.")

        # Expired codes are never shown again (dashboard/issued_codes.py);
        # this removes their copies at rest.
        if options["dry_run"]:
            self.stdout.write(
                f"Would wipe {expired_code_copies().count()} expired "
                "Verification Code copies."
            )
        else:
            wiped = expired_code_copies().update(verification_code_copy=None)
            self.stdout.write(f"Wiped {wiped} expired Verification Code copies.")

        if failures:
            raise CommandError("; ".join(failures))
        self.stdout.write(self.style.SUCCESS("Daily maintenance finished."))
