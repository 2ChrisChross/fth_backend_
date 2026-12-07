from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from businesses.registration_v2 import DOCUMENT_TYPES
from farmers import r2
from shared.audit import log_staff_audit_change
from shared.models import AccountCodeRequest, AuditLog, ElectronicDocument, User


class Command(BaseCommand):
    help = "Purge private buyer documents after 90 days of rejection. Run daily."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=90)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        days = options["days"]
        if days < 1:
            raise CommandError("--days must be at least 1.")
        cutoff = timezone.now() - timedelta(days=days)
        user_ids = list(
            AccountCodeRequest.objects.filter(
                kind="businesses",
                status=AccountCodeRequest.Status.REJECTED,
                reviewed_at__lte=cutoff,
            )
            .values_list("user_id", flat=True)
            .distinct()
        )
        failed = deleted = 0
        for user_id in user_ids:
            with transaction.atomic():
                user = User.objects.select_for_update().get(pk=user_id)
                latest = (
                    AccountCodeRequest.objects.filter(user=user, kind="businesses")
                    .order_by("-requested_at", "-request_id")
                    .first()
                )
                if (
                    user.is_verified == 1
                    or latest is None
                    or latest.status != AccountCodeRequest.Status.REJECTED
                    or latest.reviewed_at is None
                    or latest.reviewed_at > cutoff
                ):
                    continue
                documents = ElectronicDocument.objects.filter(
                    user=user,
                    doc_title__in=DOCUMENT_TYPES,
                    storage_key__startswith=f"businesses/{user.pk}/documents/",
                    date_time_deleted__isnull=True,
                )
                for document in documents:
                    if document.date_time_uploaded is None:
                        self.stderr.write(
                            f"Document {document.pk} has no upload date; skipping."
                        )
                        failed += 1
                        continue
                    approved = AuditLog.objects.filter(
                        user=user,
                        target_table="ACCOUNT_CODE_REQUESTS",
                        action_type="CODE_REQUEST_APPROVED",
                        created_at__gte=document.date_time_uploaded,
                    ).exists()
                    if approved:
                        continue
                    if options["dry_run"]:
                        self.stdout.write(f"Would delete document {document.pk}")
                        continue
                    try:
                        r2.delete_object(document.storage_key)
                    except Exception as exc:
                        failed += 1
                        self.stderr.write(f"Document {document.pk} failed: {exc}")
                        continue
                    document.storage_key = None
                    document.date_time_deleted = timezone.now()
                    document.save(update_fields=["storage_key", "date_time_deleted"])
                    log_staff_audit_change(
                        staff_user=None,
                        user=user,
                        action_type="DOCUMENT_PURGED",
                        target_table="ELECTRONIC_DOCUMENTS",
                        target_id=document.pk,
                        new_values={"reason": f"Rejected for at least {days} days"},
                    )
                    deleted += 1
        replaced_ids = AuditLog.objects.filter(
            target_table="ELECTRONIC_DOCUMENTS",
            action_type="BUYER_DOCUMENT_REPLACED",
        ).values_list("target_id", flat=True)
        obsolete = ElectronicDocument.objects.filter(
            pk__in=replaced_ids,
            storage_key__startswith="businesses/",
            date_time_deleted__isnull=False,
        )
        for document in obsolete:
            if options["dry_run"]:
                self.stdout.write(f"Would delete replaced document {document.pk}")
                continue
            try:
                r2.delete_object(document.storage_key)
            except Exception as exc:
                failed += 1
                self.stderr.write(f"Document {document.pk} failed: {exc}")
                continue
            document.storage_key = None
            document.save(update_fields=["storage_key"])
            deleted += 1
        self.stdout.write(f"Deleted {deleted} document(s); {failed} failed.")
        if failed:
            raise CommandError("Some buyer documents could not be deleted.")
