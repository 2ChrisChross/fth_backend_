"""Payout numbers (ticket 18).

A Farmer or Mover Manager gives one GCash number for their Payouts. The first
number takes effect at once. A later change waits for Staff approval, and
Payouts keep going to the old number until then. The Account is notified of
every request and its outcome, and every review is audited.
"""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from farmers.authentication import FarmerJWTAuthentication

from .account_api import MoverAuthentication
from .audit import log_staff_audit_change
from .models import PayoutAccount, PayoutNumberChange
from .notifications import Kind, notify
from .phones import normalize_phone

GCASH_HINT = "Enter a GCash mobile number, such as 0917 123 4567."


class ReviewError(Exception):
    pass


def gcash_number(value):
    """The +639XXXXXXXXX form of a PH mobile number, or None."""
    number = normalize_phone(value or "")
    if isinstance(number, str) and number.startswith("+639") and len(number) == 13:
        return number
    return None


def pending_change(user):
    return (
        PayoutNumberChange.objects.filter(
            user=user, status=PayoutNumberChange.Status.PENDING
        )
        .order_by("-requested_at")
        .first()
    )


def payout_number_data(user):
    account = PayoutAccount.objects.filter(user=user).first()
    change = pending_change(user)
    return {
        "gcash_number": account.gcash_number if account else None,
        "pending_change": (
            {"gcash_number": change.new_number, "requested_at": change.requested_at}
            if change
            else None
        ),
    }


def set_payout_number(user, number):
    """Set the first number, or ask Staff to approve a change.

    Returns "set", "unchanged" or "requested".
    """
    with transaction.atomic():
        # Lock the Account row so two requests can't both be "first".
        type(user).objects.select_for_update().filter(pk=user.pk).first()
        account = PayoutAccount.objects.filter(user=user).first()
        if account is None:
            PayoutAccount.objects.create(user=user, gcash_number=number)
            # Payouts that were waiting for a number can go now (ticket 19).
            from payments.payouts import release_numbered

            release_numbered(user)
            return "set"
        waiting = pending_change(user)
        if account.gcash_number == number:
            # Asking for the current number again withdraws a pending change.
            if waiting:
                waiting.status = PayoutNumberChange.Status.CANCELLED
                waiting.save(update_fields=["status"])
            return "unchanged"
        if waiting and waiting.new_number == number:
            return "requested"
        if waiting:
            waiting.status = PayoutNumberChange.Status.CANCELLED
            waiting.save(update_fields=["status"])
        PayoutNumberChange.objects.create(
            user=user, old_number=account.gcash_number, new_number=number
        )
    notify(
        user,
        Kind.PAYOUT_NUMBER_REQUESTED,
        "Payout number change requested",
        f"Payouts will go to {masked(number)} once Staff approve the change. "
        f"Until then they go to {masked(account.gcash_number)}.",
        email=True,
    )
    return "requested"


def masked(number):
    return f"•••• {number[-4:]}" if number else "-"


def review_payout_number_change(change_id, staff_user, action, reason="", request=None):
    """Approve or reject a pending change. Raises ReviewError on bad input."""
    if action not in ("approve", "reject"):
        raise ReviewError("Choose approve or reject.")
    reason = (reason or "").strip()
    if action == "reject" and not reason:
        raise ReviewError("Give a reason for rejecting the change.")
    with transaction.atomic():
        change = get_object_or_404(
            PayoutNumberChange.objects.select_for_update().select_related("user"),
            pk=change_id,
        )
        if change.status != PayoutNumberChange.Status.PENDING:
            raise ReviewError("This change has already been handled.")
        change.status = (
            PayoutNumberChange.Status.APPROVED
            if action == "approve"
            else PayoutNumberChange.Status.REJECTED
        )
        change.reviewed_at = timezone.now()
        change.reviewed_by = staff_user
        change.review_reason = reason
        change.save()
        if action == "approve":
            PayoutAccount.objects.update_or_create(
                user=change.user, defaults={"gcash_number": change.new_number}
            )
        log_staff_audit_change(
            staff_user=staff_user,
            user=change.user,
            action_type=(
                "PAYOUT_NUMBER_APPROVED"
                if action == "approve"
                else "PAYOUT_NUMBER_REJECTED"
            ),
            target_table="PAYOUT_NUMBER_CHANGES",
            target_id=change.pk,
            old_values={"gcash_number": change.old_number},
            new_values={"gcash_number": change.new_number, "reason": reason},
            request=request,
        )
    if action == "approve":
        notify(
            change.user,
            Kind.PAYOUT_NUMBER_APPROVED,
            "Payout number changed",
            f"Payouts now go to {masked(change.new_number)}.",
            email=True,
        )
    else:
        notify(
            change.user,
            Kind.PAYOUT_NUMBER_REJECTED,
            "Payout number change rejected",
            f"Payouts still go to {masked(change.old_number)}. Reason: {reason}",
            email=True,
        )
    return change


class PayoutNumberSerializer(serializers.Serializer):
    gcash_number = serializers.CharField(max_length=32)

    def validate_gcash_number(self, value):
        number = gcash_number(value)
        if number is None:
            raise serializers.ValidationError(GCASH_HINT)
        return number


class PayoutNumberView(APIView):
    """GET or PUT the caller's Payout number. Mount FarmerPayoutNumberView or
    MoverPayoutNumberView; Buyers have no such route. This base authenticates
    nobody, so mounted on its own it refuses every request."""

    authentication_classes = []
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(payout_number_data(request.user))

    def put(self, request):
        serializer = PayoutNumberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        outcome = set_payout_number(
            request.user, serializer.validated_data["gcash_number"]
        )
        data = payout_number_data(request.user) | {"outcome": outcome}
        if outcome == "requested":
            data["detail"] = (
                "Staff will check the new number. Payouts go to your current "
                "number until it is approved."
            )
            return Response(data, status=202)
        return Response(data)


class FarmerPayoutNumberView(PayoutNumberView):
    authentication_classes = [FarmerJWTAuthentication]
    permission_classes = [IsAuthenticated]


class MoverPayoutNumberView(PayoutNumberView):
    authentication_classes = [MoverAuthentication]
    permission_classes = [IsAuthenticated]
