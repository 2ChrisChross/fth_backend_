"""The Staff dashboard's menu on the shared page frame (UI refresh ticket 13).

Every Staff page passes ``staff_frame(request.user, "<menu key>")`` to its
template as ``frame``; ``dashboard/base.html`` extends the shared frame. The
menu shows only the pages the user's permissions open, grouped by job, with
the size of each queue (dashboard/attention.py) as a badge.
"""

from django.urls import reverse

from shared.look import Frame, MenuItem

from .attention import menu_counts, queues
from .permissions import has_dashboard_permission

RECORDS = ("farmers.view_farmer_applications", "farmers.manage_dashboard_records")

# key, label, icon, URL name, group, permission (None: any Staff), phone tab
STAFF_MENU = (
    ("home", "Needs attention", "inbox", "dashboard_home", "", None, True),
    (
        "code_requests",
        "Code Requests",
        "badge-check",
        "dashboard_verification_requests",
        "Accounts",
        "farmers.view_farmer_code_requests",
        True,
    ),
    ("farmers", "Farmers", "sprout", "farmers:dashboard", "Accounts", RECORDS, False),
    (
        "businesses",
        "Buyers",
        "store",
        "businesses:dashboard",
        "Accounts",
        "farmers.manage_dashboard_records",
        False,
    ),
    (
        "movers",
        "Movers",
        "truck",
        "movers:dashboard",
        "Accounts",
        "farmers.manage_dashboard_records",
        False,
    ),
    (
        "marketplace_orders",
        "Orders",
        "package",
        "dashboard_marketplace_orders",
        "Orders",
        "businesses.manage_orders",
        True,
    ),
    (
        "payouts",
        "Payouts",
        "wallet",
        "dashboard_payouts",
        "Money",
        "payments.manage_payouts",
        True,
    ),
    (
        "payout_numbers",
        "Payout numbers",
        "phone",
        "dashboard_payout_numbers",
        "Money",
        "api.review_payout_number_changes",
        False,
    ),
    (
        "rate_card",
        "Rate Card",
        "scale",
        "dashboard_rate_card",
        "Money",
        "businesses.manage_rate_card",
        False,
    ),
    (
        "reports",
        "Reports",
        "chart-column",
        "dashboard_reports",
        "Reports",
        "farmers.view_dashboard_reports",
        False,
    ),
    (
        "message_reports",
        "Message reports",
        "flag",
        "dashboard_message_reports",
        "Reports",
        "farmers.view_dashboard_reports",
        False,
    ),
    (
        "audit_logs",
        "Audit log",
        "scroll-text",
        "dashboard_audit_logs",
        "Reports",
        "farmers.view_dashboard_audit_logs",
        False,
    ),
)


def staff_frame(user, active="", found=None):
    """The Staff frame for ``user`` with ``active`` as the current page.

    ``found`` is the user's queues when the caller has counted them already.
    """
    if found is None:
        found = queues(user)
    counts = menu_counts(found)
    items = [
        MenuItem(
            key,
            label,
            icon,
            href=reverse(url),
            group=group,
            phone_tab=phone_tab,
            count=counts.get(key),
        )
        for key, label, icon, url, group, permission, phone_tab in STAFF_MENU
        if permission is None or has_dashboard_permission(user, permission)
    ]
    return Frame("staff", "Staff", items, active=active)
