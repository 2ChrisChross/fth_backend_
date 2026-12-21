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
"""

from datetime import timedelta

from django.db import transaction
from django.db.models import Max, OuterRef, Subquery
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone

from businesses.models import OrderStatusChange, OrderTerms
from businesses.order_audit import CausedBy, audit_order_ended
from businesses.order_core import (
    OrderFlowError,
    crop_label,
    locked_terms,
    notify_order,
    payment_total,
    record,
)
from businesses.order_flow import ANSWER_WITHIN, CANCEL, release_stock
from businesses.party_names import OrderNames, cap, possessive
from businesses.strikes import is_late, strike_mover, strike_notice
from shared.audit import log_staff_audit_change
from shared.models import Order
from shared.notifications import Kind, email_staff, notify

from .deliveries import active_delivery
from .models import Delivery, Strike
from .open_deliveries import open_deliveries
from .ready_loads import announce_after_commit
from .trip_progress import mark_released

Status = OrderTerms.Status
# Staff hear about an Open Delivery nobody has chosen for this long.
UNCHOSEN_ALERT = timedelta(hours=48)
UNANSWERED = "The Buyer didn't answer within 2 days after no Mover chose it"


def _release(terms, delivery, reason=None, note="", staff_user=None):
    mark_released(delivery)
    strike = None
    if reason:
        strike = strike_mover(
            delivery.mover, terms.order_id, reason, note, staff_user=staff_user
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
def release(mover, order_id):
    """The Mover gives a chosen Delivery back. Returns the Strike, or None."""
    terms = locked_terms(order_id)
    delivery = active_delivery(order_id, mover=mover)
    if delivery is None:
        raise OrderFlowError("Delivery not found.", status_code=404)
    if terms.status != Status.ACCEPTED:
        raise OrderFlowError("A Delivery can't be released once it is picked up.")
    reason = Strike.Reason.LATE_RELEASE if is_late(terms) else None
    return _release(terms, delivery, reason)


@transaction.atomic
def record_no_show(order_id, staff_user, note="", request=None):
    """Staff: the Mover didn't come to the Farm. Strike, and reopen it."""
    terms = locked_terms(order_id)
    delivery = active_delivery(order_id)
    if delivery is None or terms.status != Status.ACCEPTED:
        raise OrderFlowError(
            "Only a chosen Delivery that is not yet picked up can be a no-show."
        )
    strike = _release(terms, delivery, Strike.Reason.NO_SHOW, note, staff_user)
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
    )
    return strike


def with_open_since(queryset):
    """Annotate when each Open Delivery became open: when it was accepted, or
    when a Mover last released it."""
    accepted_at = (
        OrderStatusChange.objects.filter(
            order_id=OuterRef("order_id"), status=Status.ACCEPTED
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
    within 2 days: free, no Strike, stock returned. Each Order is locked and
    re-checked, so it is cancelled once. Returns how many were cancelled."""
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
            _cancel_unanswered(terms)
            cancelled += 1
    return cancelled


def _cancel_unanswered(terms):
    before = terms.status
    release_stock(terms)
    record(terms, Status.CANCELLED, None, OrderStatusChange.Role.SYSTEM, UNANSWERED)
    terms.save(update_fields=["status", "stock_held"])
    audit_order_ended(
        terms,
        "ORDER_CANCELLED_UNANSWERED",
        before,
        CausedBy.SYSTEM,
        reason=UNANSWERED,
        strike=False,
    )
    title = f"Order #{terms.order_id} cancelled"
    what = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    notify_order(
        terms.order.buyer,
        Kind.ORDER_CANCELLED,
        title,
        f"No Mover chose the delivery of the {what}, and you didn't choose "
        "within 2 days to cancel or collect it, so it was cancelled. It is "
        "free: nothing was paid, nothing is owed, and you have no Strike.",
        terms,
    )
    notify_order(
        terms.farmer,
        Kind.ORDER_CANCELLED,
        title,
        f"No Mover chose the delivery of the {what} and {OrderNames(terms).buyer} "
        "didn't answer, so the Order was cancelled. The stock is back on your "
        "Crop.",
        terms,
    )


@transaction.atomic
def choose_after_unchosen(buyer, order_id, choice, request=None):
    """The Buyer's answer to the Pickup Date offer (ticket 45). Nothing has
    been paid (ADR 0005), so neither choice moves any money, and cancelling
    gives no Strike: it isn't the Buyer's fault that no Mover came. Either
    choice is audited as the Buyer's doing (ticket 37)."""
    terms = locked_terms(order_id, order__buyer=buyer)
    if (
        terms.status != Status.ACCEPTED
        or terms.fulfilment != OrderTerms.Fulfilment.MOVER
        or terms.unchosen_offered_at is None
    ):
        raise OrderFlowError("This Order has no cancel or Buyer Pickup choice.")
    if is_chosen(order_id):
        raise OrderFlowError("A Mover has since chosen this Delivery.")
    if choice == CANCEL:
        _cancel_unchosen(terms, buyer, request)
    else:
        _switch_to_buyer_pickup(terms, buyer, request)


def _cancel_unchosen(terms, buyer, request=None):
    before = terms.status
    release_stock(terms)
    record(
        terms,
        Status.CANCELLED,
        buyer,
        OrderStatusChange.Role.BUYER,
        "No Mover chose the Delivery; the Buyer cancelled it",
    )
    terms.save(update_fields=["status", "stock_held"])
    audit_order_ended(
        terms,
        "ORDER_CANCELLED_BY_BUYER",
        before,
        CausedBy.BUYER,
        request=request,
        reason="No Mover chose the Delivery",
    )
    title = f"Order #{terms.order_id} cancelled"
    names = OrderNames(terms)
    produce = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    body = (
        f"{cap(possessive(names.buyer))} order of {produce} was cancelled because "
        "no Mover chose its delivery."
    )
    notify_order(
        buyer,
        Kind.ORDER_CANCELLED,
        title,
        f"Your order of {produce} from {names.farmer} was cancelled because no "
        "Mover chose its delivery. Nothing was paid, so nothing is owed.",
        terms,
    )
    notify_order(terms.farmer, Kind.ORDER_CANCELLED, title, body, terms)


def _switch_to_buyer_pickup(terms, buyer, request=None):
    fee, fulfilment = terms.delivery_fee, terms.fulfilment
    terms.fulfilment = OrderTerms.Fulfilment.BUYER_PICKUP
    terms.delivery_fee = 0
    terms.distance_km = None
    terms.travel_minutes = None
    # The 3 days to collect count from now, not from the Pickup Date.
    terms.switched_to_pickup_at = timezone.now()
    terms.save(
        update_fields=[
            "fulfilment",
            "delivery_fee",
            "distance_km",
            "travel_minutes",
            "switched_to_pickup_at",
        ]
    )
    log_staff_audit_change(
        staff_user=None,
        user=buyer,
        action_type="ORDER_SWITCHED_TO_BUYER_PICKUP",
        target_table="ORDER_TERMS",
        target_id=terms.order_id,
        old_values={"fulfilment": fulfilment, "delivery_fee": str(fee)},
        new_values={
            "fulfilment": terms.fulfilment,
            "delivery_fee": "0.00",
            "caused_by": CausedBy.BUYER,
            "reason": "No Mover chose the Delivery",
        },
        request=request,
    )
    Order.objects.filter(pk=terms.order_id).update(total_payment=payment_total(terms))
    title = f"Order #{terms.order_id} is now a Buyer Pickup"
    notify_order(
        terms.farmer,
        Kind.DELIVERY_UNCHOSEN,
        title,
        f"{cap(OrderNames(terms).buyer)} will collect the {terms.quantity_kg} kg of "
        f"{crop_label(terms)} from the Farm. Mark it Picked Up when they do.",
        terms,
    )
    notify_order(
        buyer,
        Kind.DELIVERY_UNCHOSEN,
        title,
        f"Collect it from the Farm within 3 days after today. You no longer "
        f"pay the ₱{fee} Delivery Fee.",
        terms,
    )
