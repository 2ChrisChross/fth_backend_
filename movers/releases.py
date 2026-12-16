"""Releases, Strikes and unclaimed Deliveries (ticket 23).

- A Mover may release a Delivery they chose while it is still Paid (not yet
  picked up). It becomes an Open Delivery again. Releasing it less than 24
  hours before the Pickup Date gives the Mover a Strike.
- Staff record a no-show Strike, which also reopens the Delivery.
- An Open Delivery nobody has chosen for 48 hours is flagged to Staff.
- On its Pickup Date, the Buyer of a still-unclaimed Delivery is offered a full
  refund, or switching to Buyer Pickup with the Delivery Fee refunded.
"""

import logging
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Max, OuterRef, Subquery
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone

from businesses.cancellation import Requester, cancel
from businesses.models import OrderStatusChange, OrderTerms
from businesses.order_flow import (
    OrderFlowError,
    _notify,
    crop_label,
    locked_terms,
    payment_total,
)
from payments.refunds import paid_payment, request_refund
from shared.audit import log_staff_audit_change
from shared.models import Order
from shared.notifications import Kind

from .models import Delivery, Strike
from .open_deliveries import open_deliveries
from .trip_progress import leave_trip

logger = logging.getLogger(__name__)
Status = OrderTerms.Status
# Releasing closer than this to the Pickup Date earns a Strike.
LATE_RELEASE = timedelta(hours=24)
# Staff hear about an Open Delivery nobody has chosen for this long.
UNCLAIMED_ALERT = timedelta(hours=48)
REFUND, BUYER_PICKUP = "refund", "buyer_pickup"


def pickup_starts(terms):
    """The start of the Pickup Date, in local time."""
    return timezone.make_aware(datetime.combine(terms.pickup_date, time.min))


def is_late(terms, now=None):
    return (now or timezone.now()) >= pickup_starts(terms) - LATE_RELEASE


def _release(terms, delivery, reason=None, note="", staff_user=None):
    leave_trip(delivery)
    delivery.released_at = timezone.now()
    delivery.save(update_fields=["released_at"])
    strike = None
    if reason:
        strike = Strike.objects.create(
            mover=delivery.mover,
            order_id=terms.order_id,
            reason=reason,
            note=note[:255],
            recorded_by=staff_user,
        )
    name = delivery.mover.mover_name
    title = f"Order #{terms.order_id} needs a new Mover"
    body = (
        f"{name} can no longer carry the {terms.quantity_kg} kg of "
        f"{crop_label(terms)}. It is open for other Movers to choose."
    )
    _notify(terms.order.buyer, Kind.DELIVERY_RELEASED, title, body, terms)
    _notify(terms.farmer, Kind.DELIVERY_RELEASED, title, body, terms)
    return strike


def is_claimed(order_id):
    return Delivery.objects.filter(order_id=order_id, released_at__isnull=True).exists()


def active_delivery(order_id, **filters):
    return (
        Delivery.objects.select_for_update(of=("self",))
        .select_related("mover")
        .filter(order_id=order_id, released_at__isnull=True, **filters)
        .first()
    )


@transaction.atomic
def release(mover, order_id):
    """The Mover gives a chosen Delivery back. Returns the Strike, or None."""
    terms = locked_terms(order_id)
    delivery = active_delivery(order_id, mover=mover)
    if delivery is None:
        raise OrderFlowError("Delivery not found.", status_code=404)
    if terms.status != Status.PAID:
        raise OrderFlowError("A Delivery can't be released once it is picked up.")
    reason = Strike.Reason.LATE_RELEASE if is_late(terms) else None
    return _release(terms, delivery, reason)


@transaction.atomic
def record_no_show(order_id, staff_user, note="", request=None):
    """Staff: the Mover didn't come to the Farm. Strike, and reopen it."""
    terms = locked_terms(order_id)
    delivery = active_delivery(order_id)
    if delivery is None or terms.status != Status.PAID:
        raise OrderFlowError(
            "Only a chosen Delivery that is not yet picked up can be a no-show."
        )
    strike = _release(terms, delivery, Strike.Reason.NO_SHOW, note, staff_user)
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
    """Annotate when each Open Delivery became open: when it was paid, or when
    a Mover last released it."""
    paid_at = (
        OrderStatusChange.objects.filter(
            order_id=OuterRef("order_id"), status=Status.PAID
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
        paid_at=Subquery(paid_at),
        last_released_at=Subquery(released_at),
    ).annotate(open_since=Greatest("paid_at", Coalesce("last_released_at", "paid_at")))


def long_unclaimed(now=None):
    """Open Deliveries nobody has chosen for 48 hours, oldest first."""
    now = now or timezone.now()
    return (
        with_open_since(open_deliveries())
        .filter(open_since__lte=now - UNCLAIMED_ALERT)
        .order_by("open_since")
    )


def alert_unclaimed(now=None):
    """Email Staff once about each Open Delivery that became 48 hours old
    (again, if a Mover released it since the last alert)."""
    now = now or timezone.now()
    due = [
        terms
        for terms in long_unclaimed(now)
        if terms.unclaimed_alerted_at is None
        or terms.unclaimed_alerted_at < terms.open_since
    ]
    if not due:
        return 0
    OrderTerms.objects.filter(order_id__in=[t.order_id for t in due]).update(
        unclaimed_alerted_at=now
    )
    recipients = getattr(settings, "STAFF_ALERT_EMAILS", [])
    if recipients:
        lines = [
            f"- Order #{t.order_id}: {t.quantity_kg} kg of {crop_label(t)}, "
            f"Pickup Date {t.pickup_date}, open since {t.open_since:%Y-%m-%d %H:%M}"
            for t in due
        ]
        try:
            send_mail(
                f"{len(due)} Open Deliveries unclaimed for 48 hours",
                "No Mover has chosen these Paid Deliveries:\n\n"
                + "\n".join(lines)
                + "\n\nSee Marketplace Orders on the Staff dashboard.",
                settings.DEFAULT_FROM_EMAIL,
                recipients,
            )
        except Exception:
            logger.exception("Could not email Staff about unclaimed Deliveries")
    return len(due)


def offer_unclaimed_choice(now=None):
    """On the Pickup Date, offer the Buyer of each unclaimed Delivery a full
    refund or Buyer Pickup. Each Order is offered once."""
    now = now or timezone.now()
    due = open_deliveries().filter(
        pickup_date__lte=timezone.localdate(now), unclaimed_offered_at__isnull=True
    )
    offered = 0
    for order_id in list(due.values_list("order_id", flat=True)):
        with transaction.atomic():
            try:
                terms = locked_terms(order_id, unclaimed_offered_at__isnull=True)
            except OrderFlowError:
                continue
            if terms.status != Status.PAID or is_claimed(order_id):
                continue
            terms.unclaimed_offered_at = now
            terms.save(update_fields=["unclaimed_offered_at"])
            title = f"No Mover for Order #{terms.order_id}"
            _notify(
                terms.order.buyer,
                Kind.DELIVERY_UNCLAIMED,
                title,
                f"No Mover has chosen the delivery of {terms.quantity_kg} kg of "
                f"{crop_label(terms)}. Choose a full refund, or collect it from "
                f"the Farm yourself and get the ₱{terms.delivery_fee} Delivery Fee "
                "back.",
                terms,
            )
            _notify(
                terms.farmer,
                Kind.DELIVERY_UNCLAIMED,
                title,
                "No Mover has chosen this delivery. The Buyer will choose a "
                "refund or collect it from the Farm.",
                terms,
            )
            offered += 1
    return offered


@transaction.atomic
def choose_after_unclaimed(buyer, order_id, choice):
    """The Buyer's answer to the Pickup Date offer."""
    terms = locked_terms(order_id, order__buyer=buyer)
    if (
        terms.status != Status.PAID
        or terms.fulfilment != OrderTerms.Fulfilment.MOVER
        or terms.unclaimed_offered_at is None
    ):
        raise OrderFlowError("This Order has no refund or Buyer Pickup choice.")
    if is_claimed(order_id):
        raise OrderFlowError("A Mover has since chosen this Delivery.")
    if choice == REFUND:
        cancel(
            order_id,
            Requester.UNCLAIMED,
            "No Mover chose the Delivery; the Buyer chose a full refund",
            by=buyer,
            role=OrderStatusChange.Role.BUYER,
            order__buyer=buyer,
        )
        return
    fee = terms.delivery_fee
    terms.fulfilment = OrderTerms.Fulfilment.BUYER_PICKUP
    terms.delivery_fee = 0
    terms.distance_km = None
    terms.save(update_fields=["fulfilment", "delivery_fee", "distance_km"])
    Order.objects.filter(pk=order_id).update(total_payment=payment_total(terms))
    payment = paid_payment(order_id)
    if payment and fee > 0:
        request_refund(payment, fee, f"Order #{order_id} switched to Buyer Pickup")
    title = f"Order #{order_id} is now a Buyer Pickup"
    _notify(
        terms.farmer,
        Kind.DELIVERY_UNCLAIMED,
        title,
        f"The Buyer will collect the {terms.quantity_kg} kg of {crop_label(terms)} "
        "from the Farm. Mark it Picked Up when they do.",
        terms,
    )
    _notify(
        buyer,
        Kind.DELIVERY_UNCLAIMED,
        title,
        f"Collect it from the Farm. The ₱{fee} Delivery Fee will be refunded.",
        terms,
    )
