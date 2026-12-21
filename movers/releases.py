"""Releases, Strikes and unchosen Deliveries (ticket 23).

- A Mover may release a Delivery they chose while it is still Accepted (not
  yet picked up; ticket 40). It becomes an Open Delivery again. Releasing it
  less than 24 hours before the Pickup Date gives the Mover a Strike.
- Staff record a no-show Strike, which also reopens the Delivery; the
  Mover is told, and may ask for a Strike Review (architecture ticket 07).
- Strikes are given through the Strike module, ``businesses.strikes``.
- An Open Delivery nobody has chosen for 48 hours is flagged to Staff.
- On its Pickup Date, the Buyer of a still-unchosen Delivery is offered
  cancelling (free, no Strike), or switching to Buyer Pickup with no Delivery
  Fee. Nothing has been paid (ADR 0005), so neither moves any money
  (ticket 45). From the offer on, Movers no longer see it.
- Switching gives the Buyer the day of the switch and 3 more to collect
  (``businesses.lapses``), however late it comes.
- A Buyer who hasn't answered 2 days after the offer has the Order
  cancelled for them: free, no Strike, stock returned, audited as the
  system's doing (decision of 2026-12-17).

The Buyer's answer (``order_flow.choose_after_unchosen``) and the
cancelling of an unanswered offer (``order_flow.cancel_unanswered_offer``)
are the Order lifecycle's (architecture ticket 03); the sweeps here find the
Orders due at the ``now`` they are given and hand each over.
"""

from datetime import timedelta

from django.db import transaction
from django.db.models import Max, OuterRef, Subquery
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone

from businesses.models import OrderStatusChange, OrderTerms
from businesses.order_core import (
    OrderFlowError,
    crop_label,
    locked_terms,
    notify_order,
)
from businesses.order_flow import cancel_unanswered_offer
from businesses.order_policy import (
    ANSWER_WITHIN,
    MOVER,
    STAFF,
    Facts,
    Viewer,
    require,
)
from businesses.party_names import OrderNames, cap
from businesses.strikes import is_late, strike_mover, strike_notice
from shared.audit import log_staff_audit_change
from shared.notifications import Kind, email_staff, notify

from .deliveries import active_delivery
from .models import Delivery, Strike
from .open_deliveries import open_deliveries
from .ready_loads import announce_after_commit
from .trip_progress import mark_released

Status = OrderTerms.Status
# Staff hear about an Open Delivery nobody has chosen for this long.
UNCHOSEN_ALERT = timedelta(hours=48)


def _release(terms, delivery, now, reason=None, note="", staff_user=None):
    mark_released(delivery, now)
    strike = None
    if reason:
        strike = strike_mover(
            delivery.mover,
            terms.order_id,
            reason,
            note,
            staff_user=staff_user,
            now=now,
        )
    name = delivery.mover.mover_name
    title = f"Order #{terms.order_id} needs a new Mover"
    body = (
        f"{name} can no longer carry the {terms.quantity_kg} kg of "
        f"{crop_label(terms)}. It is open for other Movers to choose."
    )
    notify_order(terms.order.buyer, Kind.DELIVERY_RELEASED, title, body, terms)
    notify_order(terms.farmer, Kind.DELIVERY_RELEASED, title, body, terms)
    # Open again, it may complete a Ready Load (capstone ticket 11).
    announce_after_commit()
    return strike


def is_chosen(order_id):
    return Delivery.objects.active().filter(order_id=order_id).exists()


@transaction.atomic
def release(mover, order_id, now=None):
    """The Mover gives a chosen Delivery back. Returns the Strike, or None."""
    now = now or timezone.now()
    terms = locked_terms(order_id)
    delivery = active_delivery(order_id, mover=mover)
    facts = Facts(
        delivery_mover_id=delivery.mover_id if delivery else None,
        delivery_trip_id=delivery.trip_id if delivery else None,
    )
    # Before pickup only; late gives a Strike (``order_policy.mover_give_back``).
    require(terms, Viewer(MOVER, mover_id=mover.pk), "give_back", now, facts)
    reason = Strike.Reason.LATE_RELEASE if is_late(terms, now) else None
    return _release(terms, delivery, now, reason)


@transaction.atomic
def record_no_show(order_id, staff_user, note="", request=None, now=None):
    """Staff: the Mover didn't come to the Farm. Strike, and reopen it."""
    now = now or timezone.now()
    terms = locked_terms(order_id)
    delivery = active_delivery(order_id)
    facts = Facts(delivery_mover_id=delivery.mover_id if delivery else None)
    require(terms, Viewer(STAFF), "record_no_show", now, facts)
    strike = _release(terms, delivery, now, Strike.Reason.NO_SHOW, note, staff_user)
    # The Mover is told, with what to do now and the Strike Review offer
    # (architecture ticket 07), as a Buyer is of a Strike Staff give.
    notify(
        delivery.mover.user,
        Kind.STRIKE_RECORDED,
        f"No-show Strike on Order #{order_id}",
        "Staff recorded that you didn't come to the Farm for this Delivery, so "
        "it is open for other Movers again." + strike_notice(Strike.Reason.NO_SHOW),
        {"strike_id": strike.pk, "order_id": order_id},
    )
    log_staff_audit_change(
        staff_user=staff_user,
        user=delivery.mover.user,
        action_type="MOVER_NO_SHOW_STRIKE",
        target_table="STRIKES",
        target_id=strike.pk,
        new_values={"order_id": order_id, "mover_id": delivery.mover_id, "note": note},
        request=request,
        now=now,
    )
    return strike


def with_open_since(queryset):
    """Annotate when each Open Delivery became open: when it was accepted, or
    when a Mover last released it."""
    accepted_at = (
        OrderStatusChange.objects.filter(
            order_id=OuterRef("order_id"),
            kind=OrderStatusChange.Kind.STATUS,
            status=Status.ACCEPTED,
        )
        .values("order_id")
        .annotate(at=Max("changed_at"))
        .values("at")
    )
    released_at = (
        Delivery.objects.filter(order_id=OuterRef("order_id"))
        .values("order_id")
        .annotate(at=Max("released_at"))
        .values("at")
    )
    return queryset.annotate(
        opened_at=Subquery(accepted_at),
        last_released_at=Subquery(released_at),
    ).annotate(
        open_since=Greatest("opened_at", Coalesce("last_released_at", "opened_at"))
    )


def long_unchosen(now=None):
    """Open Deliveries nobody has chosen for 48 hours, oldest first."""
    now = now or timezone.now()
    return (
        with_open_since(open_deliveries())
        .filter(open_since__lte=now - UNCHOSEN_ALERT)
        .order_by("open_since")
    )


def alert_unchosen(now=None):
    """Email Staff once about each Open Delivery that became 48 hours old
    (again, if a Mover released it since the last alert)."""
    now = now or timezone.now()
    due = [
        terms
        for terms in long_unchosen(now)
        if terms.unchosen_alerted_at is None
        or terms.unchosen_alerted_at < terms.open_since
    ]
    if not due:
        return 0
    OrderTerms.objects.filter(order_id__in=[t.order_id for t in due]).update(
        unchosen_alerted_at=now
    )
    lines = [
        f"- Order #{t.order_id}: {t.quantity_kg} kg of {crop_label(t)}, "
        f"Pickup Date {t.pickup_date}, open since {t.open_since:%Y-%m-%d %H:%M}"
        for t in due
    ]
    email_staff(
        f"{len(due)} Open Deliveries no Mover has chosen for 48 hours",
        "No Mover has chosen these Open Deliveries:\n\n"
        + "\n".join(lines)
        + "\n\nSee Marketplace Orders on the Staff dashboard.",
        "Could not email Staff about unchosen Deliveries",
    )
    return len(due)


def offer_unchosen_choice(now=None):
    """On the Pickup Date, offer the Buyer of each unchosen Delivery
    cancelling or Buyer Pickup. Each Order is offered once."""
    now = now or timezone.now()
    due = open_deliveries().filter(
        pickup_date__lte=timezone.localdate(now), unchosen_offered_at__isnull=True
    )
    offered = 0
    for order_id in list(due.values_list("order_id", flat=True)):
        with transaction.atomic():
            try:
                terms = locked_terms(order_id, unchosen_offered_at__isnull=True)
            except OrderFlowError:
                continue
            if terms.status != Status.ACCEPTED or is_chosen(order_id):
                continue
            terms.unchosen_offered_at = now
            terms.save(update_fields=["unchosen_offered_at"])
            title = f"No Mover for Order #{terms.order_id}"
            notify_order(
                terms.order.buyer,
                Kind.DELIVERY_UNCHOSEN,
                title,
                f"No Mover has chosen the delivery of {terms.quantity_kg} kg of "
                f"{crop_label(terms)}. Cancel it, or collect it from the Farm "
                f"yourself and skip the ₱{terms.delivery_fee} Delivery Fee. "
                "If you don't answer within 2 days, it is cancelled for you, "
                "free of charge.",
                terms,
            )
            notify_order(
                terms.farmer,
                Kind.DELIVERY_UNCHOSEN,
                title,
                f"No Mover has chosen this delivery. {cap(OrderNames(terms).buyer)} "
                "will cancel it or collect it from the Farm.",
                terms,
            )
            offered += 1
    return offered


def unanswered(now=None):
    """Unchosen Deliveries whose Buyer was offered the choice over 2 days
    ago and hasn't answered."""
    now = now or timezone.now()
    return OrderTerms.objects.filter(
        status=Status.ACCEPTED,
        fulfilment=OrderTerms.Fulfilment.MOVER,
        unchosen_offered_at__lte=now - ANSWER_WITHIN,
        order__deleted_at__isnull=True,
    )


def cancel_unanswered(now=None):
    """Cancel each unchosen Delivery whose Buyer didn't answer the offer
    within 2 days, at ``now``: free, no Strike, stock returned (the Order
    lifecycle's ending, ``order_flow.cancel_unanswered_offer``). Each Order
    is locked and re-checked, so it is cancelled once. Returns how many were
    cancelled."""
    now = now or timezone.now()
    cancelled = 0
    for order_id in list(unanswered(now).values_list("order_id", flat=True)):
        with transaction.atomic():
            try:
                terms = locked_terms(
                    order_id,
                    status=Status.ACCEPTED,
                    fulfilment=OrderTerms.Fulfilment.MOVER,
                    unchosen_offered_at__lte=now - ANSWER_WITHIN,
                )
            except OrderFlowError:
                continue  # Answered, withdrawn or cancelled since.
            if is_chosen(order_id):
                continue
            cancel_unanswered_offer(terms, now)
            cancelled += 1
    return cancelled
