"""The payment window (ticket 43; see GLOSSARY.md: Order Status, Strike).

The Buyer has 24 hours from the Payment request (``payment_requested_at``,
tickets 39-40) to pay, and is reminded once 4 hours before they run out.
When they run out, the Order is overdue: the Buyer gets one Strike and can't
propose new Orders until they pay, Staff are alerted, and the Order stays
Arrived (or Picked Up for a Buyer Pickup) so a late Payment still completes
it. A reported problem pauses the window.

The scheduled command runs the sweeps; each Order is locked with SKIP LOCKED
in its own transaction and re-checked, and a timestamp records that it was
handled, so running twice reminds, strikes and alerts once. Each sweep works
to the ``now`` it is given. Closing an overdue Order as Unpaid is an ending
of the Order lifecycle (``order_flow.close_unpaid``, architecture ticket 03);
lifting the block it puts on the Buyer stays here.
"""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from payments.models import Payment
from shared.audit import log_staff_audit_change
from shared.notifications import Kind, email_staff

from .models import BuyerStrike, OrderTerms
from .order_audit import CausedBy
from .order_core import (
    OrderFlowError,
    crop_label,
    locked_terms,
    notify_order,
    payment_total,
)
from .order_flow import TERMS_RELATED, awaiting_payment
from .order_policy import (
    PAYMENT_IN_PROGRESS,
    PAYMENT_WINDOW,
    STAFF,
    Viewer,
    require,
)
from .strike_review import strike_notice
from .strikes import strike_buyer

Status = OrderTerms.Status
# The Buyer is reminded this long before their 24 hours run out.
REMINDER_BEFORE = timedelta(hours=4)
# A Payment the Buyer started within PAYMENT_IN_PROGRESS (1 hour,
# ``order_policy``) may still clear; an older pending one was abandoned.


def payment_in_progress(order_id):
    """True while a Payment the Buyer started in the last hour is pending at
    the gateway and may still clear: ``order_policy.payment_in_progress``
    asked of the database. While it holds, Staff can't cancel the Order or
    close it as Unpaid, and the Buyer can't report a Problem (the Order
    policy decides those). An abandoned checkout stops nobody for long."""
    return Payment.objects.filter(
        order_id=order_id,
        status=Payment.Status.PENDING,
        created_at__gt=timezone.now() - PAYMENT_IN_PROGRESS,
    ).exists()


def _lock(order_id, **filters):
    """Lock an Order still matching ``filters``, or None if it no longer does
    or another run holds it."""
    return (
        awaiting_payment()
        .select_for_update(of=("self",), skip_locked=True)
        .select_related(*TERMS_RELATED, "order__buyer", "farmer")
        .filter(order_id=order_id, **filters)
        .first()
    )


def _each(filters, handle):
    """Run ``handle(terms)`` once for each Order matching ``filters``, each in
    its own transaction. Returns the Orders handled."""
    handled = []
    due = awaiting_payment().filter(**filters).values_list("order_id", flat=True)
    for order_id in list(due):
        with transaction.atomic():
            terms = _lock(order_id, **filters)
            if terms is None:
                continue
            handle(terms)
            handled.append(terms)
    return handled


def remind_due_payments(now=None):
    """Remind each Buyer once, 4 hours before their 24 hours to pay run out.
    Returns how many were reminded."""
    now = now or timezone.now()
    filters = {
        "payment_reminded_at__isnull": True,
        "payment_requested_at__lte": now - (PAYMENT_WINDOW - REMINDER_BEFORE),
        "payment_requested_at__gt": now - PAYMENT_WINDOW,
    }

    def remind(terms):
        terms.payment_reminded_at = now
        terms.save(update_fields=["payment_reminded_at"])
        pay_by = timezone.localtime(terms.payment_requested_at + PAYMENT_WINDOW)
        notify_order(
            terms.order.buyer,
            Kind.ORDER_PAYMENT_REMINDER,
            f"Pay for Order #{terms.order_id} by {pay_by:%Y-%m-%d %H:%M}",
            f"You have not paid ₱{payment_total(terms)} for your "
            f"{terms.quantity_kg} kg of {crop_label(terms)} yet. Pay with GCash "
            f"from your Orders by {pay_by:%Y-%m-%d %H:%M}.",
            terms,
        )

    return len(_each(filters, remind))


def flag_overdue_payments(now=None):
    """When the 24 hours run out: one Strike for the Buyer, who is told they
    can't propose new Orders until they pay, and one Staff alert per Order.
    The Order stays open to a late Payment. Returns how many were flagged."""
    now = now or timezone.now()
    filters = {
        "payment_overdue_at__isnull": True,
        "payment_requested_at__lte": now - PAYMENT_WINDOW,
    }

    def flag(terms):
        terms.payment_overdue_at = now
        terms.save(update_fields=["payment_overdue_at"])
        strike_buyer(terms, BuyerStrike.Reason.LATE_PAYMENT, now=now)
        notify_order(
            terms.order.buyer,
            Kind.ORDER_PAYMENT_OVERDUE,
            f"Payment for Order #{terms.order_id} is overdue",
            f"You did not pay ₱{payment_total(terms)} within 24 hours, so a "
            "Strike was recorded against your Account. Pay with GCash from your "
            "Orders; until you do, you can't propose new Orders."
            + strike_notice(BuyerStrike.Reason.LATE_PAYMENT),
            terms,
        )

    overdue = _each(filters, flag)
    if overdue:
        alert_staff(overdue)
    return len(overdue)


def alert_staff(overdue):
    """Email Staff the Orders whose payment window just ran out."""
    lines = [
        f"- Order #{t.order_id}: {t.order.buyer.username} owes "
        f"₱{payment_total(t)} for {t.quantity_kg} kg of {crop_label(t)}, asked "
        f"{timezone.localtime(t.payment_requested_at):%Y-%m-%d %H:%M}"
        for t in overdue
    ]
    email_staff(
        f"{len(overdue)} Order(s) not paid within 24 hours",
        "These Buyers did not pay within 24 hours of the Payment request. "
        "Chase them; if they never pay, close the Order as Unpaid.\n\n"
        + "\n".join(lines)
        + "\n\nSee Marketplace Orders on the Staff dashboard.",
        "Could not email Staff about overdue Payments",
    )


def overdue_orders():
    """Orders still unpaid after their 24 hours ran out, oldest first: what
    Staff chase, and may close as Unpaid."""
    return (
        awaiting_payment()
        .filter(payment_overdue_at__isnull=False)
        .select_related(*TERMS_RELATED, "order__buyer", "farmer")
        .order_by("payment_requested_at", "order_id")
    )


@transaction.atomic
def lift_unpaid_block(order_id, staff_user, note, request=None, viewer=None, now=None):
    """Staff let the Buyer of an Order closed as Unpaid propose new Orders
    again (decision of 2026-12-17). A note is required and the change is
    audited. The Order stays Unpaid. ``viewer`` says whether this Staff
    member may (the dashboard passes it; by default they may). Returns the
    Order."""
    note = (note or "").strip()[:255]
    if not note:
        raise OrderFlowError("Give a reason for lifting the block.", 400)
    now = now or timezone.now()
    terms = locked_terms(order_id)
    require(terms, viewer or Viewer(STAFF, can_lift_block=True), "lift_block", now)
    terms.unpaid_block_lifted_at = now
    terms.save(update_fields=["unpaid_block_lifted_at"])
    log_staff_audit_change(
        staff_user=staff_user,
        user=terms.order.buyer,
        action_type="BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF",
        target_table="ORDER_TERMS",
        target_id=order_id,
        old_values={"unpaid_block_lifted_at": None},
        new_values={
            "unpaid_block_lifted_at": terms.unpaid_block_lifted_at.isoformat(),
            "caused_by": CausedBy.STAFF,
            "note": note,
        },
        request=request,
        now=now,
    )
    return terms
