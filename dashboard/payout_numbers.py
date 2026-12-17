"""Staff review of Payout number changes (ticket 18)."""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from shared.models import PayoutNumberChange
from shared.payout_numbers import ReviewError, review_payout_number_change

from .frame import staff_frame
from .people import display_name, people
from .permissions import dashboard_permission_required

PERMISSION = "api.review_payout_number_changes"


@never_cache
@dashboard_permission_required(PERMISSION)
def payout_numbers(request):
    if request.method == "POST":
        try:
            change = review_payout_number_change(
                request.POST.get("change_id"),
                request.user,
                request.POST.get("action"),
                request.POST.get("reason", ""),
                request=request,
            )
        except (ReviewError, ValueError) as error:
            messages.error(request, str(error) or "Choose a change to review.")
        except Http404:
            messages.error(request, "That change no longer exists.")
        else:
            outcome = change.get_status_display().lower()
            messages.success(
                request,
                f"Payout number change for {display_name(change.user)} {outcome}.",
            )
        return redirect("dashboard_payout_numbers")
    changes = PayoutNumberChange.objects.select_related("user", "reviewed_by")
    pending = list(
        changes.filter(status=PayoutNumberChange.Status.PENDING).order_by(
            "requested_at"
        )
    )
    recent = list(
        changes.exclude(status=PayoutNumberChange.Status.PENDING).order_by(
            "-requested_at"
        )[:50]
    )
    found = people(request.user, [change.user for change in pending + recent])
    for change in pending:
        change.person = found[change.user_id]
    return render(
        request,
        "dashboard/payout_numbers.html",
        {
            "pending": pending,
            "recent": recent,
            "people": found,
            "frame": staff_frame(request.user, "payout_numbers"),
            "section": "payout_numbers",
        },
    )
