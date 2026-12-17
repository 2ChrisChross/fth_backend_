"""GET /api/businesses/strikes/: the Buyer's own standing (UI refresh ticket
08), so the Buyer portal's Profile can show what Staff see: the Buyer's
Strikes, newest first, and any Order closed as Unpaid that still keeps them
from proposing new Orders. Read-only; who recorded a Strike is not shown.
The Mover's counterpart is ``movers/strikes.py``."""

from rest_framework.response import Response

from .commerce import BuyerView
from .models import BuyerStrike
from .order_core import crop_label
from .order_flow import unpaid_blocks


def strike_data(strike):
    return {
        "strike_id": strike.pk,
        "order_id": strike.order_id,
        "reason": strike.reason,
        "reason_label": strike.get_reason_display(),
        "note": strike.note,
        "created_at": strike.created_at,
    }


class BuyerStandingView(BuyerView):
    def get(self, request):
        strikes = list(
            BuyerStrike.objects.filter(buyer=request.user).order_by(
                "-created_at", "-pk"
            )
        )
        blocks = (
            unpaid_blocks()
            .filter(order__buyer=request.user)
            .select_related("listing", "crop__crop_type")
            .order_by("order_id")
        )
        return Response(
            {
                "count": len(strikes),
                "strikes": [strike_data(strike) for strike in strikes],
                "unpaid_blocks": [
                    {"order_id": terms.order_id, "crop_name": crop_label(terms)}
                    for terms in blocks
                ],
            }
        )
