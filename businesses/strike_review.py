"""What a Buyer does after a Strike, and the Strike Review (UI refresh
ticket 20; see GLOSSARY.md: Strike, Strike Review).

Each Strike tells the Buyer what to do now (``next_step``), on the Profile
and in the notification that told them of it. A Buyer may ask Staff to look
again at a Strike they believe was a mistake: one review per Strike, within
``REVIEW_WINDOW`` of it. Staff with ``businesses.review_strikes`` remove the
Strike, so it no longer counts against the Buyer though Staff still see it,
or keep it with a reply. The Buyer is told either way, in the app and by
email. Mover Strikes have no review yet.
"""

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from shared.audit import log_staff_audit_change
from shared.notifications import Kind, notify

from .models import BuyerStrike, StrikeReview
from .order_core import OrderFlowError

Reason = BuyerStrike.Reason
Decision = StrikeReview.Decision

# The owner may change these; keep them here only.
REVIEW_WINDOW = timedelta(days=30)
REASON_MAX = 500


def with_contact(sentence):
    """``sentence`` followed by how to reach Farm to Home ("…: call … or
    email …."), from whichever of CONTACT_PHONE and CONTACT_EMAIL is set."""
    ways = []
    if settings.CONTACT_PHONE:
        ways.append(f"call {settings.CONTACT_PHONE}")
    if settings.CONTACT_EMAIL:
        ways.append(f"email {settings.CONTACT_EMAIL}")
    return sentence + (": " + " or ".join(ways) if ways else "") + "."


def next_step(reason):
    """What the Buyer should do now, for a Strike given for ``reason``."""
    if reason == Reason.LATE_WITHDRAWAL:
        return (
            "If your plans change, withdraw at least 24 hours before the Pickup "
            "Date. That leaves the Farmer time to sell the produce to someone "
            "else."
        )
    if reason == Reason.LATE_PAYMENT:
        return (
            "Pay within 24 hours of the Payment request on your next Orders. "
            "The Farmer and the Mover are paid only once you pay."
        )
    if reason == Reason.UNCOLLECTED_PICKUP:
        return (
            "Collect Buyer Pickups within 3 days of the Pickup Date. If you "
            "can't make it, withdraw at least 24 hours before the Pickup Date so "
            "the produce isn't wasted."
        )
    return "Staff's note says why the Order was cancelled. " + with_contact(
        "If anything is unclear, contact Farm to Home"
    )


def strike_notice(reason):
    """The sentences a notification that gives a Strike ends with: what to
    do now, and that a review may be asked."""
    return (
        f" {next_step(reason)} Think it was a mistake? Ask for a review on your "
        f"Profile within {REVIEW_WINDOW.days} days."
    )


def unpaid_block_step():
    """What a Buyer blocked by an Order closed as Unpaid does now."""
    return with_contact("Contact Farm to Home to settle it")


def review_until(strike):
    """The last moment the Buyer may ask for a review of ``strike``."""
    return strike.created_at + REVIEW_WINDOW


def review_of(strike):
    """The Strike's review, or None (reads the ``review`` relation)."""
    try:
        return strike.review
    except StrikeReview.DoesNotExist:
        return None


def review_state(review):
    """ "asked" while Staff haven't decided, then "removed" or "kept"."""
    return review.decision or "asked"


def can_ask_review(strike, now=None):
    return review_of(strike) is None and (now or timezone.now()) <= review_until(strike)


def review_data(review):
    if review is None:
        return None
    return {
        "state": review_state(review),
        "reason": review.reason,
        "asked_at": review.asked_at,
        "reply": review.reply,
        "decided_at": review.decided_at,
    }


@transaction.atomic
def ask_for_review(buyer, strike_id, reason):
    """The Buyer asks Staff to look again at one of their own Strikes.
    Refused for another Buyer's Strike (404), without a reason (400), a
    second time, or once ``REVIEW_WINDOW`` has passed (409)."""
    reason = (reason or "").strip()
    if not reason:
        raise OrderFlowError(
            "Tell Staff why you think this Strike was a mistake.", 400, "reason"
        )
    if len(reason) > REASON_MAX:
        raise OrderFlowError(
            f"Keep the reason to {REASON_MAX} characters.", 400, "reason"
        )
    strike = (
        BuyerStrike.objects.select_for_update()
        .filter(pk=strike_id, buyer=buyer)
        .first()
    )
    if strike is None:
        raise OrderFlowError("Strike not found.", 404)
    if review_of(strike) is not None:
        raise OrderFlowError("You already asked for a review of this Strike.")
    if timezone.now() > review_until(strike):
        raise OrderFlowError(
            f"A review can be asked within {REVIEW_WINDOW.days} days of a Strike, "
            "and that time has passed for this one."
        )
    strike.review = StrikeReview.objects.create(strike=strike, reason=reason)
    return strike


def open_reviews():
    """Strike Reviews Staff haven't decided yet, oldest first."""
    return StrikeReview.objects.filter(decision="").order_by("asked_at", "pk")


@transaction.atomic
def decide_review(review_id, staff_user, action, reply="", request=None):
    """Staff decide an open Strike Review: ``action`` "remove" removes the
    Strike, so it no longer counts; "keep" keeps it and needs a ``reply``
    for the Buyer. Audited; the Buyer is told in the app and by email.
    Permission is the caller's to check (``businesses.review_strikes``)."""
    if action not in ("remove", "keep"):
        raise OrderFlowError("Choose to remove or keep the Strike.", 400)
    reply = (reply or "").strip()[:REASON_MAX]
    if action == "keep" and not reply:
        raise OrderFlowError(
            "Write the Buyer a reply saying why the Strike stays.", 400
        )
    review = (
        StrikeReview.objects.select_for_update(of=("self",))
        .select_related("strike__buyer")
        .filter(pk=review_id)
        .first()
    )
    if review is None:
        raise OrderFlowError("That Strike Review no longer exists.", 404)
    if review.decision:
        raise OrderFlowError("This review was already decided.")
    strike = review.strike
    now = timezone.now()
    review.decision = Decision.REMOVED if action == "remove" else Decision.KEPT
    review.reply = reply
    review.decided_at = now
    review.decided_by = staff_user
    review.save(update_fields=["decision", "reply", "decided_at", "decided_by"])
    if action == "remove":
        strike.removed_at = now
        strike.removed_by = staff_user
        strike.save(update_fields=["removed_at", "removed_by"])
    log_staff_audit_change(
        staff_user=staff_user,
        user=strike.buyer,
        action_type=(
            "BUYER_STRIKE_REMOVED_AFTER_REVIEW"
            if action == "remove"
            else "BUYER_STRIKE_KEPT_AFTER_REVIEW"
        ),
        target_table="BUYER_STRIKES",
        target_id=strike.pk,
        old_values={"removed_at": None},
        new_values={
            "removed_at": strike.removed_at,
            "decision": review.decision,
            "reply": reply,
            "buyer_reason": review.reason,
        },
        request=request,
    )
    what = (
        f"Farm to Home looked again at the Strike on Order #{strike.order_id} "
        f"({strike.get_reason_display()})"
    )
    if action == "remove":
        title = "Strike removed after review"
        body = f"{what} and removed it. It no longer counts against you."
        if reply:
            body += f" Staff wrote: {reply}"
    else:
        title = "Strike kept after review"
        body = f"{what} and kept it. Staff wrote: {reply} {next_step(strike.reason)}"
    notify(
        strike.buyer,
        Kind.STRIKE_REVIEWED,
        title,
        body,
        {"strike_id": strike.pk, "order_id": strike.order_id},
        email=True,
    )
    return review
