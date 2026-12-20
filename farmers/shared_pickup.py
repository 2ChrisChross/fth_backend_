"""Shared pickup (capstone tickets 12 and 28; GLOSSARY "Shared pickup").

``set_shared_pickup`` is the one place the Farmer's word is changed, used by
``PUT v3/orders/<id>/shared-pickup/`` and by the SMS Commands ``SHARE`` and
``NOSHARE`` (``farmers/sms_commands.py``), so the rule is written once: only
an Accepted Order a Mover carries can be shared, before it is picked up.

``suggest_after_commit`` is called when a Farmer accepts an Order a Mover
carries (the ``delivery_opened`` signal, connected in ``farmers.apps``). Once
the acceptance has committed, it sends ``order.shared_pickup_suggested``
once per Order to the Farmer of every Open Delivery that now has nearby
Farms shipping to the same drop-off area in its window (``pooling_for``'s
count is above 0) and whose Farmer has not said yes: the accepted Order and
the nearby ones it joined. The nudge is honest (never a promise) and gives
counts only, never which Farms.
"""

import logging

from django.db import transaction

from businesses.models import OrderTerms
from movers.consolidation_groups import pooling_for, pooling_partner_terms
from movers.open_deliveries import open_deliveries
from shared.models import Notification
from shared.notifications import Kind, notify

logger = logging.getLogger(__name__)

# The owner's words (grilling Q11): never promise a faster pickup.
SHOWN_FIRST = (
    "Orders open to shared pickup are shown to Movers first, so yours may be "
    "picked up sooner."
)
NOT_SHAREABLE = (
    "Only an accepted Order a Mover carries can be shared, before it is picked up."
)


class NotShareable(Exception):
    """The Order is not an Accepted Order a Mover carries."""


def shareable(terms):
    return (
        terms.status == OrderTerms.Status.ACCEPTED
        and terms.fulfilment == OrderTerms.Fulfilment.MOVER
    )


def set_shared_pickup(terms, open_to_share):
    """Record whether the Farmer of ``terms`` (their own Order) is open to a
    shared pickup. Raises NotShareable."""
    if not shareable(terms):
        raise NotShareable(NOT_SHAREABLE)
    terms.open_to_shared_pickup = open_to_share
    terms.save(update_fields=["open_to_shared_pickup"])
    return terms


def already_suggested(terms):
    return Notification.objects.filter(
        user_id=terms.farmer_id,
        kind=Kind.ORDER_SHARED_PICKUP_SUGGESTED,
        data__order_id=terms.order_id,
    ).exists()


def place(area):
    parts = (area or {}).get("municipality_city"), (area or {}).get("province")
    return ", ".join(part for part in parts if part) or "the same town"


def suggestion_text(pool):
    farms = pool["nearby_farms"]
    who = "1 nearby Farm is" if farms == 1 else f"{farms} nearby Farms are"
    start, end = pool["window_start"], pool["window_end"]
    when = (
        f"on {start:%b} {start.day}"
        if start == end
        else f"between {start:%b} {start.day} and {end:%b} {end.day}"
    )
    kg = format(pool["total_kg"].normalize(), "f")
    return (
        f"{who} shipping {kg} kg to {place(pool['dropoff_area'])} {when}. "
        f"{SHOWN_FIRST} Say yes under Shared pickup on the Order."
    )


def suggest_once(order_id):
    """Nudge the Farmer of the Open Delivery ``order_id`` if it qualifies.
    Returns True when a notification was sent."""
    with transaction.atomic():
        # The lock makes "once per Order" hold when two Orders nearby are
        # accepted at the same moment.
        terms = (
            open_deliveries()
            .select_for_update(of=("self",))
            .select_related("farmer")
            .filter(order_id=order_id)
            .first()
        )
        if terms is None or terms.open_to_shared_pickup or already_suggested(terms):
            return False
        pool = pooling_for(terms)
        if pool is None:
            return False
        notify(
            terms.farmer,
            Kind.ORDER_SHARED_PICKUP_SUGGESTED,
            f"Order #{terms.order_id}: nearby Farms ship the same way",
            suggestion_text(pool),
            {"order_id": terms.order_id, "version": 3},
        )
        return True


def suggest_shared_pickup(order_id):
    """Nudge the accepted Order ``order_id`` and the nearby Open Deliveries
    it now pools with. Returns how many notifications were sent."""
    terms = open_deliveries().filter(order_id=order_id).first()
    if terms is None:
        return 0
    partners = pooling_partner_terms(terms)
    if not partners:
        return 0
    return sum(suggest_once(item.order_id) for item in [terms, *partners])


def suggest_safely(order_id):
    try:
        suggest_shared_pickup(order_id)
    except Exception:
        # A failed nudge never undoes the acceptance that caused it.
        logger.exception("Suggesting a shared pickup for Order %s failed", order_id)


def suggest_after_commit(terms, **kwargs):
    """``delivery_opened`` receiver: nudge once the acceptance commits."""
    order_id = terms.order_id
    transaction.on_commit(lambda: suggest_safely(order_id))
