"""Kept for existing schedules: same as purge_rejected_account_documents
--kind businesses."""

from .purge_rejected_account_documents import Command as AccountCommand


class Command(AccountCommand):
    help = "Purge private buyer documents after 90 days of rejection. Run daily."
    fixed_kind = "businesses"
