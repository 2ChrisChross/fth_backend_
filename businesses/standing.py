"""GET /api/businesses/strikes/: the Buyer's own standing (UI refresh ticket
08), so the Buyer portal's Profile can show what Staff see: the Buyer's
Strikes, newest first, and any Order closed as Unpaid that still keeps them
from proposing new Orders. Read-only; who recorded a Strike is not shown.
The Mover's counterpart is ``movers/strikes.py``."""

from rest_framework import serializers
from rest_framework.response import Response

from .commerce import BuyerView
from .models import BuyerStrike
from .order_core import OrderFlowError, crop_label
from .order_flow import unpaid_blocks
from .orders_v3 import flow_error_response
from .strike_review import (
    ask_for_review,
    can_ask_review,
    next_step,
    review_data,
    review_of,
    review_until,
    unpaid_block_step,
)


def strike_data(strike):
    return {
        "strike_id": strike.pk,
        "order_id": strike.order_id,
        "reason": strike.reason,
        "reason_label": strike.get_reason_display(),
        "note": strike.note,
        "next_step": next_step(strike.reason),
        "created_at": strike.created_at,
        "removed": strike.removed_at is not None,
        "review": review_data(review_of(strike)),
        "can_ask_review": can_ask_review(strike),
        "review_until": review_until(strike),
    }


class BuyerStandingView(BuyerView):
    def get(self, request):
        strikes = list(
            BuyerStrike.objects.filter(buyer=request.user)
            .select_related("review")
            .order_by("-created_at", "-pk")
        )
        blocks = (
            unpaid_blocks()
            .filter(order__buyer=request.user)
            .select_related("listing", "crop__crop_type")
            .order_by("order_id")
        )
        return Response(
            {
                "count": sum(strike.removed_at is None for strike in strikes),
                "strikes": [strike_data(strike) for strike in strikes],
                "unpaid_blocks": [
                    {
                        "order_id": terms.order_id,
                        "crop_name": crop_label(terms),
                        "next_step": unpaid_block_step(),
                    }
                    for terms in blocks
                ],
            }
        )


class StrikeReviewSerializer(serializers.Serializer):
    reason = serializers.CharField(allow_blank=True, trim_whitespace=False)


class StrikeReviewView(BuyerView):
    """POST a Strike Review of one of the Buyer's own Strikes (ticket 20)."""

    def post(self, request, strike_id):
        serializer = StrikeReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            strike = ask_for_review(
                request.user, strike_id, serializer.validated_data["reason"]
            )
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response(strike_data(strike), status=201)
