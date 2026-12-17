"""The queues Staff work through (UI refresh ticket 13).

Each queue counts what its own page lists, so the "Needs attention" home and
the menu badges always agree with the page a count links to. A queue is only
counted for Staff whose permissions open its page.
"""

from dataclasses import dataclass

from django.contrib.admin.views.decorators import staff_member_required
from django.db import DatabaseError
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache

from farmers.models import FarmerCodeRequest
from payments.models import Payment, Payout
from shared.models import AccountCodeRequest, PayoutNumberChange

from .permissions import has_dashboard_permission


@dataclass(frozen=True)
class Queue:
    """One queue: ``count`` items wait at ``url``; ``menu`` is the menu item
    whose badge includes it."""

    key: str
    label: str
    hint: str
    icon: str
    count: int
    url: str
    menu: str


def _open_problems():
    # Imported here: marketplace_orders draws the Staff frame, which counts
    # these queues.
    from .marketplace_orders import open_problems

    return open_problems().count()


def _flagged_payments():
    return Payment.objects.filter(needs_attention=True).count()


def _failed_payouts():
    # The Payouts page's "Needs attention" table.
    return Payout.objects.filter(
        status__in=(Payout.Status.FAILED, Payout.Status.NO_NUMBER)
    ).count()


def _waiting_code_requests():
    # What the Code Requests page lists with status "Pending review".
    return (
        FarmerCodeRequest.objects.filter(
            status=FarmerCodeRequest.Status.PENDING_REVIEW
        ).count()
        + AccountCodeRequest.objects.filter(
            status=AccountCodeRequest.Status.PENDING_REVIEW
        ).count()
    )


def _waiting_payout_numbers():
    return PayoutNumberChange.objects.filter(
        status=PayoutNumberChange.Status.PENDING
    ).count()


# key, label, hint, icon, permission, counter, url name, anchor or query, menu item
QUEUES = (
    (
        "problems",
        "Open problems",
        "Buyers reported short, damaged or wrong produce. Settle or cancel.",
        "triangle-alert",
        "businesses.manage_orders",
        _open_problems,
        "dashboard_marketplace_orders",
        "#problems",
        "marketplace_orders",
    ),
    (
        "flagged_payments",
        "Flagged Payments",
        "Money cleared on a closed Order. Sort it out by hand.",
        "flag",
        "businesses.manage_orders",
        _flagged_payments,
        "dashboard_marketplace_orders",
        "#flagged-payments",
        "marketplace_orders",
    ),
    (
        "failed_payouts",
        "Failed Payouts",
        "Payouts that failed, or wait for a Payout number.",
        "wallet",
        "payments.manage_payouts",
        _failed_payouts,
        "dashboard_payouts",
        "#needs-attention",
        "payouts",
    ),
    (
        "code_requests",
        "Waiting Code Requests",
        "Accounts waiting for Staff to review their documents.",
        "badge-check",
        "farmers.view_farmer_code_requests",
        _waiting_code_requests,
        "dashboard_verification_requests",
        "?status=pending_review",
        "code_requests",
    ),
    (
        "payout_numbers",
        "Payout number changes",
        "Call the Account before approving a new number.",
        "phone",
        "api.review_payout_number_changes",
        _waiting_payout_numbers,
        "dashboard_payout_numbers",
        "",
        "payout_numbers",
    ),
)


def _count(counter):
    try:
        return counter()
    except DatabaseError:
        return 0


def queues(user):
    """The queues ``user`` may work on, each with how many items wait."""
    return [
        Queue(key, label, hint, icon, _count(counter), reverse(url) + suffix, menu)
        for key, label, hint, icon, permission, counter, url, suffix, menu in QUEUES
        if has_dashboard_permission(user, permission)
    ]


def menu_counts(found):
    """Badge counts per menu item: each item adds up its queues; the home
    adds up all of them."""
    counts = {"home": 0}
    for queue in found:
        counts[queue.menu] = counts.get(queue.menu, 0) + queue.count
        counts["home"] += queue.count
    return counts


@never_cache
@staff_member_required(login_url="dashboard_login")
def needs_attention(request):
    from .frame import staff_frame

    found = queues(request.user)
    return render(
        request,
        "dashboard/needs_attention.html",
        {
            "queues": found,
            "waiting": sum(queue.count for queue in found),
            "frame": staff_frame(request.user, "home", found),
            "section": "home",
        },
    )
