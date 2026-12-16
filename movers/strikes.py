"""GET /api/movers/strikes/: the Mover's own Strikes (ticket 23), newest
first, so the Mover can see what Staff see. Read-only."""

from rest_framework.response import Response

from .models import Strike
from .operations import MoverView, company_for


def strike_data(strike):
    return {
        "strike_id": strike.pk,
        "order_id": strike.order_id,
        "reason": strike.reason,
        "reason_label": strike.get_reason_display(),
        "note": strike.note,
        "created_at": strike.created_at,
    }


class StrikesView(MoverView):
    def get(self, request):
        mover = company_for(request.user)
        strikes = list(Strike.objects.filter(mover=mover))
        return Response(
            {"count": len(strikes), "strikes": [strike_data(s) for s in strikes]}
        )
