"""Payouts (ticket 19): Farm to Home sends Farmers (and, from ticket 22,
whoever carried the Order) their share of a Payment, to their Payout number.

Life of a Payout:

    waiting   (Preorder: until the Crop is Ready for Delivery)
    no_number (the recipient has no Payout number yet; Staff can see it)
    pending -> sending -> sent -> succeeded
                       \\-> failed (Staff can retry)

The gateway is only ever called after the database work has committed. Each
attempt has its own reference, which is also the gateway's idempotency key,
so resending a stalled attempt can never pay twice.
"""

import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from businesses.models import OrderTerms
from businesses.order_flow import crop_label, produce_total
from farmers.crop_stages import crop_is_ready
from shared.audit import log_staff_audit_change
from shared.models import PayoutAccount
from shared.notifications import Kind, notify
from shared.payout_numbers import masked

from .events import first_time
from .gateway import GatewayError, PaymentsUnavailable, get_gateway
from .models import OwedAmount, Payout

logger = logging.getLogger(__name__)
Status = Payout.Status
# A "sending" attempt older than this was interrupted; resend it.
STALE_SENDING = timedelta(minutes=10)


def schedule_farmer_payout(order_id):
    """Create the Farmer's Payout once the Buyer's Payment clears. Call inside
    the transaction that made the Order Paid (or, for a Buyer Pickup paid at
    pickup, Completed); sending happens after commit.

    A Preorder paid first waits for the Crop to be Ready for Delivery; one
    paid on receipt does not, as the Buyer already has the produce."""
    terms = OrderTerms.objects.select_related("crop").get(order_id=order_id)
    waiting = (
        terms.is_preorder
        and terms.status == OrderTerms.Status.PAID
        and not crop_is_ready(terms.crop_id)
    )
    payout, created = Payout.objects.get_or_create(
        order_id=order_id,
        kind=Payout.Kind.FARMER,
        defaults={
            "recipient_id": terms.farmer_id,
            "amount": produce_total(terms),
            "status": Status.WAITING if waiting else Status.PENDING,
        },
    )
    if created and payout.status == Status.PENDING:
        send_after_commit(payout.pk)
    return payout


def schedule_delivery_fee_payout(terms, carried_by):
    """Create the Delivery Fee Payout, to whoever carried the Order, for a
    newly Completed Order (ticket 22). Call inside the transaction that
    completed it; sending happens after commit. Nothing to pay for a Buyer
    Pickup or a zero fee."""
    if carried_by is None or terms.delivery_fee <= 0:
        return None
    payout, created = Payout.objects.get_or_create(
        order_id=terms.order_id,
        kind=Payout.Kind.DELIVERY_FEE,
        defaults={
            "recipient": carried_by,
            "amount": terms.delivery_fee,
            "status": Status.PENDING,
        },
    )
    if created:
        send_after_commit(payout.pk)
    return payout


def send_after_commit(payout_id):
    transaction.on_commit(lambda: send_payout(payout_id))


def holder_name(user):
    name = " ".join(
        part for part in (user.first_name, user.middle_name, user.last_name) if part
    )
    return name or user.username


def describe(payout):
    what = "Delivery Fee" if payout.kind == Payout.Kind.DELIVERY_FEE else "Produce"
    text = f"Farm to Home Order #{payout.order_id} {what}"
    if payout.deducted:
        text += f" less PHP {payout.deducted} owed"
    return text


def deduct_owed(payout):
    """Take what the recipient owes (oldest first) out of a locked Payout
    before its first attempt (ticket 24)."""
    owed = OwedAmount.objects.select_for_update().filter(
        user_id=payout.recipient_id, settled__lt=F("amount")
    )
    for item in owed.order_by("owed_id"):
        if payout.amount <= 0:
            break
        take = min(item.remaining, payout.amount)
        item.settled += take
        item.save(update_fields=["settled"])
        payout.amount -= take
        payout.deducted += take


def send_payout(payout_id, resend=False):
    """Send one pending Payout (or resend a stalled attempt). Returns its status."""
    with transaction.atomic():
        payout = (
            Payout.objects.select_for_update()
            .select_related("recipient")
            .get(pk=payout_id)
        )
        if resend:
            if payout.status != Status.SENDING:
                return payout.status
        elif payout.status != Status.PENDING:
            return payout.status
        account = PayoutAccount.objects.filter(user=payout.recipient).first()
        if account is None:
            payout.status = Status.NO_NUMBER
            notify_missing = not payout.missing_number_notified
            payout.missing_number_notified = True
            payout.save()
            if notify_missing:
                notify(
                    payout.recipient,
                    Kind.PAYOUT_NEEDS_NUMBER,
                    "Add your Payout number",
                    f"₱{payout.amount} for Order #{payout.order_id} is waiting. "
                    "Add your GCash Payout number on your Profile to receive it.",
                    {"order_id": payout.order_id},
                    email=True,
                )
            return payout.status
        try:
            gateway = get_gateway()
        except PaymentsUnavailable as error:
            logger.warning("Payout %s not sent: %s", payout.pk, error)
            return payout.status
        if not resend and payout.attempts == 0:
            deduct_owed(payout)
            if payout.amount == 0:
                # Everything went to what the recipient owed; nothing to send.
                payout.status = Status.SUCCEEDED
                payout.completed_at = timezone.now()
                payout.save()
                return payout.status
        if not resend:
            payout.attempts += 1
            payout.reference_id = f"fth-payout-{payout.pk}-{payout.attempts}"
            payout.gcash_number = account.gcash_number
            payout.status = Status.SENDING
            payout.failure_reason = ""
        payout.sending_at = timezone.now()
        payout.save()
    try:
        result = gateway.send_gcash_payout(
            payout.reference_id,
            payout.amount,
            payout.gcash_number,
            holder_name(payout.recipient),
            describe(payout),
        )
    except GatewayError as error:
        Payout.objects.filter(pk=payout.pk, status=Status.SENDING).update(
            status=Status.FAILED,
            failure_reason=str(error)[:255],
            updated_at=timezone.now(),
        )
        logger.error("Payout %s failed: %s", payout.pk, error)
        return Status.FAILED
    Payout.objects.filter(pk=payout.pk, status=Status.SENDING).update(
        status=Status.SENT,
        gateway_reference=result.gateway_reference,
        updated_at=timezone.now(),
    )
    return Status.SENT


def apply_payout_event(event, gateway_name, payload):
    """Apply one verified Payout confirmation; repeats change nothing."""
    with transaction.atomic():
        payout = (
            Payout.objects.select_for_update()
            .select_related("recipient")
            .filter(reference_id=event.reference_id)
            .first()
        )
        if payout is None:
            logger.warning("Payout event for unknown reference %s", event.reference_id)
            return "unknown"
        if not first_time(gateway_name, event.event_id, "payout", payload):
            return "duplicate"
        if payout.status not in (Status.SENDING, Status.SENT):
            return "already"
        if event.status == "succeeded":
            payout.status = Status.SUCCEEDED
            payout.completed_at = timezone.now()
            payout.gateway_reference = event.gateway_reference
            payout.save()
            notify(
                payout.recipient,
                Kind.PAYOUT_SENT,
                f"Payout for Order #{payout.order_id} sent",
                f"₱{payout.amount} was sent to your GCash "
                f"{masked(payout.gcash_number)}.",
                {"order_id": payout.order_id},
            )
            return "succeeded"
        if event.status == "failed":
            payout.failure_reason = event.failure_reason or "The Payout failed."
            if cancelled_in_flight(payout):
                payout.status = Status.CANCELLED
                payout.save()
                return "cancelled"
            payout.status = Status.FAILED
            payout.save()
            return "failed"
    return "ignored"


def cancelled_in_flight(payout):
    """The Order was cancelled while this Farmer Payout was being sent, so the
    Farmer was recorded as owing it (ticket 24). It failed, so they never got
    the money: take it off what they owe instead of retrying."""
    if payout.kind != Payout.Kind.FARMER:
        return False
    owed = (
        OwedAmount.objects.select_for_update()
        .filter(order_id=payout.order_id, user_id=payout.recipient_id)
        .first()
    )
    if owed is None:
        return False
    owed.amount -= payout.amount
    if owed.amount <= 0:
        owed.delete()
    else:
        owed.settled = min(owed.settled, owed.amount)
        owed.save(update_fields=["amount", "settled"])
    return True


def release(payouts):
    """Move payouts to pending and send them after commit."""
    ids = list(payouts.values_list("pk", flat=True))
    Payout.objects.filter(pk__in=ids).update(
        status=Status.PENDING, updated_at=timezone.now()
    )
    for payout_id in ids:
        send_after_commit(payout_id)
    return len(ids)


@transaction.atomic
def release_ready_preorders(crop_id=None):
    """Send Preorder Payouts whose Crop is now Ready for Delivery."""
    waiting = Payout.objects.select_for_update(of=("self",)).filter(
        status=Status.WAITING
    )
    if crop_id is not None:
        waiting = waiting.filter(order__terms__crop_id=crop_id)
    ready = [
        payout.pk
        for payout in waiting.select_related("order__terms")
        if crop_is_ready(payout.order.terms.crop_id)
    ]
    return release(Payout.objects.filter(pk__in=ready))


@transaction.atomic
def release_numbered(user=None):
    """Send Payouts that were blocked only for want of a Payout number."""
    blocked = Payout.objects.select_for_update(of=("self",)).filter(
        status=Status.NO_NUMBER,
        recipient__payout_account__isnull=False,
    )
    if user is not None:
        blocked = blocked.filter(recipient=user)
    return release(blocked)


@transaction.atomic
def retry_payout(payout_id, staff_user, request=None):
    """Staff retry a failed Payout. Returns the Payout, or None if not failed."""
    payout = Payout.objects.select_for_update().filter(pk=payout_id).first()
    if payout is None or payout.status != Status.FAILED:
        return None
    log_staff_audit_change(
        staff_user=staff_user,
        user=payout.recipient,
        action_type="PAYOUT_RETRIED",
        target_table="PAYOUTS",
        target_id=payout.pk,
        old_values={"status": payout.status, "failure_reason": payout.failure_reason},
        new_values={"status": Status.PENDING},
        request=request,
    )
    payout.status = Status.PENDING
    payout.save(update_fields=["status", "updated_at"])
    send_after_commit(payout.pk)
    return payout


def process_payouts(now=None):
    """The scheduled sweep: release ready Preorders and newly numbered
    recipients, send anything pending, resend interrupted attempts."""
    now = now or timezone.now()
    released = release_ready_preorders() + release_numbered()
    pending = list(
        Payout.objects.filter(status=Status.PENDING).values_list("pk", flat=True)
    )
    for payout_id in pending:
        send_payout(payout_id)
    stalled = list(
        Payout.objects.filter(
            status=Status.SENDING, sending_at__lte=now - STALE_SENDING
        ).values_list("pk", flat=True)
    )
    for payout_id in stalled:
        send_payout(payout_id, resend=True)
    return {"released": released, "sent": len(pending), "resent": len(stalled)}


def payout_summary(payout):
    terms = getattr(payout.order, "terms", None)
    return f"{terms.quantity_kg} kg of {crop_label(terms)}" if terms else ""
