"""Ratings Due (capstone ticket 40; see GLOSSARY.md: Ratings Due).

From day 3 after an Order's completion (Manila days: completed on Dec 20,
due from 00:00 on Dec 23) until the person has answered everyone they rate
on it, with stars or "No opinion", or until its 7 days end (the Rating's
``window_closes_at``, 00:00 in Manila after the last day to rate), the
person has Ratings Due on that Order.

While a person has Ratings Due:

- the rating screen comes first when they open the app or sign in to a
  portal (``GET ratings/due/``);
- they can make no New Commitment: each one's operation asks
  ``new_commitments.gate`` (architecture ticket 02), and the API answers 403
  ``ratings_pending``. Work already under way, paying, Payouts, Problems,
  reviews, messages, notifications, the Profile and giving Ratings never ask
  it.

On day 3 each person who still owes a Rating on the Order is sent
``rating.due`` once (``remind_due``, run by ``process_order_deadlines``).

A skip answers everyone not yet answered on an Order with "No opinion". It
is final, and like any answer it reveals the other person's Rating.

Staff are never Accounts, so they never have Ratings Due.
"""

from datetime import datetime, time, timedelta

from django.db import transaction
from django.utils import timezone

from shared.models import Notification, User
from shared.notifications import Kind, notify

from .models import OrderTerms, Rating
from .order_core import OrderFlowError, locked_terms
from .ratings import (
    MANILA,
    RATE_WITHIN_DAYS,
    answer,
    completed_orders_of,
    is_open,
    manila_day,
    order_ratings_data,
    parties,
    rate_by,
    short_day,
)

# The owner may change this; keep it here only.
DUE_FROM_DAY = 3


def due_since(completed_at):
    """The Manila day an Order completed at ``completed_at`` becomes due."""
    return manila_day(completed_at) + timedelta(days=DUE_FROM_DAY)


def is_account(user):
    """Only Accounts (Farmers, Buyers, Mover Managers) owe Ratings; Staff are
    never Accounts."""
    return isinstance(user, User) and user.deleted_at is None


def due(user, now=None):
    """The Orders on which ``user`` has Ratings Due, newest completed first:
    each as ``ratings.to_give`` gives it (the people to rate and their
    answers so far), with ``due_since``, the Manila day it became due."""
    if not is_account(user):
        return []
    now = now or timezone.now()
    starts = datetime.combine(
        manila_day(now) - timedelta(days=DUE_FROM_DAY - 1), time.min, tzinfo=MANILA
    )
    found = []
    for terms in completed_orders_of(user, now).filter(completed_at__lt=starts):
        if not is_open(terms, now):
            continue
        item = order_ratings_data(terms, user, now)
        if item and any(person["rating"] is None for person in item["people"]):
            found.append({**item, "due_since": due_since(terms.completed_at)})
    return found


def due_data(user, now=None):
    """What ``GET ratings/due/`` answers: ``{"count": n, "orders": [...]}``."""
    orders = due(user, now)
    return {"count": len(orders), "orders": orders}


def has_ratings_due(user, now=None):
    return bool(due(user, now))


# Skipping -------------------------------------------------------------------


def terms_of(order_id):
    return (
        OrderTerms.objects.filter(order_id=order_id, order__deleted_at__isnull=True)
        .select_related("order__buyer", "farmer", "crop__crop_type", "crop__farm")
        .select_related("listing")
        .first()
    )


@transaction.atomic
def skip(user, order_id):
    """Answer everyone ``user`` has not answered yet on an Order with "No
    opinion". Final, and it reveals the other people's Ratings of ``user``
    as any answer does. Returns the Ratings given.

    404 when the user isn't on the Order; 409 once its 7 days have ended or
    before it is Completed (from ``answer``)."""
    terms = terms_of(order_id)
    item = order_ratings_data(terms, user) if terms else None
    if item is None:
        raise OrderFlowError("Order not found.", 404)
    if not item["open"]:
        raise OrderFlowError(
            f"The {RATE_WITHIN_DAYS} days to rate this Order have ended."
        )
    return [
        answer(user, order_id, person["rated"], no_opinion=True)[0]
        for person in item["people"]
        if person["rating"] is None
    ]


@transaction.atomic
def skip_all(user):
    """Skip every Order on which ``user`` has Ratings Due; returns their ids,
    newest completed first."""
    skipped = []
    for item in due(user):
        skip(user, item["order_id"])
        skipped.append(item["order_id"])
    return skipped


# The day-3 reminder --------------------------------------------------------

# Not before this hour in Manila, so nobody is woken by a text at midnight.
REMIND_FROM_HOUR = 8


def remind_due(now=None):
    """Send ``rating.due`` to each person on a Completed Order who reached
    day 3 without answering everyone, once per person and Order. Run by the
    deadlines job (every 15 minutes), from ``REMIND_FROM_HOUR`` in Manila.
    Returns how many were sent."""
    now = now or timezone.now()
    today = reminder_day(now)
    if today is None:
        return 0
    order_ids = due_on(today).values_list("order_id", flat=True)
    return sum(remind_order(order_id, now) for order_id in order_ids)


def reminder_day(now):
    """The Manila day of ``now``, or None before ``REMIND_FROM_HOUR``."""
    local = timezone.localtime(now, MANILA)
    return local.date() if local.hour >= REMIND_FROM_HOUR else None


def due_on(day):
    """The Completed Orders that are between day 3 and the end of their 7
    days on Manila ``day``, so may have Ratings Due on it."""
    reached_day_3 = datetime.combine(
        day - timedelta(days=DUE_FROM_DAY - 1), time.min, tzinfo=MANILA
    )
    still_open = datetime.combine(
        day - timedelta(days=RATE_WITHIN_DAYS), time.min, tzinfo=MANILA
    )
    return OrderTerms.objects.filter(
        status=OrderTerms.Status.COMPLETED,
        completed_at__gte=still_open,
        completed_at__lt=reached_day_3,
        order__deleted_at__isnull=True,
    )


@transaction.atomic
def remind_order(order_id, now):
    """``rating.due`` for one Order, under its lock so that two runs at once
    send it only once."""
    terms = locked_terms(order_id)
    if not is_open(terms, now):
        return 0
    everyone = parties(terms)
    answered = set(
        Rating.objects.filter(order_id=order_id).values_list("rater_role", "rated_role")
    )
    reminded = set(
        Notification.objects.filter(
            kind=Kind.RATING_DUE, data__order_id=order_id
        ).values_list("user_id", flat=True)
    )
    last_day = rate_by(terms.completed_at)
    sent = 0
    for party, user in everyone.items():
        if user.pk in reminded or not is_account(user):
            continue
        if all((party, other) in answered for other in everyone if other != party):
            continue
        notify(
            user,
            Kind.RATING_DUE,
            "Rate your Orders to keep using Farm to Home",
            f"Order #{order_id} is waiting for your Rating. Rate it or skip it "
            f"by {short_day(last_day)}.",
            {"order_id": order_id, "version": 3, "rate_by": last_day.isoformat()},
        )
        sent += 1
    return sent
