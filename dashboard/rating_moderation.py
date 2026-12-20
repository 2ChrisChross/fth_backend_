"""Staff moderate Rating comments and decide Rating Reviews (capstone ticket
39; see GLOSSARY.md: Rating, Rating Review). One page, laid out like Strike
Reviews (dashboard/strike_reviews.py): comments waiting for approval, open
Rating Reviews, and the people whose average is low, which is information
only. Staff with ``businesses.moderate_ratings`` (in no group, granted
person by person) decide; ``businesses.rating_moderation`` does the work."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from businesses.models import Rating, RatingReview
from businesses.order_core import OrderFlowError
from businesses.rating_moderation import (
    LOW_AVERAGE,
    LOW_AVERAGE_FROM,
    PERMISSION,
    decide_comment,
    decide_review,
    low_averages,
    open_reviews,
    waiting_comments,
)
from shared.models import User

from .frame import staff_frame
from .people import people
from .permissions import dashboard_permission_required, has_dashboard_permission
from .strike_reviews import back_to

RATING_RELATED = ("rater", "rated")
REVIEW_RELATED = ("rating__rater", "rating__rated", "decided_by")


def decide(request):
    """Handle one decision form: a Rating Review's (``review_id``) or a
    comment's (``rating_id``)."""
    if request.POST.get("review_id"):
        review = decide_review(
            request.POST.get("review_id"),
            request.user,
            request.POST.get("action"),
            request.POST.get("note", ""),
            request=request,
        )
        order = f"Order #{review.rating.order_id}"
        return (
            f"Rating on {order} kept. The person who asked is told and reads your note."
            if review.decision == RatingReview.Decision.KEPT
            else f"Rating on {order}: {review.get_decision_display().lower()}. "
            "The person who asked is told."
        )
    rating = decide_comment(
        request.POST.get("rating_id"),
        request.user,
        request.POST.get("action"),
        request.POST.get("seen", ""),
        reason=request.POST.get("reason", ""),
        note=request.POST.get("note", ""),
        request=request,
    )
    if rating.comment_state == Rating.CommentState.APPROVED:
        return f"Comment on Order #{rating.order_id} approved: it is shown."
    return (
        f"Comment on Order #{rating.order_id} not shown. Its writer sees the "
        "reason and may rewrite it within the 7 days."
    )


@never_cache
@dashboard_permission_required(PERMISSION)
def rating_moderation(request):
    if request.method == "POST":
        try:
            done = decide(request)
        except (OrderFlowError, ValueError) as error:
            messages.error(request, getattr(error, "message", "Choose an item."))
        else:
            messages.success(request, done)
        target = back_to(request)
        return redirect(
            "dashboard_rating_moderation"
            if target == "dashboard_strike_reviews"
            else target
        )
    comments = list(waiting_comments().select_related(*RATING_RELATED)[:100])
    reviews = list(open_reviews().select_related(*REVIEW_RELATED))
    low = low_averages()
    low_users = User.objects.in_bulk([row["rated_id"] for row in low])
    for row in low:
        row["user"] = low_users.get(row["rated_id"])
    recent_comments = list(
        Rating.objects.filter(comment_decided_at__isnull=False)
        .exclude(comment_state=Rating.CommentState.PENDING)
        .select_related(*RATING_RELATED, "comment_decided_by")
        .order_by("-comment_decided_at", "-pk")[:30]
    )
    recent_reviews = list(
        RatingReview.objects.exclude(decision="")
        .select_related(*REVIEW_RELATED)
        .order_by("-decided_at", "-pk")[:30]
    )
    everyone = [
        user
        for rating in comments + recent_comments
        for user in (rating.rater, rating.rated)
    ]
    everyone += [
        user
        for review in reviews + recent_reviews
        for user in (review.rating.rater, review.rating.rated)
    ]
    everyone += [row["user"] for row in low]
    return render(
        request,
        "dashboard/rating_moderation.html",
        {
            "comments": comments,
            "reviews": reviews,
            "low": low,
            "low_average": LOW_AVERAGE,
            "low_average_from": LOW_AVERAGE_FROM,
            "recent_comments": recent_comments,
            "recent_reviews": recent_reviews,
            "reject_reasons": [
                choice
                for choice in Rating.RejectReason.choices
                if choice[0] != Rating.RejectReason.NONE
            ],
            "people": people(request.user, everyone),
            "can_open_orders": has_dashboard_permission(
                request.user, "businesses.manage_orders"
            ),
            "frame": staff_frame(request.user, "rating_moderation"),
            "section": "rating_moderation",
        },
    )
