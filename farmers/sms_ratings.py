"""Ratings Due by text (capstone ticket 41; see GLOSSARY.md: Ratings Due).

Farmers rate and skip with the SMS Commands ``RATE`` and ``SKIP``
(``farmers/sms_commands.py``). This module holds what Ratings Due changes
for them by text:

- ``due_reply``: the text that names the Orders to rate and how. One Order:
  "reply RATE 12 5 (1-5 stars) or SKIP 12"; several: their numbers (as many
  as fit one Text) and SKIP ALL.
- ``command_refused``: the SMS form of a New Commitment's refusal
  (``businesses.new_commitments``, architecture ticket 02). The Listing
  operations behind ``LIST``, ``STOCK``, ``PRICE`` and ``ON`` (architecture
  ticket 12) ask the gate
  themselves; those commands also ask it before sending a code
  (``refuse_if_waiting``), and both get the rate prompt instead of their
  usual reply, as the API answers 403 ``ratings_pending``. Every other
  command runs as usual.
- ``text_ratings_due``: one Text a day to each SMS-only Farmer with Ratings
  Due, from 08:00 Manila, run by ``process_order_deadlines`` just before the
  day-3 ``rating.due`` sweep. A Ratings Due Text is at most one a day per
  Account (``claim_rating_text``): on the day an Order reaches day 3, the
  SMS-only Farmer gets this list, which names it, and not also the day-3
  text. Farmers with the app get only the day-3 text (the rating screen
  opens with the app).
"""

from django.db import transaction
from django.utils import timezone

from businesses.new_commitments import RATINGS_DUE, refusal
from businesses.order_notices import order_values
from businesses.ratings_due import due, due_on, reminder_day
from shared.models import SmsSetting
from shared.notifications import Kind
from shared.sms import send_message
from shared.sms_catalogue import render
from shared.sms_inbound import CommandRefused, Reply
from shared.sms_notifications import (
    chosen_kinds,
    claim_rating_text,
    verified_phone,
)


def order_numbers(order_ids, message_id, language, **values):
    """``items`` for ``message_id``: every Order number if they fit one Text,
    else as many as fit and how many more."""
    numbers = [str(order_id) for order_id in order_ids]
    for shown in range(len(numbers), 0, -1):
        items = ", ".join(numbers[:shown])
        if shown < len(numbers):
            items += f" and {len(numbers) - shown} more"
        # render() cuts what doesn't fit, so a cut list means it is too long.
        if items in render(message_id, language, items=items, **values):
            return items
    return f"{numbers[0]} and {len(numbers) - 1} more"


def due_reply(orders, language, one, many, **values):
    """The Reply naming the Orders with Ratings Due (``ratings_due.due``),
    with catalogue message ``one`` for a single Order, ``many`` for more."""
    if len(orders) == 1:
        return Reply(one, {"order": orders[0]["order_id"], **values})
    ids = [item["order_id"] for item in orders]
    return Reply(many, {"items": order_numbers(ids, many, language)})


def command_refused(refused, language):
    """A New Commitment's refusal (``NewCommitmentRefused``) as the
    CommandRefused that texts it: the rate prompt naming the Orders to rate
    while Ratings Due, else the refusal's own message."""
    if refused.code == RATINGS_DUE:
        reply = due_reply(refused.orders, language, "rating.first", "rating.first_many")
        return CommandRefused(reply.message_id, **reply.values)
    return CommandRefused("reply.not_done", detail=refused.message)


def refuse_if_waiting(sender, commitment):
    """Refuse, before any Confirmation Code is sent, a command for a New
    Commitment the Farmer may not make now."""
    refused = refusal(sender.user, commitment)
    if refused is not None:
        raise command_refused(refused, sender.language)


def text_ratings_due(now=None):
    """Text each SMS-only Farmer with Ratings Due the Orders to rate, once a
    Manila day. Returns how many were texted."""
    now = now or timezone.now()
    today = reminder_day(now)
    if today is None:
        return 0
    farmers = due_on(today).values("farmer_id")
    settings = (
        SmsSetting.objects.filter(user_id__in=farmers, enabled=True, sms_only=True)
        .exclude(rating_texted_on=today)
        .select_related("user")
    )
    return sum(text_farmer(setting, today, now) for setting in settings)


def text_farmer(setting, today, now):
    user = setting.user
    if Kind.RATING_DUE not in chosen_kinds(setting):
        return 0  # the Farmer turned the reminder off
    orders = due(user, now)
    phone = verified_phone(user)
    if not orders or phone is None:
        return 0
    values = {}
    if len(orders) == 1:
        item = orders[0]
        values = {
            **(order_values(item["order_id"]) or {}),
            "date": f"{item['rate_by']:%m/%d}",
        }
    reply = due_reply(
        orders, setting.language, "rating.due", "rating.due_many", **values
    )
    if not claim_rating_text(user, today):
        return 0
    transaction.on_commit(
        lambda: send_message(
            phone, reply.message_id, setting.language, user=user, **reply.values
        )
    )
    return 1
