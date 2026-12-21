"""Staff decide Buyers' and Movers' Strike Reviews (UI refresh ticket 20,
Movers since architecture ticket 07; see GLOSSARY.md: Strike Review). Open
reviews wait here and on the Buyer's or Mover's own page; Staff with
``businesses.review_strikes`` remove the Strike or keep it with a reply. The
Strike module, ``businesses.strikes``, does the work."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache

from businesses.models import BulkBuyer
from businesses.order_core import OrderFlowError
from businesses.strikes import (
    REVIEW_RELATED,
    decide_review,
    decided_reviews,
    open_reviews,
    strike_name,
)

from .frame import staff_frame
from .people import people
from .permissions import dashboard_permission_required

PERMISSION = "businesses.review_strikes"


def with_people(reviews):
    """Set on each review ``account`` (the Buyer, or the Mover's Mover
    Manager), ``mover`` (or None) and ``business`` (the Buyer's BulkBuyer,
    or None)."""
    buyer_ids = {review.strike.buyer_id for review in reviews if review.strike_id}
    businesses = {}
    for business in BulkBuyer.objects.filter(
        user_id__in=buyer_ids, date_time_deleted__isnull=True
    ).order_by("-business_id"):
        businesses[business.user_id] = business
    for review in reviews:
        if review.strike_id:
            review.account = review.strike.buyer
            review.mover = None
            review.business = businesses.get(review.strike.buyer_id)
        else:
            review.mover = review.mover_strike.mover
            review.account = review.mover.user
            review.business = None
    return reviews


def back_to(request):
    """Where to go after deciding: the page the form was on, if it is ours."""
    target = request.POST.get("next", "")
    if target.startswith("/dashboard/") and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}
    ):
        return target
    return "dashboard_strike_reviews"


@never_cache
@dashboard_permission_required(PERMISSION)
def strike_reviews(request):
    if request.method == "POST":
        try:
            review = decide_review(
                request.POST.get("review_id"),
                request.user,
                request.POST.get("action"),
                request.POST.get("reply", ""),
                request=request,
            )
        except (OrderFlowError, ValueError) as error:
            messages.error(request, getattr(error, "message", "Choose a review."))
        else:
            strike, who = review.struck, review.party_label
            name = strike_name(strike)
            messages.success(
                request,
                f"{name} removed: it no longer counts against the {who}. The "
                f"{who} is told."
                if strike.removed_at
                else f"{name} kept. The {who} is told and reads your reply.",
            )
        return redirect(back_to(request))
    waiting = with_people(list(open_reviews().select_related(*REVIEW_RELATED)))
    recent = with_people(list(decided_reviews()))
    return render(
        request,
        "dashboard/strike_reviews.html",
        {
            "waiting": waiting,
            "recent": recent,
            "people": people(
                request.user, [review.account for review in waiting + recent]
            ),
            "frame": staff_frame(request.user, "strike_reviews"),
            "section": "strike_reviews",
        },
    )
