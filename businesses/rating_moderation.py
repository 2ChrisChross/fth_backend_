"""Staff moderate Rating comments and Rating Reviews (capstone ticket 39; see
GLOSSARY.md: Rating, Rating Review). Ratings themselves are
``businesses.ratings`` (ticket 37).

**Comments.** Every comment waits (``pending``) until Staff with
``businesses.moderate_ratings`` decide it; the stars count as soon as the
Rating is revealed. Staff **approve** it, and it is shown to the person
rated and beside the average, or **reject** it with a reason
(``Rating.RejectReason``). Its writer then sees "Not shown" and the reason
and, until the Rating's 7 days end, may rewrite it, and it waits again. The
person rated never sees a rejected comment. Staff decide only the comment
they read: the form carries its ``comment_changed_at`` and a comment changed
meanwhile is refused.

**Rating Reviews.** The person rated may ask once per revealed Rating, with
a reason. Staff remove its stars (they stop counting in every average; Staff
still see them), its comment (state ``removed``) or both, or keep it with a
note. The person who asked is told and sees the outcome.

Every approval, rejection and Rating Review decision is audited. Nothing
here makes a Strike or blocks anyone: a Rating stays an opinion.

This module imports nothing from ``businesses.ratings``, which reads the
moderation state through ``writer_extra`` and ``received_extra``.
"""

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Avg, Count
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from shared.audit import log_staff_audit_change
from shared.notifications import Kind, notify

from .models import Rating, RatingReview
from .order_core import OrderFlowError

CommentState = Rating.CommentState
RejectReason = Rating.RejectReason
Decision = RatingReview.Decision

MANILA = ZoneInfo("Asia/Manila")

# The owner may change these; keep them here only.
PERMISSION = "businesses.moderate_ratings"
REASON_MAX = 500
NOTE_MAX = 300
# Needs attention lists anyone whose shown average is below LOW_AVERAGE
# across at least LOW_AVERAGE_FROM revealed Ratings with stars. Information
# only: nothing happens automatically.
LOW_AVERAGE = Decimal("2.5")
LOW_AVERAGE_FROM = 5
# The shown average is rounded half up to one decimal, so it is below 2.5
# exactly when the true average is below 2.45.
LOW_AVERAGE_BELOW = LOW_AVERAGE - Decimal("0.05")

ACTIONS = {
    "remove_stars": Decision.REMOVED_STARS,
    "remove_comment": Decision.REMOVED_COMMENT,
    "remove_both": Decision.REMOVED_BOTH,
    "keep": Decision.KEPT,
}
REMOVES_STARS = (Decision.REMOVED_STARS, Decision.REMOVED_BOTH)
REMOVES_COMMENT = (Decision.REMOVED_COMMENT, Decision.REMOVED_BOTH)


def last_day_text(rating):
    """The last Manila day of the Rating's window, as "Dec 27"."""
    day = (
        timezone.localtime(rating.window_closes_at, MANILA) - timedelta(days=1)
    ).date()
    return f"{day:%b} {day.day}"


def is_revealed(rating, now):
    return rating.revealed_at is not None or now >= rating.window_closes_at


def in_window(rating, now=None):
    return (now or timezone.now()) < rating.window_closes_at


# The writer's side --------------------------------------------------------


def reset_comment_decision(rating):
    """Forget Staff's decision on the comment: called when its writer
    changes it, so the new text waits for approval again."""
    rating.comment_reject_reason = RejectReason.NONE
    rating.comment_reject_note = ""
    rating.comment_decided_at = None
    rating.comment_decided_by = None


def can_rewrite_comment(rating, now=None):
    """A rejected comment may be rewritten until the Rating's 7 days end."""
    return rating.comment_state == CommentState.REJECTED and in_window(rating, now)


def writer_extra(rating, now=None):
    """What a Rating's writer sees of Staff's decision on their comment."""
    rejected = rating.comment_state == CommentState.REJECTED
    return {
        "comment_not_shown_reason": rating.comment_reject_reason or None,
        "comment_not_shown_reason_text": (
            rating.get_comment_reject_reason_display() if rejected else None
        ),
        "comment_not_shown_note": rating.comment_reject_note or None,
        "can_rewrite_comment": can_rewrite_comment(rating, now),
    }


@transaction.atomic
def rewrite_comment(user, rating_id, comment):
    """The writer rewrites a comment Staff did not show, within the 7 days;
    it waits for approval again. An empty comment removes it. The stars stay
    as they are. Refused for another person's Rating (404), a comment that
    was not rejected or after the 7 days (409), or a long one (400)."""
    comment = (comment or "").strip()
    if len(comment) > 500:
        raise OrderFlowError("Keep the comment to 500 characters.", 400, "comment")
    rating = Rating.objects.select_for_update().filter(pk=rating_id).first()
    if rating is None or rating.rater_id != user.pk:
        raise OrderFlowError("Rating not found.", 404)
    if rating.comment_state != CommentState.REJECTED:
        raise OrderFlowError("Only a comment that was not shown can be rewritten.")
    now = timezone.now()
    if not in_window(rating, now):
        raise OrderFlowError(
            "The 7 days to rate this Order have ended, so the comment can no "
            "longer be rewritten."
        )
    reset_comment_decision(rating)
    rating.comment = comment
    rating.comment_state = CommentState.PENDING if comment else CommentState.NONE
    rating.comment_changed_at = now if comment else None
    rating.changed_at = now
    rating.save()
    return rating


# Staff decide comments ----------------------------------------------------


def waiting_comments():
    """Comments waiting for Staff approval, oldest first."""
    return Rating.objects.filter(comment_state=CommentState.PENDING).order_by(
        "comment_changed_at", "pk"
    )


def _same_moment(seen, moment):
    if not seen or moment is None:
        return False
    parsed = parse_datetime(seen) if isinstance(seen, str) else seen
    return parsed is not None and parsed == moment


@transaction.atomic
def decide_comment(
    rating_id, staff_user, action, seen, reason="", note="", request=None
):
    """Staff approve or reject a waiting comment. ``seen`` is the
    ``comment_changed_at`` of the comment they read: a comment changed since
    is refused (409). Rejecting needs a ``reason`` (``Rating.RejectReason``)
    and, for "other", a ``note`` for the writer. Audited; the writer is told
    when their comment is not shown. Permission is the caller's to check
    (``PERMISSION``)."""
    if action not in ("approve", "reject"):
        raise OrderFlowError("Choose to approve or reject the comment.", 400)
    note = (note or "").strip()[:NOTE_MAX]
    if action == "reject":
        if reason not in RejectReason.values or reason == RejectReason.NONE:
            raise OrderFlowError("Choose why the comment is not shown.", 400)
        if reason == RejectReason.OTHER and not note:
            raise OrderFlowError(
                'Write the writer a note saying why, for "Other".', 400
            )
    rating = (
        Rating.objects.select_for_update(of=("self",))
        .select_related("rater", "rated")
        .filter(pk=rating_id)
        .first()
    )
    if rating is None:
        raise OrderFlowError("That Rating no longer exists.", 404)
    if rating.comment_state != CommentState.PENDING:
        raise OrderFlowError("This comment was already decided.")
    if not _same_moment(seen, rating.comment_changed_at):
        raise OrderFlowError(
            "The writer changed this comment while you read it. Read it again."
        )
    now = timezone.now()
    rating.comment_decided_at = now
    rating.comment_decided_by = staff_user
    if action == "approve":
        rating.comment_state = CommentState.APPROVED
    else:
        rating.comment_state = CommentState.REJECTED
        rating.comment_reject_reason = reason
        rating.comment_reject_note = note
    rating.save()
    log_staff_audit_change(
        staff_user=staff_user,
        user=rating.rater,
        action_type=(
            "RATING_COMMENT_APPROVED"
            if action == "approve"
            else "RATING_COMMENT_REJECTED"
        ),
        target_table="RATINGS",
        target_id=rating.pk,
        old_values={"comment_state": CommentState.PENDING},
        new_values={
            "comment_state": rating.comment_state,
            "reason": rating.comment_reject_reason,
            "note": rating.comment_reject_note,
            "comment": rating.comment,
            "order_id": rating.order_id,
        },
        request=request,
    )
    if action == "reject" and rating.rater is not None:
        until = ""
        if in_window(rating, now):
            until = f" You can rewrite it until {last_day_text(rating)}."
        notify(
            rating.rater,
            Kind.RATING_COMMENT_NOT_SHOWN,
            "Your comment is not shown",
            f"Staff did not show your comment on Order #{rating.order_id}: "
            f"{rating.get_comment_reject_reason_display()}.{until}",
            {"order_id": rating.order_id, "rating_id": rating.pk},
        )
    return rating


# Rating Reviews -----------------------------------------------------------


def review_of(rating):
    """The Rating's Rating Review, or None (reads the ``review`` relation)."""
    try:
        return rating.review
    except RatingReview.DoesNotExist:
        return None


def review_state(review):
    """ "asked" while Staff haven't decided, then the decision."""
    return review.decision or "asked"


def review_data(review):
    if review is None:
        return None
    return {
        "state": review_state(review),
        "state_text": review.get_decision_display() if review.decision else "Asked",
        "reason": review.reason,
        "asked_at": review.asked_at,
        "note": review.note,
        "decided_at": review.decided_at,
    }


def reviewable(rating):
    """Something Staff could remove: stars or a comment the person rated can
    see. "No opinion" has neither."""
    return rating.stars is not None


def can_ask_review(rating, now=None):
    return (
        review_of(rating) is None
        and reviewable(rating)
        and is_revealed(rating, now or timezone.now())
    )


def received_extra(rating, now=None):
    """What the person rated sees, beyond ticket 37's fields: stars removed
    after a Rating Review read as none, and the Rating Review."""
    removed = rating.stars_removed_at is not None
    extra = {
        "stars_removed": removed,
        "comment_removed": rating.comment_state == CommentState.REMOVED,
        "review": review_data(review_of(rating)),
        "can_ask_review": can_ask_review(rating, now),
    }
    if removed:
        extra["stars"] = None
    return extra


@transaction.atomic
def ask_for_review(user, rating_id, reason):
    """The person rated asks Staff to look again at one revealed Rating of
    theirs. Refused for a Rating that isn't theirs or isn't revealed yet
    (404), without a reason (400), a second time or for "No opinion"
    (409)."""
    reason = (reason or "").strip()
    if not reason:
        raise OrderFlowError(
            "Tell Staff why you think this Rating is unfair.", 400, "reason"
        )
    if len(reason) > REASON_MAX:
        raise OrderFlowError(
            f"Keep the reason to {REASON_MAX} characters.", 400, "reason"
        )
    rating = Rating.objects.select_for_update().filter(pk=rating_id, rated=user).first()
    now = timezone.now()
    if rating is None or not is_revealed(rating, now):
        raise OrderFlowError("Rating not found.", 404)
    if review_of(rating) is not None:
        raise OrderFlowError("You already asked for a review of this Rating.")
    if not reviewable(rating):
        raise OrderFlowError('"No opinion" has nothing to review.')
    rating.review = RatingReview.objects.create(
        rating=rating, reason=reason, asked_at=now
    )
    return rating


def open_reviews():
    """Rating Reviews Staff haven't decided yet, oldest first."""
    return RatingReview.objects.filter(decision="").order_by("asked_at", "pk")


@transaction.atomic
def decide_review(review_id, staff_user, action, note="", request=None):
    """Staff decide an open Rating Review: ``action`` is "remove_stars",
    "remove_comment", "remove_both" or "keep" (which needs a ``note`` for
    the person who asked). Removed stars stop counting in every average;
    a removed comment is never shown. Audited; the person who asked is
    told. Permission is the caller's to check (``PERMISSION``)."""
    decision = ACTIONS.get(action)
    if decision is None:
        raise OrderFlowError("Choose what to remove, or keep the Rating.", 400)
    note = (note or "").strip()[:REASON_MAX]
    if decision == Decision.KEPT and not note:
        raise OrderFlowError(
            "Write a note saying why the Rating stays; the person who asked reads it.",
            400,
        )
    review = (
        RatingReview.objects.select_for_update(of=("self",))
        .select_related("rating__rated")
        .filter(pk=review_id)
        .first()
    )
    if review is None:
        raise OrderFlowError("That Rating Review no longer exists.", 404)
    if review.decision:
        raise OrderFlowError("This review was already decided.")
    rating = Rating.objects.select_for_update().get(pk=review.rating_id)
    if decision in REMOVES_COMMENT and not rating.comment:
        raise OrderFlowError("This Rating has no comment to remove.", 400)
    now = timezone.now()
    old = {
        "stars": rating.stars,
        "stars_removed_at": rating.stars_removed_at,
        "comment_state": rating.comment_state,
    }
    if decision in REMOVES_STARS:
        rating.stars_removed_at = now
    if decision in REMOVES_COMMENT:
        reset_comment_decision(rating)
        rating.comment_state = CommentState.REMOVED
        rating.comment_decided_at = now
        rating.comment_decided_by = staff_user
    rating.save()
    review.decision = decision
    review.note = note
    review.decided_at = now
    review.decided_by = staff_user
    review.save(update_fields=["decision", "note", "decided_at", "decided_by"])
    log_staff_audit_change(
        staff_user=staff_user,
        user=review.rating.rated,
        action_type=(
            "RATING_KEPT_AFTER_REVIEW"
            if decision == Decision.KEPT
            else "RATING_REMOVED_AFTER_REVIEW"
        ),
        target_table="RATINGS",
        target_id=rating.pk,
        old_values=old,
        new_values={
            "decision": decision,
            "stars_removed_at": rating.stars_removed_at,
            "comment_state": rating.comment_state,
            "note": note,
            "reason": review.reason,
            "review_id": review.pk,
        },
        request=request,
    )
    what = f"Farm to Home looked again at a Rating on Order #{rating.order_id}"
    if decision == Decision.KEPT:
        title = "Rating kept after review"
        body = f"{what} and kept it. Staff wrote: {note}"
    else:
        title = "Rating changed after review"
        removed = {
            Decision.REMOVED_STARS: "its stars no longer count in your average",
            Decision.REMOVED_COMMENT: "its comment is no longer shown",
            Decision.REMOVED_BOTH: (
                "its stars no longer count in your average and its comment "
                "is no longer shown"
            ),
        }[decision]
        body = f"{what}: {removed}."
        if note:
            body += f" Staff wrote: {note}"
    notify(
        review.rating.rated,
        Kind.RATING_REVIEWED,
        title,
        body,
        {"order_id": rating.order_id, "rating_id": rating.pk},
    )
    return review


# Needs attention ----------------------------------------------------------


def low_averages(now=None):
    """Everyone whose shown average is below ``LOW_AVERAGE`` across at least
    ``LOW_AVERAGE_FROM`` revealed Ratings with stars, lowest first:
    ``[{"rated_id", "average", "count"}]``. Information only."""
    rows = (
        Rating.objects.revealed(now)
        .scored()
        .order_by()
        .values("rated_id")
        .annotate(average=Avg("stars"), count=Count("pk"))
        .filter(count__gte=LOW_AVERAGE_FROM, average__lt=LOW_AVERAGE_BELOW)
        .order_by("average", "rated_id")
    )
    return [
        {
            **row,
            "average": Decimal(str(row["average"])).quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP
            ),
        }
        for row in rows
    ]
