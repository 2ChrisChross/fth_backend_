"""Delete private documents of buyer/movers applicants rejected long ago.

For each account whose latest review request was rejected more than --days
ago (and that is not verified), delete its R2 registration documents, clear
the stored keys and audit DOCUMENT_PURGED. Documents uploaded before a later
approval are kept. Also deletes the R2 objects of documents replaced through
v2/reapply/.

Run daily (run_daily_maintenance does). Farmers use purge_rejected_documents.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from farmers import r2
from shared.account_documents import document_set_for
from shared.audit import log_staff_audit_change
from shared.models import AccountCodeRequest, AuditLog, ElectronicDocument, User

KINDS = ("businesses", "movers")
# Scheduled jobs written before ticket 06 may still pass the old kind.
LEGACY_KINDS = {"logistics": "movers"}


class Command(BaseCommand):
    help = "Purge buyer and movers documents after N days of rejection."
    fixed_kind = None

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=90)
        parser.add_argument("--dry-run", action="store_true")
        if self.fixed_kind is None:
            parser.add_argument(
                "--kind", choices=KINDS + tuple(LEGACY_KINDS) + ("all",), default="all"
            )

    def handle(self, *args, **options):
        days = options["days"]
        if days < 1:
            raise CommandError("--days must be at least 1.")
        kind_option = self.fixed_kind or options.get("kind", "all")
        kind_option = LEGACY_KINDS.get(kind_option, kind_option)
        kinds = KINDS if kind_option == "all" else (kind_option,)
        cutoff = timezone.now() - timedelta(days=days)
        deleted = failed = 0
        for kind in kinds:
            kind_deleted, kind_failed = self.purge_kind(
                document_set_for(kind), cutoff, days, options["dry_run"]
            )
            deleted += kind_deleted
            failed += kind_failed
        self.stdout.write(f"Deleted {deleted} document(s); {failed} failed.")
        if failed:
            raise CommandError("Some account documents could not be deleted.")

    def purge_kind(self, document_set, cutoff, days, dry_run):
        kind = document_set.kind
        user_ids = list(
            AccountCodeRequest.objects.filter(
                kind=kind,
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
                    AccountCodeRequest.objects.filter(user=user, kind=kind)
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
                    doc_title__in=document_set.types,
                    storage_key__startswith=document_set.storage_prefix(user.pk),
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
                    if dry_run:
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
            action_type=document_set.replaced_action,
        ).values_list("target_id", flat=True)
        obsolete = ElectronicDocument.objects.filter(
            pk__in=replaced_ids,
            storage_key__startswith=f"{document_set.folder}/",
            date_time_deleted__isnull=False,
        )
        for document in obsolete:
            if dry_run:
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
        return deleted, failed
