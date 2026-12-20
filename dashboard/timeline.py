"""An Account's timeline (capstone ticket 47; the MoJ Timeline pattern): the
Account's audit history, newest first, each entry saying what happened, who
did it and when. The Account and Code Request pages draw it with
``{% load staff_timeline %}{% account_timeline user %}``, only for Staff who
may read the audit log."""

from shared.models import AuditLog

from .audit_entries import describe
from .permissions import has_dashboard_permission
from .services import audit_log_reason, full_name

AUDIT_READERS = "farmers.view_dashboard_audit_logs"
LATEST = 50


def account_timeline(viewer, user):
    """{"entries": [...], "more": bool} for this Account, or None when the
    viewer may not read the audit log (or there is no Account)."""
    if user is None or not has_dashboard_permission(viewer, AUDIT_READERS):
        return None
    logs = list(
        AuditLog.objects.filter(user=user)
        .select_related("user", "staff_user")
        .order_by("-created_at", "-log_id")[: LATEST + 1]
    )
    entries = describe(logs[:LATEST], full_name)
    for entry in entries:
        log = entry["entity"]
        entry["reason"] = audit_log_reason(log)
        # "About Ana Dela Cruz" says nothing on Ana's own page.
        if log.target_table == "USERS" and log.target_id == user.pk:
            entry["target"] = ""
    return {"entries": entries, "more": len(logs) > LATEST}
