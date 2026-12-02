from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from farmers import r2
from shared.audit import _log_audit_change
from shared.models import ElectronicDocument, User

REJECTED = 2


class Command(BaseCommand):
    help = (
        "Delete stored files of registrations that have been rejected for "
        "more than the retention period. Run daily."
    )

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=90)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        days = options["days"]
        if days < 1:
            raise CommandError("--days must be at least 1.")
        now = timezone.now()
        # The rejection time is not recorded elsewhere, so the clock starts when
        # a rejected account is first seen by this command.
        User.objects.filter(
            is_verified=REJECTED, verification_rejected_at__isnull=True
        ).update(verification_rejected_at=now)
        User.objects.exclude(is_verified=REJECTED).filter(
            verification_rejected_at__isnull=False
        ).update(verification_rejected_at=None)

        documents = ElectronicDocument.objects.filter(
            user__is_verified=REJECTED,
            user__verification_rejected_at__lte=now - timedelta(days=days),
            storage_key__isnull=False,
            date_time_deleted__isnull=True,
        ).select_related("user")
        deleted = failed = 0
        for document in documents:
            if options["dry_run"]:
                self.stdout.write(f"Would delete document {document.doc_id}")
                continue
            try:
                r2.delete_object(document.storage_key)
            except Exception as exc:
                failed += 1
                self.stderr.write(f"Document {document.doc_id} failed: {exc}")
                continue
            document.storage_key = None
            document.date_time_deleted = now
            document.save(update_fields=["storage_key", "date_time_deleted"])
            _log_audit_change(
                user=document.user,
                action_type="DOCUMENT_PURGED",
                target_table="ELECTRONIC_DOCUMENTS",
                target_id=document.doc_id,
                new_values={"reason": f"Rejected registration older than {days} days"},
            )
            deleted += 1
        self.stdout.write(f"Deleted {deleted} document(s); {failed} failed.")
        if failed:
            raise CommandError("Some documents could not be deleted.")
