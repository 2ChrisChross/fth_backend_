"""The Mover's own Strikes (ticket 23), newest first, so the Mover can see
what Staff see: GET /api/movers/strikes/. Since architecture ticket 07 each
says what to do now and may get a Strike Review, as a Buyer's does:
POST /api/movers/strikes/<strike_id>/review/. Both read the Strike module,
``businesses.strikes``."""

from rest_framework.response import Response

from businesses.standing import review_view
from businesses.strikes import MOVER, standing

from .operations import MoverView, company_for


class StrikesView(MoverView):
    def get(self, request):
        return Response(standing(MOVER, company_for(request.user)))


StrikeReviewView = review_view(
    MOVER, lambda request: company_for(request.user), MoverView
)
