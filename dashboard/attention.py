"""The queues Staff work through (UI refresh ticket 13).

Each queue counts what its own page lists, so the "Needs attention" home and
the menu badges always agree with the page a count links to. A queue is only
counted for Staff whose permissions open its page.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace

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
    whose badge includes it.

    ``QUEUES`` defines each one with ``permission`` (who may work on it),
    ``counter`` (counts its items) and ``url`` as a URL name plus ``anchor``;
    ``queues(user)`` gives the counted copies, with ``url`` a path.
    """

    key: str
    label: str
    hint: str
    icon: str
    url: str
    menu: str
    permission: str = ""
    counter: Callable[[], int] | None = field(default=None, compare=False, repr=False)
    anchor: str = ""
    count: int = 0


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


def _open_strike_reviews():
    from businesses.strikes import open_reviews

    return open_reviews().count()


def _waiting_rating_comments():
    from businesses.rating_moderation import waiting_comments

    return waiting_comments().count()


def _open_rating_reviews():
    from businesses.rating_moderation import open_reviews

    return open_reviews().count()


def _low_averages():
    from businesses.rating_moderation import low_averages

    return len(low_averages())


def _waiting_payout_numbers():
    return PayoutNumberChange.objects.filter(
        status=PayoutNumberChange.Status.PENDING
    ).count()


QUEUES = (
    Queue(
        key="problems",
        label="Open problems",
        hint="Buyers reported short, damaged or wrong produce. Settle or cancel.",
        icon="triangle-alert",
        permission="businesses.manage_orders",
        counter=_open_problems,
        url="dashboard_marketplace_orders",
        anchor="#problems",
        menu="marketplace_orders",
    ),
    Queue(
        key="flagged_payments",
        label="Flagged Payments",
        hint="Money cleared on a closed Order. Sort it out by hand.",
        icon="flag",
        permission="businesses.manage_orders",
        counter=_flagged_payments,
        url="dashboard_marketplace_orders",
        anchor="#flagged-payments",
        menu="marketplace_orders",
    ),
    Queue(
        key="failed_payouts",
        label="Failed Payouts",
        hint="Payouts that failed, or wait for a Payout number.",
        icon="wallet",
        permission="payments.manage_payouts",
        counter=_failed_payouts,
        url="dashboard_payouts",
        anchor="#needs-attention",
        menu="payouts",
    ),
    Queue(
        key="code_requests",
        label="Waiting Code Requests",
        hint="Accounts waiting for Staff to review their documents.",
        icon="badge-check",
        permission="farmers.view_farmer_code_requests",
        counter=_waiting_code_requests,
        url="dashboard_verification_requests",
        anchor="?status=pending_review",
        menu="code_requests",
    ),
    Queue(
        key="payout_numbers",
        label="Payout number changes",
        hint="Call the Account before approving a new number.",
        icon="phone",
        permission="api.review_payout_number_changes",
        counter=_waiting_payout_numbers,
        url="dashboard_payout_numbers",
        menu="payout_numbers",
    ),
    Queue(
        key="strike_reviews",
        label="Strike Reviews",
        hint=(
            "Buyers and Movers ask Staff to look again at a Strike. Remove it or "
            "keep it."
        ),
        icon="history",
        permission="businesses.review_strikes",
        counter=_open_strike_reviews,
        url="dashboard_strike_reviews",
        menu="strike_reviews",
    ),
    # Capstone ticket 39: Rating comments and Rating Reviews.
    Queue(
        key="rating_comments",
        label="Rating comments",
        hint="Comments wait for Staff before anyone but their writer sees them.",
        icon="message-circle",
        permission="businesses.moderate_ratings",
        counter=_waiting_rating_comments,
        url="dashboard_rating_moderation",
        anchor="#comments",
        menu="rating_moderation",
    ),
    Queue(
        key="rating_reviews",
        label="Rating Reviews",
        hint="People ask Staff to look again at a Rating. Remove or keep it.",
        icon="history",
        permission="businesses.moderate_ratings",
        counter=_open_rating_reviews,
        url="dashboard_rating_moderation",
        anchor="#reviews",
        menu="rating_moderation",
    ),
    Queue(
        key="low_averages",
        label="Low averages",
        hint="Average below 2.5 across 5 or more Ratings. Information only.",
        icon="chart-column",
        permission="businesses.moderate_ratings",
        counter=_low_averages,
        url="dashboard_rating_moderation",
        anchor="#low-averages",
        menu="rating_moderation",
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
        replace(
            queue, count=_count(queue.counter), url=reverse(queue.url) + queue.anchor
        )
        for queue in QUEUES
        if has_dashboard_permission(user, queue.permission)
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
    frame = staff_frame(request.user, "home", found)
    return render(
        request,
        "dashboard/needs_attention.html",
        {
            "queues": found,
            "waiting": sum(queue.count for queue in found),
            "frame": frame,
            "section": "home",
            # Deny by default (ops-safety ticket 02): Staff with no group open
            # no page but this one, which tells them to ask an administrator.
            "no_permissions": all(item.key == "home" for item in frame.items),
        },
    )
