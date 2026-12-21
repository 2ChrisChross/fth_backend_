"""GET /api/businesses/strikes/: the Buyer's own standing (UI refresh ticket
08), so the Buyer portal's Profile can show what Staff see: the Buyer's
Strikes, newest first, and any Order closed as Unpaid that still keeps them
from proposing new Orders. Read-only; who recorded a Strike is not shown.
The Mover's counterpart is ``movers/strikes.py``; both read the Strike
module, ``businesses.strikes``."""

from rest_framework import serializers
from rest_framework.response import Response

from .commerce import BuyerView
from .order_core import OrderFlowError, crop_label
from .order_flow import unpaid_blocks
from .orders_v3 import flow_error_response
from .strikes import BUYER, ask_for_review, standing, strike_data, unpaid_block_step


class BuyerStandingView(BuyerView):
    def get(self, request):
        blocks = (
            unpaid_blocks()
            .filter(order__buyer=request.user)
            .select_related("listing", "crop__crop_type")
            .order_by("order_id")
        )
        return Response(
            {
                **standing(BUYER, request.user),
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


def review_view(party, who_of, base):
    """A POST view asking a Strike Review of one of the caller's own Strikes
    (UI refresh ticket 20; Movers since architecture ticket 07). ``who_of``
    gives the Strikes' owner from the request."""

    class StrikeReviewView(base):
        def post(self, request, strike_id):
            serializer = StrikeReviewSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            try:
                strike = ask_for_review(
                    party,
                    who_of(request),
                    strike_id,
                    serializer.validated_data["reason"],
                )
            except OrderFlowError as error:
                return flow_error_response(error)
            return Response(strike_data(strike), status=201)

    return StrikeReviewView


StrikeReviewView = review_view(BUYER, lambda request: request.user, BuyerView)
