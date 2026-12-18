"""Staff decide Buyers' Strike Reviews (UI refresh ticket 20; see
GLOSSARY.md: Strike Review). Open reviews wait here and on the Buyer's own
page; Staff with ``businesses.review_strikes`` remove the Strike or keep it
with a reply. ``businesses.strike_review`` does the work."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache

from businesses.models import BulkBuyer, StrikeReview
from businesses.order_core import OrderFlowError
from businesses.strike_review import decide_review, open_reviews

from .frame import staff_frame
from .people import people
from .permissions import dashboard_permission_required

PERMISSION = "businesses.review_strikes"
REVIEW_RELATED = ("strike__buyer", "strike__recorded_by", "decided_by")


def with_businesses(reviews):
    """Set ``business`` (the Buyer's BulkBuyer, or None) on each review."""
    buyer_ids = {review.strike.buyer_id for review in reviews}
    businesses = {}
    for business in BulkBuyer.objects.filter(
        user_id__in=buyer_ids, date_time_deleted__isnull=True
    ).order_by("-business_id"):
        businesses[business.user_id] = business
    for review in reviews:
        review.business = businesses.get(review.strike.buyer_id)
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
            order = f"Order #{review.strike.order_id}"
            messages.success(
                request,
                f"Strike on {order} removed: it no longer counts against the "
                "Buyer. The Buyer is told."
                if review.strike.removed_at
                else f"Strike on {order} kept. The Buyer is told and reads your reply.",
            )
        return redirect(back_to(request))
    waiting = with_businesses(list(open_reviews().select_related(*REVIEW_RELATED)))
    recent = with_businesses(
        list(
            StrikeReview.objects.exclude(decision="")
            .select_related(*REVIEW_RELATED)
            .order_by("-decided_at", "-pk")[:30]
        )
    )
    return render(
        request,
        "dashboard/strike_reviews.html",
        {
            "waiting": waiting,
            "recent": recent,
            "people": people(
                request.user,
                [review.strike.buyer for review in waiting + recent],
            ),
            "frame": staff_frame(request.user, "strike_reviews"),
            "section": "strike_reviews",
        },
    )
