"""The Strike module (architecture ticket 07; see GLOSSARY.md: Strike,
Strike Review). It gives, counts, removes and reviews Strikes for both
parties a Strike can be against, a **Buyer** and a **Mover**. Staff pages
and the portals read Strikes only through it.

Two tables stay: ``BUYER_STRIKES`` (``businesses.BuyerStrike``, one per
Order and Reason) and ``STRIKES`` (``movers.Strike``). Both have
``removed_at``/``removed_by`` and ``objects.counting()`` (removed ones left
out). One ``STRIKE_REVIEWS`` table (``StrikeReview``) points at either.

- **Give.** A rule that gives a Buyer a Strike adds a ``BuyerStrike.Reason``
  and calls ``strike_buyer`` inside the transaction that holds the Order's
  lock: withdrawing late (``order_flow.withdraw``), not paying within 24
  hours (ticket 43, ``payment_window``), not collecting a Buyer Pickup
  (ticket 45, ``lapses``) and Staff's choice on cancelling (ticket 46,
  ``cancellation``), each an ending of the Order lifecycle
  (``order_flow``, architecture ticket 03), which passes its ``now``.
  Refusing the produce at arrival without reporting a
  Problem is not paying, which gives the late-payment one. A Mover gets one
  from ``strike_mover``, only when its Delivery is released
  (``movers.releases``): late, or Staff's no-show.
- **Count.** ``counting(party)``: removed Strikes never count.
- **Next step.** Each Strike tells its person what to do now
  (``next_step``), on the Profile and in the notification that told them.
- **Review.** A Buyer or Mover may ask Staff to look again at a Strike they
  believe was a mistake: one review per Strike, within ``REVIEW_WINDOW`` of
  it. Staff with ``businesses.review_strikes`` remove the Strike, so it no
  longer counts though Staff still see it, or keep it with a reply. The
  person is told either way, in the app and by email.
- The 24-hour notice both Buyers and Movers must give before a Pickup Date
  (``is_late``) lives here too.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count, F, Max
from django.utils import timezone

from movers.models import Strike as MoverStrike
from shared.audit import log_staff_audit_change
from shared.notifications import Kind, notify

from .models import BuyerStrike, StrikeReview
from .order_core import OrderFlowError

Reason = BuyerStrike.Reason
MoverReason = MoverStrike.Reason
Decision = StrikeReview.Decision

# Withdrawing (Buyer) or releasing a Delivery (Mover) closer than this to the
# start of the Pickup Date gives a Strike.
NOTICE = timedelta(hours=24)
# The owner may change these; keep them here only.
REVIEW_WINDOW = timedelta(days=30)
REASON_MAX = 500


# ---- The 24-hour notice ----


def pickup_starts(terms):
    """The start of the Pickup Date, in local time."""
    return timezone.make_aware(datetime.combine(terms.pickup_date, time.min))


def strike_free_until(terms):
    """When pulling out of this Order stops being free, or None while it has
    no Pickup Date (a Proposed Order)."""
    if terms.pickup_date is None:
        return None
    return pickup_starts(terms) - NOTICE


def is_late(terms, now=None):
    """True once less than 24 hours are left before the Pickup Date."""
    until = strike_free_until(terms)
    return until is not None and (now or timezone.now()) >= until


# ---- The two parties ----


@dataclass(frozen=True)
class Party:
    """Whom a Strike is against, and how each of their Strikes is stored."""

    key: str  # "buyer" or "mover"
    label: str  # "Buyer" or "Mover"
    model: type
    owner: str  # the Strike's field naming its person
    review_field: str  # StrikeReview's field pointing at the Strike
    table: str  # audit target_table

    def strikes(self):
        return self.model.objects.all()

    def owned_by(self, who):
        """This party's Strikes against ``who``: a Buyer's Account (User) or
        a Mover (company)."""
        return self.strikes().filter(**{self.owner: who})

    def account(self, strike):
        """The Account told about ``strike``: the Buyer, or the Mover's
        Mover Manager."""
        return strike.buyer if self is BUYER else strike.mover.user


BUYER = Party(
    "buyer", "Buyer", BuyerStrike, "buyer", "strike", BuyerStrike._meta.db_table
)
MOVER = Party(
    "mover", "Mover", MoverStrike, "mover", "mover_strike", MoverStrike._meta.db_table
)
PARTIES = (BUYER, MOVER)


def party_of(strike):
    """BUYER or MOVER, for a Strike from either table."""
    return MOVER if isinstance(strike, MoverStrike) else BUYER


# ---- Give ----


def strike_buyer(terms, reason, note="", staff_user=None, now=None):
    """Record a Strike against the Order's Buyer, given at ``now`` (the
    action's time). A second Strike for the same Order and Reason is not
    recorded; the first is returned."""
    strike, _ = BuyerStrike.objects.get_or_create(
        order_id=terms.order_id,
        reason=reason,
        defaults={
            "buyer": terms.order.buyer,
            "note": (note or "")[:255],
            "recorded_by": staff_user,
            "created_at": now or timezone.now(),
        },
    )
    return strike


def strike_mover(mover, order_id, reason, note="", staff_user=None, now=None):
    """Record a Strike against a Mover, for the Delivery of ``order_id`` it
    was releasing, given at ``now``. It comes only with releasing the Mover's
    own Delivery, so a repeat release or no-show is already refused (decision
    Q39); a second Strike on one Order needs a new failure after choosing it
    again."""
    return MoverStrike.objects.create(
        mover=mover,
        order_id=order_id,
        reason=reason,
        note=(note or "")[:255],
        recorded_by=staff_user,
        created_at=now or timezone.now(),
    )


# ---- Count and read ----


def counting(party):
    """The party's Strikes that count: not removed after a Strike Review."""
    return party.strikes().counting()


def count_for(party, who):
    """How many Strikes count against ``who`` (a Buyer's Account or a
    Mover)."""
    if who is None:
        return 0
    return counting(party).filter(**{party.owner: who}).count()


def history(party, who):
    """Every Strike against ``who``, newest first, removed ones too, each
    with its review loaded."""
    if who is None:
        return party.model.objects.none()
    return (
        party.owned_by(who)
        .select_related("review", "removed_by", "review__decided_by")
        .order_by("-created_at", "-pk")
    )


def on_order(party, order_id):
    """The party's Strikes on one Order (Staff's Order page), removed ones
    too."""
    related = ("recorded_by", "removed_by")
    related += ("buyer",) if party is BUYER else ("mover__user",)
    return party.strikes().filter(order_id=order_id).select_related(*related)


def recent(party, limit=50):
    """The party's latest Strikes, removed ones too (Staff's Marketplace
    Orders page)."""
    related = ("recorded_by",)
    related += ("buyer",) if party is BUYER else ("mover__user",)
    return party.strikes().select_related(*related)[:limit]


def struck_people(party):
    """One row per person with a Strike that counts: ``who_id`` (the Buyer's
    Account or the Mover), ``strike_count`` and ``last_strike``, most Strikes
    first."""
    return (
        counting(party)
        .values(who_id=F(party_attname(party)))
        .annotate(strike_count=Count("strike_id"), last_strike=Max("created_at"))
        .order_by("-strike_count", "who_id")
    )


def party_attname(party):
    return party.model._meta.get_field(party.owner).attname


def order_ids(party, strike_ids):
    """``{strike_id: order_id}`` for the party's Strikes in ``strike_ids``
    (the audit log names the Order each is on)."""
    return dict(party.strikes().filter(pk__in=strike_ids).values_list("pk", "order_id"))


# ---- What to do next ----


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
    """What the person should do now, for a Strike given for ``reason`` (a
    Buyer's or a Mover's; their reasons never share a code)."""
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
    if reason == MoverReason.LATE_RELEASE:
        return (
            "If you can't carry a Delivery, give it back at least 24 hours "
            "before the Pickup Date. That leaves time for another Mover to "
            "choose it."
        )
    if reason == MoverReason.NO_SHOW:
        return (
            "Collect each Delivery you choose at the Farm on its Pickup Date. "
            "If you can't, give it back at least 24 hours before so another "
            "Mover can choose it."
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


# ---- Review ----


def review_until(strike):
    """The last moment a review of ``strike`` may be asked."""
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


def strike_data(strike):
    """One Strike as its own person sees it (``GET strikes/`` of either
    portal). Who recorded it is not shown."""
    return {
        "strike_id": strike.pk,
        "order_id": strike.order_id,
        "reason": strike.reason,
        "reason_label": strike.get_reason_display(),
        "note": strike.note,
        "next_step": next_step(strike.reason),
        "created_at": strike.created_at,
        "removed": strike.removed_at is not None,
        "review": review_data(review_of(strike)),
        "can_ask_review": can_ask_review(strike),
        "review_until": review_until(strike),
    }


def standing(party, who):
    """``{"count", "strikes"}``: the Strikes that count against ``who``, and
    every one of theirs, newest first."""
    strikes = list(history(party, who))
    return {
        "count": sum(strike.removed_at is None for strike in strikes),
        "strikes": [strike_data(strike) for strike in strikes],
    }


@transaction.atomic
def ask_for_review(party, who, strike_id, reason):
    """``who`` (a Buyer's Account, or a Mover) asks Staff to look again at
    one of their own Strikes. Refused for someone else's Strike (404),
    without a reason (400), a second time, or once ``REVIEW_WINDOW`` has
    passed (409)."""
    reason = (reason or "").strip()
    if not reason:
        raise OrderFlowError(
            "Tell Staff why you think this Strike was a mistake.", 400, "reason"
        )
    if len(reason) > REASON_MAX:
        raise OrderFlowError(
            f"Keep the reason to {REASON_MAX} characters.", 400, "reason"
        )
    strike = party.owned_by(who).select_for_update().filter(pk=strike_id).first()
    if strike is None:
        raise OrderFlowError("Strike not found.", 404)
    if review_of(strike) is not None:
        raise OrderFlowError("You already asked for a review of this Strike.")
    if timezone.now() > review_until(strike):
        raise OrderFlowError(
            f"A review can be asked within {REVIEW_WINDOW.days} days of a Strike, "
            "and that time has passed for this one."
        )
    strike.review = StrikeReview.objects.create(
        **{party.review_field: strike}, reason=reason
    )
    return strike


def open_reviews():
    """Strike Reviews Staff haven't decided yet, Buyers' and Movers', oldest
    first."""
    return StrikeReview.objects.filter(decision="").order_by("asked_at", "pk")


# What Staff's review pages show of each review.
REVIEW_RELATED = (
    "strike__buyer",
    "strike__recorded_by",
    "mover_strike__mover__user",
    "mover_strike__recorded_by",
    "decided_by",
)


def decided_reviews(limit=30):
    """The latest Strike Reviews Staff decided, newest first."""
    return (
        StrikeReview.objects.exclude(decision="")
        .select_related(*REVIEW_RELATED)
        .order_by("-decided_at", "-pk")[:limit]
    )


def strike_name(strike):
    """ "Strike on Order #12", or "Strike" for an old Mover Strike with no
    Order."""
    return f"Strike on Order #{strike.order_id}" if strike.order_id else "Strike"


def remove(strike, staff_user, now=None):
    """Remove a Strike: it stops counting but stays in Staff's history.
    Only a Strike Review's decision removes one."""
    strike.removed_at = now or timezone.now()
    strike.removed_by = staff_user
    strike.save(update_fields=["removed_at", "removed_by"])
    return strike


@transaction.atomic
def decide_review(review_id, staff_user, action, reply="", request=None):
    """Staff decide an open Strike Review: ``action`` "remove" removes the
    Strike, so it no longer counts; "keep" keeps it and needs a ``reply``
    for its person. Audited; the Buyer or Mover is told in the app and by
    email. Permission is the caller's to check
    (``businesses.review_strikes``)."""
    if action not in ("remove", "keep"):
        raise OrderFlowError("Choose to remove or keep the Strike.", 400)
    reply = (reply or "").strip()[:REASON_MAX]
    review = (
        StrikeReview.objects.select_for_update(of=("self",))
        .select_related("strike__buyer", "mover_strike__mover__user")
        .filter(pk=review_id)
        .first()
    )
    if action == "keep" and not reply:
        who = review.party_label if review is not None else "Buyer"
        raise OrderFlowError(
            f"Write the {who} a reply saying why the Strike stays.", 400
        )
    if review is None:
        raise OrderFlowError("That Strike Review no longer exists.", 404)
    if review.decision:
        raise OrderFlowError("This review was already decided.")
    strike = review.struck
    party = party_of(strike)
    account = party.account(strike)
    now = timezone.now()
    review.decision = Decision.REMOVED if action == "remove" else Decision.KEPT
    review.reply = reply
    review.decided_at = now
    review.decided_by = staff_user
    review.save(update_fields=["decision", "reply", "decided_at", "decided_by"])
    if action == "remove":
        remove(strike, staff_user, now)
    prefix = party.key.upper()
    log_staff_audit_change(
        staff_user=staff_user,
        user=account,
        action_type=(
            f"{prefix}_STRIKE_REMOVED_AFTER_REVIEW"
            if action == "remove"
            else f"{prefix}_STRIKE_KEPT_AFTER_REVIEW"
        ),
        target_table=party.table,
        target_id=strike.pk,
        old_values={"removed_at": None},
        new_values={
            "removed_at": strike.removed_at,
            "decision": review.decision,
            "reply": reply,
            f"{party.key}_reason": review.reason,
        },
        request=request,
    )
    what = (
        f"Farm to Home looked again at the {strike_name(strike)} "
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
        account,
        Kind.STRIKE_REVIEWED,
        title,
        body,
        {"strike_id": strike.pk, "order_id": strike.order_id},
        email=True,
    )
    return review
