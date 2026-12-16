"""What a Farmer or Mover Manager can see of their own money.

GET payouts/ is mounted for Farmers (/api/farmers/payouts/) and Mover Managers
(/api/movers/payouts/) through a view per role that names its own
authentication, like the Payout number. It is read-only: Payouts are made by
the system (ticket 19) and amounts owed are settled from later Payouts
(ticket 24).

Money is Decimal, rounded half-up to 0.01, like every other money field
(ticket 27); DRF's JSON encoder writes it as a number.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.db.models import F, Sum
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from farmers.authentication import FarmerJWTAuthentication
from shared.account_api import MoverAuthentication

from .models import OwedAmount, Payout

LIMIT = 200
CENT = Decimal("0.01")
# Payouts still on their way to the recipient's GCash number.
UPCOMING = (
    Payout.Status.WAITING,
    Payout.Status.NO_NUMBER,
    Payout.Status.PENDING,
    Payout.Status.SENDING,
    Payout.Status.SENT,
    Payout.Status.FAILED,
)


def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def payout_data(payout):
    return {
        "payout_id": payout.pk,
        "order_id": payout.order_id,
        "kind": payout.kind,
        "kind_label": payout.get_kind_display(),
        "amount": money(payout.amount),
        "deducted": money(payout.deducted),
        "currency": payout.currency,
        "status": payout.status,
        "status_label": payout.get_status_display(),
        "created_at": payout.created_at,
        "completed_at": payout.completed_at,
    }


def owed_data(item):
    return {
        "order_id": item.order_id,
        "amount": money(item.amount),
        "settled": money(item.settled),
        "remaining": money(item.remaining),
        "created_at": item.created_at,
    }


def total(payouts):
    return money(payouts.aggregate(sum=Sum("amount"))["sum"] or 0)


def my_payouts(user):
    payouts = list(
        Payout.objects.filter(recipient_id=user.pk).order_by("-payout_id")[:LIMIT]
    )
    totals = Payout.objects.filter(recipient_id=user.pk)
    owed = list(
        OwedAmount.objects.filter(user_id=user.pk, settled__lt=F("amount")).order_by(
            "owed_id"
        )
    )
    return {
        "paid_out_total": total(totals.filter(status=Payout.Status.SUCCEEDED)),
        "upcoming_total": total(totals.filter(status__in=UPCOMING)),
        "owed_total": money(sum((item.remaining for item in owed), Decimal("0"))),
        "owed": [owed_data(item) for item in owed],
        "payouts": [payout_data(payout) for payout in payouts],
    }


class MyPayoutsView(APIView):
    """GET the caller's Payouts (newest 200), totals, and what they owe. Mount
    FarmerPayoutsView or MoverPayoutsView. This base authenticates nobody, so
    mounted on its own it refuses every request."""

    authentication_classes = []
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(my_payouts(request.user))


class FarmerPayoutsView(MyPayoutsView):
    authentication_classes = [FarmerJWTAuthentication]
    permission_classes = [IsAuthenticated]


class MoverPayoutsView(MyPayoutsView):
    authentication_classes = [MoverAuthentication]
    permission_classes = [IsAuthenticated]
