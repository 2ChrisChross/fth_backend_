"""Ratings after delivery (capstone ticket 37; see GLOSSARY.md: Rating).

Once an Order is Completed, each party rates the others: the Buyer and the
Farmer rate each other, and when a Mover carried the Order, the Mover and
each of them rate each other too. No Mover on the Order (a Buyer Pickup, or
the Farmer delivered) means no Mover Ratings. An answer is 1 to 5 stars,
with an optional comment, or "No opinion" (no stars, no comment).

The window is in Manila days: an Order completed on Dec 20 can be rated
until the end of Dec 27 (``rate_by``); the window closes at 00:00 in Manila
on Dec 28 (``window_closes_at``).

A Rating stays hidden from the person rated until both people have answered
each other, or until the window closes. Until then its writer may change it;
after, it is fixed. A comment is shown to anyone but its writer only once
Staff approve it (ticket 39 drives ``comment_state``; until then every
comment waits). A changed comment waits again.

A Rating is an opinion only: nothing here makes a Strike, blocks anyone, or
changes an Order, a Pickup Date or a Payout.

Averages count revealed Ratings with stars, and are shown to others only
from ``MIN_FOR_AVERAGE`` of them. Each Rating keeps a copy of what the Order
was about (``about``), which only the person rated and Staff see.

Ticket 40 (Ratings Due) builds on ``owed`` and ``answer``; ticket 41 (rating
by text) on ``answer``.
"""

from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Avg, Count, F, Q, Window
from django.db.models.functions import RowNumber
from django.utils import timezone

from farmers.freshness import freshness
from movers.models import Delivery
from shared.notifications import Kind, notify

from .models import OrderTerms, Rating
from .order_core import OrderFlowError, crop_label, locked_terms
from .party_names import OrderNames, business_name
from .rating_moderation import (
    received_extra,
    reset_comment_decision,
    review_of,
    writer_extra,
)

MANILA = ZoneInfo("Asia/Manila")
Party = Rating.Party
CommentState = Rating.CommentState

# The owner may change these; keep them here only.
RATE_WITHIN_DAYS = 7
MIN_FOR_AVERAGE = 3
COMMENT_MAX = 500
COMMENTS_BESIDE_AVERAGE = 5
FORMER_USER = "a former user"
FROM_WORDS = {Party.BUYER: "a Buyer", Party.FARMER: "a Farmer", Party.MOVER: "a Mover"}


def manila_day(moment):
    return timezone.localtime(moment, MANILA).date()


def rate_by(completed_at):
    """The last Manila day on which an Order completed at ``completed_at``
    can be rated."""
    return manila_day(completed_at) + timedelta(days=RATE_WITHIN_DAYS)


def window_closes_at(completed_at):
    """00:00 in Manila the day after ``rate_by``: from then nobody can rate
    the Order and every Rating on it is revealed."""
    return datetime.combine(
        rate_by(completed_at) + timedelta(days=1), time.min, tzinfo=MANILA
    )


def short_day(day):
    """'Dec 27'."""
    return f"{day:%b} {day.day}"


# Who is on the Order -------------------------------------------------------


def mover_delivery(terms):
    """The Delivery of the Mover that carried the Order, or None."""
    if terms.fulfilment != OrderTerms.Fulfilment.MOVER:
        return None
    return (
        Delivery.objects.active()
        .select_related("mover__user", "trip__driver", "trip__vehicle")
        .filter(order_id=terms.order_id)
        .first()
    )


def parties(terms, delivery=None):
    """``{party: user}`` for everyone on the Order: the Buyer, the Farmer, and
    the Mover's Manager when a Mover carried it."""
    found = {Party.BUYER: terms.order.buyer, Party.FARMER: terms.farmer}
    delivery = delivery or mover_delivery(terms)
    if delivery is not None and delivery.mover.user is not None:
        found[Party.MOVER] = delivery.mover.user
    return {party: user for party, user in found.items() if user is not None}


def party_of(user, everyone):
    """Which party ``user`` is on the Order, or None."""
    for party, member in everyone.items():
        if member.pk == user.pk:
            return party
    return None


def is_open(terms, now=None):
    """True while the Order's Ratings can be given or changed."""
    return bool(
        terms.status == OrderTerms.Status.COMPLETED
        and terms.completed_at
        and (now or timezone.now()) < window_closes_at(terms.completed_at)
    )


def is_revealed(rating, now=None):
    return (
        rating.revealed_at is not None
        or (now or timezone.now()) >= rating.window_closes_at
    )


def revealed_at(rating):
    """When the Rating was, or will be at the latest, revealed."""
    return rating.revealed_at or rating.window_closes_at


# Asking -------------------------------------------------------------------


def ask_to_rate(terms):
    """Ask each party of a just-Completed Order to rate it
    (``order.rate_requested``). Call in the completing transaction."""
    last_day = rate_by(terms.completed_at)
    for user in parties(terms).values():
        notify(
            user,
            Kind.ORDER_RATE_REQUESTED,
            f"How did Order #{terms.order_id} go?",
            f"Rate it by {short_day(last_day)}.",
            {
                "order_id": terms.order_id,
                "version": 3,
                "rate_by": last_day.isoformat(),
            },
        )


# What a Rating was about ----------------------------------------------------


def about_mover(terms, delivery):
    trip = delivery.trip if delivery else None
    driver = trip.driver if trip else None
    vehicle = trip.vehicle if trip else None
    return {
        "mover": delivery.mover.mover_name if delivery else None,
        "trip_id": trip.pk if trip else None,
        "driver": driver.full_name if driver else None,
        "vehicle": {
            "name": (vehicle.truck_model or "").strip() or None,
            "plate": (vehicle.plate_number or "").strip() or None,
        }
        if vehicle
        else None,
    }


def about_farmer(terms):
    at_pickup = freshness(
        terms.harvested_at,
        terms.expires_at,
        now=terms.picked_up_at or terms.completed_at,
    )
    return {
        "farm": OrderNames(terms).farm_name,
        "crop": crop_label(terms),
        "freshness_at_pickup": {
            "level": at_pickup["level"],
            "best_before": at_pickup["best_before"].isoformat(),
        }
        if at_pickup
        else None,
        "pickup_date": terms.pickup_date.isoformat() if terms.pickup_date else None,
    }


def dropoff_label(terms):
    """Which drop-off it was: the Business and its town ("Reyes Grocery,
    San Fernando"). None for a Buyer Pickup."""
    if not terms.fulfilment_rules.delivered:
        return None
    from .delivery_fees import business_address

    buyer = terms.order.buyer
    address = business_address(buyer)
    town = (address.municipality_city or "").strip() if address else ""
    return ", ".join(filter(None, (business_name(buyer), town))) or None


def about_buyer(terms):
    return {
        "dropoff": dropoff_label(terms),
        "pickup_date": terms.pickup_date.isoformat() if terms.pickup_date else None,
        "paid_on_time": terms.payment_overdue_at is None,
    }


def about(terms, rated_party, delivery):
    """A copy of what the Order was about, as the person rated would want to
    know it: for a Mover, the Trip's Driver and Vehicle; for a Farmer, the
    Farm, crop, Freshness at pickup and Pickup Date; for a Buyer, the
    drop-off, Pickup Date and whether they paid on time."""
    if rated_party == Party.MOVER:
        return about_mover(terms, delivery)
    if rated_party == Party.FARMER:
        return about_farmer(terms)
    return about_buyer(terms)


# Giving and changing --------------------------------------------------------


def clean_answer(stars, no_opinion, comment):
    """``(stars, comment)`` for a valid answer; OrderFlowError (400) if not."""
    comment = (comment or "").strip()
    if no_opinion:
        if stars is not None:
            raise OrderFlowError(
                'Give stars or "No opinion", not both.', 400, "no_opinion"
            )
        if comment:
            raise OrderFlowError(
                'A comment needs stars; "No opinion" has none.', 400, "comment"
            )
        return None, ""
    if stars is None:
        raise OrderFlowError('Give 1 to 5 stars, or "No opinion".', 400, "stars")
    if isinstance(stars, bool) or not isinstance(stars, int) or not 1 <= stars <= 5:
        raise OrderFlowError("Stars go from 1 to 5.", 400, "stars")
    if len(comment) > COMMENT_MAX:
        raise OrderFlowError(
            f"Keep the comment to {COMMENT_MAX} characters.", 400, "comment"
        )
    return stars, comment


@transaction.atomic
def answer(user, order_id, rated_party, stars=None, no_opinion=False, comment=""):
    """``user`` rates the ``rated_party`` of an Order, or changes their
    Rating while it is hidden. Returns ``(rating, created)``.

    Refused with 404 when the user or the person to rate isn't on the Order,
    with 409 before the Order is Completed, after the 7 days, or once the
    Rating is revealed, and with 400 for a wrong answer. When the other
    person has already answered, both Ratings are revealed now.
    """
    stars, comment = clean_answer(stars, no_opinion, comment)
    terms = locked_terms(order_id, order__deleted_at__isnull=True)
    delivery = mover_delivery(terms)
    everyone = parties(terms, delivery)
    rater_party = party_of(user, everyone)
    if rater_party is None:
        raise OrderFlowError("Order not found.", 404)
    if rated_party not in everyone or rated_party == rater_party:
        raise OrderFlowError("There is no one to rate as that on this Order.", 404)
    if terms.status != OrderTerms.Status.COMPLETED:
        raise OrderFlowError("An Order can be rated once it is Completed.")
    now = timezone.now()
    if not is_open(terms, now):
        raise OrderFlowError(
            f"The {RATE_WITHIN_DAYS} days to rate this Order have ended."
        )
    rating = (
        Rating.objects.select_for_update()
        .filter(order_id=order_id, rater_role=rater_party, rated_role=rated_party)
        .first()
    )
    created = rating is None
    if created:
        rating = Rating(
            order_id=order_id,
            rater=user,
            rater_role=rater_party,
            rated=everyone[rated_party],
            rated_role=rated_party,
            about=about(terms, rated_party, delivery),
            given_at=now,
            window_closes_at=window_closes_at(terms.completed_at),
        )
    elif is_revealed(rating, now):
        raise OrderFlowError("This Rating is revealed and can no longer be changed.")
    elif rating.stars is None:
        # "No opinion" is a skip, and a skip is final for that Order (owner
        # decision R19, 2026-12-20), even before it is revealed.
        raise OrderFlowError("A skipped Rating is final.")
    else:
        rating.changed_at = now
    if created or comment != rating.comment:
        rating.comment = comment
        rating.comment_state = CommentState.PENDING if comment else CommentState.NONE
        rating.comment_changed_at = now if comment else None
        reset_comment_decision(rating)
    rating.stars = stars
    rating.save()
    reveal_if_both_answered(rating, now)
    return rating, created


def reveal_if_both_answered(rating, now):
    """Reveal a Rating and its opposite once both exist."""
    opposite = Rating.objects.filter(
        order_id=rating.order_id,
        rater_role=rating.rated_role,
        rated_role=rating.rater_role,
    )
    if opposite.exists():
        Rating.objects.filter(
            Q(pk=rating.pk) | Q(pk__in=opposite.values("pk")),
            revealed_at__isnull=True,
        ).update(revealed_at=now)
        rating.revealed_at = rating.revealed_at or now


# What each person sees ------------------------------------------------------


def from_word(rating):
    """Who wrote a Rating, as others read it: "a Buyer", or "a former user"
    once the writer's Account is deleted. Never a name: comments beside an
    average are read by people who were not on the Order."""
    if rating.rater is None or rating.rater.deleted_at is not None:
        return FORMER_USER
    return FROM_WORDS[rating.rater_role]


def shown_comment(rating):
    """The comment as anyone but its writer may see it: only once approved."""
    if rating.comment and rating.comment_state == CommentState.APPROVED:
        return rating.comment
    return None


def my_rating_data(rating, now=None):
    """A Rating as its writer sees it: their own answer and comment, the
    comment's approval state, and whether it is revealed. Not ``about``."""
    if rating is None:
        return None
    revealed = is_revealed(rating, now)
    return {
        "rating_id": rating.pk,
        "order_id": rating.order_id,
        "rated": rating.rated_role,
        "stars": rating.stars,
        "no_opinion": rating.stars is None,
        "comment": rating.comment,
        "comment_state": rating.comment_state or None,
        "given_at": rating.given_at,
        "changed_at": rating.changed_at,
        "revealed": revealed,
        "revealed_at": revealed_at(rating) if revealed else None,
        "can_change": not revealed
        and rating.stars is not None
        and (now or timezone.now()) < rating.window_closes_at,
        **writer_extra(rating, now),
    }


def received_data(rating, now=None):
    """A revealed Rating as the person rated sees it: stars, the comment once
    approved, who wrote it (by role) and what the Order was about."""
    return {
        "rating_id": rating.pk,
        "order_id": rating.order_id,
        "from": from_word(rating),
        "from_role": rating.rater_role,
        "stars": rating.stars,
        "no_opinion": rating.stars is None,
        "comment": shown_comment(rating),
        "revealed_at": revealed_at(rating),
        "about": rating.about,
        # Ticket 39: removed stars, and the Rating Review.
        **received_extra(rating, now),
    }


def received(user, now=None):
    """The revealed Ratings of ``user``, newest revealed first."""
    return (
        Rating.objects.revealed(now)
        .filter(rated=user)
        .select_related("rater", "review")
        .order_by(F("revealed_at").desc(nulls_last=True), "-window_closes_at", "-pk")
    )


def average_of(value):
    return Decimal(value).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def comment_data(rating):
    return {
        "comment": rating.comment,
        "from": from_word(rating),
        "stars": rating.stars,
        "at": revealed_at(rating),
    }


def summaries(user_ids, now=None):
    """``{user_id: summary or None}``: each person's average and count of
    revealed Ratings with stars, with the latest approved comments, or None
    below ``MIN_FOR_AVERAGE``. In two queries, for lists."""
    ids = {pk for pk in user_ids if pk is not None}
    if not ids:
        return {}
    counted = {
        row["rated_id"]: row
        for row in Rating.objects.revealed(now)
        .scored()
        .filter(rated_id__in=ids)
        .order_by()
        .values("rated_id")
        .annotate(average=Avg("stars"), count=Count("pk"))
    }
    shown = [pk for pk, row in counted.items() if row["count"] >= MIN_FOR_AVERAGE]
    comments = {pk: [] for pk in shown}
    if shown:
        latest = (
            Rating.objects.revealed(now)
            .filter(rated_id__in=shown, comment_state=CommentState.APPROVED)
            .exclude(comment="")
            .select_related("rater")
            .annotate(
                place=Window(
                    RowNumber(),
                    partition_by=[F("rated_id")],
                    order_by=[F("comment_changed_at").desc(), F("pk").desc()],
                )
            )
            .filter(place__lte=COMMENTS_BESIDE_AVERAGE)
            .order_by("rated_id", "place")
        )
        for rating in latest:
            comments[rating.rated_id].append(comment_data(rating))
    return {
        pk: {
            "average": average_of(counted[pk]["average"]),
            "count": counted[pk]["count"],
            "comments": comments[pk],
        }
        if pk in comments
        else None
        for pk in ids
    }


def summary_of_user_id(user_id, now=None):
    """One person's summary for others to see, or None (see ``summaries``)."""
    if user_id is None:
        return None
    return summaries([user_id], now).get(user_id)


def own_summary(user, now=None):
    """What a person sees of their own Ratings on their Profile: how many
    revealed Ratings with stars they have and, from ``MIN_FOR_AVERAGE``, the
    average; and every approved comment."""
    scored = Rating.objects.revealed(now).scored().filter(rated=user)
    totals = scored.aggregate(average=Avg("stars"), count=Count("pk"))
    count = totals["count"] or 0
    approved = received(user, now).filter(comment_state=CommentState.APPROVED)
    return {
        "average": average_of(totals["average"]) if count >= MIN_FOR_AVERAGE else None,
        "count": count,
        "shown_from": MIN_FOR_AVERAGE,
        "comments": [comment_data(rating) for rating in approved],
    }


# Ratings to give ------------------------------------------------------------


def completed_orders_of(user, now=None):
    """The Completed v3 Orders ``user`` is on whose window may still be open,
    newest completed first."""
    now = now or timezone.now()
    earliest = now - timedelta(days=RATE_WITHIN_DAYS + 2)
    carried = Delivery.objects.active().filter(mover__user=user).values("order_id")
    return (
        OrderTerms.objects.filter(
            Q(order__buyer=user) | Q(farmer=user) | Q(order_id__in=carried),
            status=OrderTerms.Status.COMPLETED,
            completed_at__gte=earliest,
            order__deleted_at__isnull=True,
        )
        .select_related("order__buyer", "farmer", "crop__crop_type", "crop__farm")
        .select_related("listing")
        .order_by("-completed_at", "-order_id")
    )


def order_ratings_data(terms, user, now=None):
    """The people ``user`` rates on one Order and their answers so far, or
    None if they are not on it."""
    now = now or timezone.now()
    delivery = mover_delivery(terms)
    everyone = parties(terms, delivery)
    mine = party_of(user, everyone)
    if mine is None:
        return None
    given = {
        rating.rated_role: rating
        for rating in Rating.objects.filter(order_id=terms.order_id, rater_role=mine)
    }
    names = OrderNames(terms, viewer=user, mover=delivery.mover if delivery else None)
    open_now = is_open(terms, now)
    people = []
    for party in (Party.FARMER, Party.BUYER, Party.MOVER):
        if party == mine or party not in everyone:
            continue
        rating = given.get(party)
        people.append(
            {
                "rated": party,
                "name": getattr(names, party),
                "rating": my_rating_data(rating, now),
                # A skip ("No opinion") is final (owner decision R19).
                "can_answer": open_now
                and (
                    rating is None
                    or (rating.stars is not None and not is_revealed(rating, now))
                ),
            }
        )
    last_day = rate_by(terms.completed_at) if terms.completed_at else None
    return {
        "order_id": terms.order_id,
        "crop_name": crop_label(terms),
        "quantity_kg": terms.quantity_kg,
        "completed_at": terms.completed_at,
        "rate_by": last_day,
        "open": open_now,
        "people": people,
    }


def to_give(user, now=None):
    """Every Order in its window on which ``user`` can still give or change a
    Rating, newest completed first."""
    now = now or timezone.now()
    items = []
    for terms in completed_orders_of(user, now):
        if not is_open(terms, now):
            continue
        item = order_ratings_data(terms, user, now)
        if item and any(person["can_answer"] for person in item["people"]):
            items.append(item)
    return items


def owed(user, now=None):
    """The Orders in their window on which ``user`` has not answered everyone
    yet (for ticket 40, Ratings Due), newest completed first."""
    return [
        item
        for item in to_give(user, now)
        if any(person["rating"] is None for person in item["people"])
    ]


# Staff ----------------------------------------------------------------------


def staff_ratings(user, limit=50):
    """Everything Staff see of a person's Ratings: the summary (with the
    count even below ``MIN_FOR_AVERAGE``) and every Rating received, hidden
    or not, with its comment, state and what it was about."""
    if user is None:
        return None
    now = timezone.now()
    ratings = list(
        Rating.objects.filter(rated=user).select_related("rater", "review")[:limit]
    )
    for rating in ratings:
        rating.is_revealed = is_revealed(rating, now)
        rating.from_word = from_word(rating)
        rating.rating_review = review_of(rating)
    return {"summary": own_summary(user, now), "ratings": ratings}
