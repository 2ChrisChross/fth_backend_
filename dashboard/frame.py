"""The Staff dashboard's menu on the shared page frame (UI refresh ticket 13).

Every Staff page passes ``staff_frame(request.user, "<menu key>")`` to its
template as ``frame``; ``dashboard/base.html`` extends the shared frame. The
menu shows only the pages the user's permissions open, grouped by job, with
the size of each queue (dashboard/attention.py) as a badge.
"""

from dataclasses import replace

from django.urls import reverse

from shared.fake_sms import fake_provider_on
from shared.look import Frame, MenuItem

from .attention import menu_counts, queues
from .permissions import has_dashboard_permission

RECORDS = ("farmers.view_farmer_applications", "farmers.manage_dashboard_records")

# Each Staff page: the permission that opens it (None: any Staff) and its
# menu item, whose ``href`` is the page's URL name until staff_frame()
# reverses it.
STAFF_MENU = (
    (
        None,
        MenuItem(
            key="home",
            label="Needs attention",
            icon="inbox",
            href="dashboard_home",
            group="",
            phone_tab=True,
        ),
    ),
    (
        "farmers.view_farmer_code_requests",
        MenuItem(
            key="code_requests",
            label="Code Requests",
            icon="badge-check",
            href="dashboard_verification_requests",
            group="Accounts",
            phone_tab=True,
        ),
    ),
    (
        RECORDS,
        MenuItem(
            key="farmers",
            label="Farmers",
            icon="sprout",
            href="farmers:dashboard",
            group="Accounts",
            phone_tab=False,
        ),
    ),
    (
        "farmers.register_farmers",
        MenuItem(
            key="register_farmer",
            label="Register a Farmer",
            icon="user",
            href="dashboard_register_farmer",
            group="Accounts",
            phone_tab=False,
        ),
    ),
    (
        "api.test_sms",
        MenuItem(
            key="sms_tester",
            label="SMS tester",
            icon="phone",
            href="dashboard_sms_tester",
            group="Accounts",
            phone_tab=False,
        ),
    ),
    (
        "farmers.manage_dashboard_records",
        MenuItem(
            key="businesses",
            label="Buyers",
            icon="store",
            href="businesses:dashboard",
            group="Accounts",
            phone_tab=False,
        ),
    ),
    (
        "farmers.manage_dashboard_records",
        MenuItem(
            key="movers",
            label="Movers",
            icon="truck",
            href="movers:dashboard",
            group="Accounts",
            phone_tab=False,
        ),
    ),
    (
        "businesses.review_strikes",
        MenuItem(
            key="strike_reviews",
            label="Strike Reviews",
            icon="history",
            href="dashboard_strike_reviews",
            group="Accounts",
            phone_tab=False,
        ),
    ),
    (
        "businesses.moderate_ratings",
        MenuItem(
            key="rating_moderation",
            label="Ratings",
            icon="message-circle",
            href="dashboard_rating_moderation",
            group="Accounts",
            phone_tab=False,
        ),
    ),
    (
        "businesses.manage_orders",
        MenuItem(
            key="marketplace_orders",
            label="Orders",
            icon="package",
            href="dashboard_marketplace_orders",
            group="Orders",
            phone_tab=True,
        ),
    ),
    (
        "farmers.manage_crop_aliases",
        MenuItem(
            key="crop_names",
            label="Crop names",
            icon="sprout",
            href="dashboard_crop_names",
            group="Orders",
            phone_tab=False,
        ),
    ),
    (
        "logistics.manage_weight_thresholds",
        MenuItem(
            key="weight_thresholds",
            label="Weight thresholds",
            icon="truck",
            href="dashboard_weight_thresholds",
            group="Orders",
            phone_tab=False,
        ),
    ),
    (
        "farmers.view_marketplace_monitoring",
        MenuItem(
            key="monitoring_consolidation",
            label="Consolidation",
            icon="truck",
            href="dashboard_consolidation",
            group="Orders",
            phone_tab=False,
        ),
    ),
    (
        "payments.manage_payouts",
        MenuItem(
            key="payouts",
            label="Payouts",
            icon="wallet",
            href="dashboard_payouts",
            group="Money",
            phone_tab=True,
        ),
    ),
    (
        "api.review_payout_number_changes",
        MenuItem(
            key="payout_numbers",
            label="Payout numbers",
            icon="phone",
            href="dashboard_payout_numbers",
            group="Money",
            phone_tab=False,
        ),
    ),
    (
        "businesses.manage_rate_card",
        MenuItem(
            key="rate_card",
            label="Rate Card",
            icon="scale",
            href="dashboard_rate_card",
            group="Money",
            phone_tab=False,
        ),
    ),
    (
        "farmers.view_marketplace_monitoring",
        MenuItem(
            key="monitoring_listings",
            label="Listings",
            icon="package",
            href="dashboard_listings",
            group="Produce",
            phone_tab=False,
        ),
    ),
    (
        "farmers.manage_crop_types",
        MenuItem(
            key="crop_types",
            label="Crop types",
            icon="leaf",
            href="dashboard_crop_types",
            group="Produce",
            phone_tab=False,
        ),
    ),
    (
        "farmers.manage_reference_prices",
        MenuItem(
            key="reference_prices",
            label="Reference Prices",
            icon="receipt",
            href="dashboard_reference_prices",
            group="Produce",
            phone_tab=False,
        ),
    ),
    (
        "farmers.view_dashboard_reports",
        MenuItem(
            key="reports",
            label="Reports",
            icon="chart-column",
            href="dashboard_reports",
            group="Reports",
            phone_tab=False,
        ),
    ),
    (
        "farmers.view_dashboard_reports",
        MenuItem(
            key="message_reports",
            label="Message reports",
            icon="flag",
            href="dashboard_message_reports",
            group="Reports",
            phone_tab=False,
        ),
    ),
    (
        "farmers.view_dashboard_audit_logs",
        MenuItem(
            key="audit_logs",
            label="Audit log",
            icon="scroll-text",
            href="dashboard_audit_logs",
            group="Reports",
            phone_tab=False,
        ),
    ),
)


def shown(item):
    """The SMS tester exists only while the fake provider is on (ticket 29)."""
    return item.key != "sms_tester" or fake_provider_on()


def staff_frame(user, active="", found=None):
    """The Staff frame for ``user`` with ``active`` as the current page.

    ``found`` is the user's queues when the caller has counted them already.
    """
    if found is None:
        found = queues(user)
    counts = menu_counts(found)
    items = [
        replace(item, href=reverse(item.href), count=counts.get(item.key))
        for permission, item in STAFF_MENU
        if (permission is None or has_dashboard_permission(user, permission))
        and shown(item)
    ]
    return Frame("staff", "Staff", items, active=active)
