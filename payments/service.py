"""Starting Payments and applying gateway confirmations (ticket 17)."""

import logging
import uuid

from django.db import transaction
from django.utils import timezone

from businesses.models import OrderTerms
from businesses.order_audit import CausedBy
from businesses.order_core import OrderFlowError, locked_terms, payment_total
from businesses.order_flow import (
    awaiting_status,
    check_payable,
    mark_paid,
    problem_open,
)
from shared.audit import log_staff_audit_change

from .events import first_time
from .gateway import GatewayError, get_gateway
from .models import Payment
from .payouts import schedule_farmer_payout

logger = logging.getLogger(__name__)


def live_payments_where(**filters):
    """Pending or succeeded Payments, newest first: an Order's live one is
    the first of its own (at most one, ``uq_one_live_payment_per_order``)."""
    return Payment.objects.filter(
        status__in=(Payment.Status.PENDING, Payment.Status.SUCCEEDED), **filters
    ).order_by("-payment_id")


def live_payment(order_id):
    return live_payments_where(order_id=order_id).first()


def live_payments(order_ids):
    """{order_id: live_payment(order_id)} for a list, in one query
    (performance ticket 05); an Order with none is left out."""
    found = {}
    for payment in live_payments_where(order_id__in=list(order_ids)):
        found.setdefault(payment.order_id, payment)
    return found


def start_payment(buyer, order_id, success_url, failure_url):
    """Return (payment, created) for a GCash Payment of the Buyer's Order.

    A Payment already waiting at the gateway is returned again rather than
    charging twice, unless the amount to pay changed since (Staff settled a
    reported problem, ticket 44). Raises OrderFlowError or GatewayError.
    """
    gateway = get_gateway()  # PaymentsUnavailable before touching anything
    with transaction.atomic():
        terms = locked_terms(order_id, order__buyer=buyer)
        existing = live_payment(order_id)
        # Not paid yet, asked to pay, no Problem waiting (the Order policy).
        check_payable(terms)
        amount = payment_total(terms)
        if existing and existing.checkout_url and existing.amount == amount:
            return existing, False
        if existing:
            # A start that never reached the gateway (it crashed), or one for
            # an amount the Buyer no longer owes; retire it. If it clears
            # anyway, apply_charge_event flags it and completes nothing.
            existing.status = Payment.Status.FAILED
            existing.failure_reason = (
                "Abandoned before reaching the gateway."
                if not existing.checkout_url
                else "The amount to pay changed."
            )
            existing.save(update_fields=["status", "failure_reason", "updated_at"])
        payment = Payment.objects.create(
            order_id=order_id,
            payer=buyer,
            amount=amount,
            gateway=gateway.name,
            reference_id=f"fth-order-{order_id}-{uuid.uuid4().hex[:12]}",
        )
    # Talk to the gateway outside the transaction so no row stays locked
    # while we wait on the network.
    try:
        charge = gateway.create_gcash_charge(
            payment.reference_id, payment.amount, success_url, failure_url
        )
    except GatewayError as error:
        payment.status = Payment.Status.FAILED
        payment.failure_reason = str(error)[:255]
        payment.save(update_fields=["status", "failure_reason", "updated_at"])
        raise
    payment.gateway_reference = charge.gateway_reference
    payment.checkout_url = charge.checkout_url
    payment.save(update_fields=["gateway_reference", "checkout_url", "updated_at"])
    return payment, True


def apply_charge_event(event, gateway_name, payload):
    """Apply one verified gateway confirmation. Returns a short outcome string.

    Each event is stored once (by its id), so a confirmation that arrives
    twice changes nothing the second time.
    """
    with transaction.atomic():
        found = Payment.objects.filter(
            reference_id=event.reference_id, gateway=gateway_name
        ).first()
        if found is None:
            logger.warning("Gateway event for unknown payment %s", event.reference_id)
            return "unknown"
        if not first_time(gateway_name, event.event_id, event.event_type, payload):
            return "duplicate"
        # Same lock order as start_payment: the Order first, then the Payment.
        terms = locked_terms(found.order_id)
        payment = Payment.objects.select_for_update().get(pk=found.pk)
        if payment.gateway_reference and (
            payment.gateway_reference != event.gateway_reference
        ):
            logger.warning("Gateway reference mismatch on payment %s", payment.pk)
            return "mismatch"
        if event.status == "failed":
            if payment.status == Payment.Status.PENDING:
                payment.status = Payment.Status.FAILED
                payment.failure_reason = event.failure_reason or "Payment failed."
                payment.save(update_fields=["status", "failure_reason", "updated_at"])
            return "failed"
        if event.status != "succeeded":
            return "ignored"
        if event.amount != payment.amount or event.currency != payment.currency:
            logger.error(
                "Payment %s confirmed for %s %s, expected %s %s",
                payment.pk,
                event.amount,
                event.currency,
                payment.amount,
                payment.currency,
            )
            return "mismatch"
        if payment.status == Payment.Status.SUCCEEDED:
            return "already"
        payment.paid_at = timezone.now()
        payment.gateway_reference = event.gateway_reference
        if terms.status == awaiting_status(terms):
            # Started before the Buyer reported a Problem (ticket 44), it
            # cleared while the Problem waits for Staff, or after Staff
            # settled it at an amount the Buyer no longer owes. Either way
            # it completes nothing and pays no one: flag it for Staff to sort
            # out by hand (ticket 47) and change nothing else, so the Buyer
            # can still pay whatever Staff settle at.
            reason = None
            if problem_open(terms):
                reason = "Cleared while a reported Problem waited for Staff."
            elif payment.amount != payment_total(terms):
                reason = "Cleared for an amount the Buyer no longer owes."
            if reason:
                payment.status = Payment.Status.FAILED
                payment.needs_attention = True
                payment.failure_reason = reason
                payment.save()
                logger.error("Payment %s cleared but can't pay its Order", payment.pk)
                return "flagged"
        payment.status = Payment.Status.SUCCEEDED
        try:
            with transaction.atomic():
                mark_paid(payment.order_id, payment.reference_id)
                schedule_farmer_payout(payment.order_id)
        except OrderFlowError:
            # Paid at the gateway for an Order that can't be paid any more
            # (withdrawn, cancelled, or already completed by another Payment).
            # Nothing is refunded: Staff sort it out by hand (ADR 0005).
            payment.needs_attention = True
            logger.error("Payment %s arrived for an unpayable Order", payment.pk)
        payment.save()
        return "flagged" if payment.needs_attention else "paid"


@transaction.atomic
def mark_sorted(payment_id, staff_user, note, request=None):
    """Staff have sorted out a flagged Payment by hand (ticket 47): clear its
    flag, with a note of what they did, audited with the Staff member and
    the Order (ticket 37). Changes nothing else.
    Returns the Payment, or None if it isn't flagged."""
    payment = (
        Payment.objects.select_for_update()
        .select_related("payer")
        .filter(pk=payment_id, needs_attention=True)
        .first()
    )
    if payment is None:
        return None
    log_staff_audit_change(
        staff_user=staff_user,
        user=payment.payer,
        action_type="PAYMENT_SORTED_BY_STAFF",
        target_table="PAYMENTS",
        target_id=payment.pk,
        old_values={"needs_attention": True},
        new_values={
            "needs_attention": False,
            "caused_by": CausedBy.STAFF,
            "order_id": payment.order_id,
            "note": note,
        },
        request=request,
    )
    payment.needs_attention = False
    payment.save(update_fields=["needs_attention", "updated_at"])
    return payment


def payment_data(payment):
    if payment is None:
        return None
    return {
        "payment_id": payment.pk,
        "status": payment.status,
        "amount": payment.amount,
        "currency": payment.currency,
        "method": payment.method,
        "checkout_url": payment.checkout_url
        if payment.status == Payment.Status.PENDING
        else None,
        "paid_at": payment.paid_at,
    }


def order_is_v3(order_id):
    return OrderTerms.objects.filter(order_id=order_id).exists()
