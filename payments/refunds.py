"""Refunds (tickets 23-24): money sent back to a Buyer through the payment
layer.

Life of a Refund:

    pending -> sending -> sent -> succeeded
                       \\-> failed (Staff can retry)

As with Payouts, the gateway is only called after the database work has
committed, and each attempt's reference is its idempotency key.
"""

import logging
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from shared.audit import log_staff_audit_change
from shared.notifications import Kind, notify

from .events import first_time
from .gateway import GatewayError, PaymentsUnavailable, get_gateway
from .models import Payment, Refund

logger = logging.getLogger(__name__)
Status = Refund.Status
STALE_SENDING = timedelta(minutes=10)


def paid_payment(order_id):
    """The Order's cleared Payment, or None."""
    return (
        Payment.objects.filter(order_id=order_id, status=Payment.Status.SUCCEEDED)
        .order_by("-payment_id")
        .first()
    )


def refundable(payment):
    """What is left of a Payment after earlier refunds (failed ones aside)."""
    taken = payment.refunds.exclude(status=Status.FAILED).aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0")
    return payment.amount - taken


def request_refund(payment, amount, reason, staff_user=None):
    """Queue a refund of up to what is left of the Payment; sent after commit.
    Call inside a transaction. Returns the Refund, or None if nothing to do."""
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    amount = min(Decimal(amount), refundable(payment))
    if amount <= 0:
        return None
    refund = Refund.objects.create(
        payment=payment,
        order_id=payment.order_id,
        amount=amount,
        reason=reason[:255],
        requested_by=staff_user,
    )
    if payment.needs_refund:
        payment.needs_refund = False
        payment.save(update_fields=["needs_refund", "updated_at"])
    transaction.on_commit(lambda: send_refund(refund.pk))
    return refund


def send_refund(refund_id, resend=False):
    """Send one pending Refund (or resend a stalled attempt). Returns its status."""
    with transaction.atomic():
        refund = (
            Refund.objects.select_for_update(of=("self",))
            .select_related("payment")
            .get(pk=refund_id)
        )
        if resend:
            if refund.status != Status.SENDING:
                return refund.status
        elif refund.status != Status.PENDING:
            return refund.status
        try:
            gateway = get_gateway()
        except PaymentsUnavailable as error:
            logger.warning("Refund %s not sent: %s", refund.pk, error)
            return refund.status
        if not resend:
            refund.attempts += 1
            refund.reference_id = f"fth-refund-{refund.pk}-{refund.attempts}"
            refund.status = Status.SENDING
            refund.failure_reason = ""
        refund.sending_at = timezone.now()
        refund.save()
    try:
        result = gateway.refund_gcash_charge(
            refund.payment.gateway_reference,
            refund.reference_id,
            refund.amount,
            refund.reason,
        )
    except GatewayError as error:
        Refund.objects.filter(pk=refund.pk, status=Status.SENDING).update(
            status=Status.FAILED,
            failure_reason=str(error)[:255],
            updated_at=timezone.now(),
        )
        logger.error("Refund %s failed: %s", refund.pk, error)
        return Status.FAILED
    Refund.objects.filter(pk=refund.pk, status=Status.SENDING).update(
        status=Status.SENT,
        gateway_reference=result.gateway_reference,
        updated_at=timezone.now(),
    )
    if result.status == "succeeded":
        with transaction.atomic():
            refund = Refund.objects.select_for_update().get(pk=refund.pk)
            succeed(refund, result.gateway_reference)
        return Status.SUCCEEDED
    return Status.SENT


def succeed(refund, gateway_reference):
    refund.status = Status.SUCCEEDED
    refund.gateway_reference = gateway_reference
    refund.completed_at = timezone.now()
    refund.save()
    notify(
        refund.payment.payer,
        Kind.REFUND_SENT,
        f"Refund for Order #{refund.order_id} sent",
        f"₱{refund.amount} was refunded to your GCash.",
        {"order_id": refund.order_id, "version": 3},
        email=True,
    )


def apply_refund_event(event, gateway_name, payload):
    """Apply one verified refund confirmation; repeats change nothing."""
    with transaction.atomic():
        # Matched by the gateway's refund id, which we save when the refund
        # call returns. A confirmation that beats it is "unknown" and is not
        # remembered, so the gateway's retry is applied.
        refund = (
            Refund.objects.select_for_update(of=("self",))
            .select_related("payment__payer")
            .filter(gateway_reference=event.gateway_reference)
            .first()
        )
        if refund is None:
            logger.warning("Refund event for unknown id %s", event.gateway_reference)
            return "unknown"
        if not first_time(gateway_name, event.event_id, "refund", payload):
            return "duplicate"
        if refund.status not in (Status.SENDING, Status.SENT):
            return "already"
        if event.status == "succeeded":
            succeed(refund, event.gateway_reference)
            return "succeeded"
        if event.status == "failed":
            refund.status = Status.FAILED
            refund.failure_reason = event.failure_reason or "The refund failed."
            refund.save()
            return "failed"
    return "ignored"


@transaction.atomic
def retry_refund(refund_id, staff_user, request=None):
    """Staff retry a failed Refund. Returns it, or None if it isn't failed."""
    refund = (
        Refund.objects.select_for_update(of=("self",))
        .select_related("payment__payer")
        .filter(pk=refund_id)
        .first()
    )
    if refund is None or refund.status != Status.FAILED:
        return None
    log_staff_audit_change(
        staff_user=staff_user,
        user=refund.payment.payer,
        action_type="REFUND_RETRIED",
        target_table="REFUNDS",
        target_id=refund.pk,
        old_values={"status": refund.status, "failure_reason": refund.failure_reason},
        new_values={"status": Status.PENDING},
        request=request,
    )
    refund.status = Status.PENDING
    refund.save(update_fields=["status", "updated_at"])
    transaction.on_commit(lambda: send_refund(refund.pk))
    return refund


def process_refunds(now=None):
    """The scheduled sweep: send pending Refunds, resend interrupted ones."""
    now = now or timezone.now()
    pending = list(
        Refund.objects.filter(status=Status.PENDING).values_list("pk", flat=True)
    )
    for refund_id in pending:
        send_refund(refund_id)
    stalled = list(
        Refund.objects.filter(
            status=Status.SENDING, sending_at__lte=now - STALE_SENDING
        ).values_list("pk", flat=True)
    )
    for refund_id in stalled:
        send_refund(refund_id, resend=True)
    return {"sent": len(pending), "resent": len(stalled)}
