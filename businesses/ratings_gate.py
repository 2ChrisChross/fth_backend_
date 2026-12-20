"""The server's backstop for Ratings Due (capstone ticket 40).

``NoRatingsDue`` is a DRF permission added to the views that start new
business, and to no other:

- Farmers: posting and editing Listings (``listings/``,
  ``listings/<id>/``, ``…/pricing/``, ``…/calendar/``);
- Buyers: proposing Orders (``v3/orders/``, ``v3/orders/batch/``, and the
  older ``orders/`` and ``v2/orders/``);
- Movers: choosing Deliveries (``open-deliveries/<id>/choose/``,
  ``open-deliveries/groups/choose/``) and planning new Trips
  (``v3/trips/``, ``trips/``).

Reading (GET, HEAD, OPTIONS) always passes. A view can let a request
through with ``ratings_due_passes(request)``, as taking a Listing down does.

Refused requests answer 403::

    {"code": "ratings_pending", "detail": "...", "count": 1,
     "orders": [<as GET ratings/due/ lists them>]}

Everything else (the steps of an Order under way, paying, Payouts,
Problems, reviews, messages, notifications, the Profile, giving Ratings)
never meets this permission, so it can never be held up by Ratings Due.
"""

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.permissions import SAFE_METHODS, BasePermission

from .ratings_due import due

DETAIL = (
    "Rate the people on your Completed Orders first, or skip them. Then try "
    "again. Ratings help everyone on Farm to Home find people they can trust."
)


class RatingsPending(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "ratings_pending"
    default_detail = DETAIL

    def __init__(self, orders):
        super().__init__()
        # Kept as given (not turned into strings), so the Orders read as
        # GET ratings/due/ gives them.
        self.detail = {
            "code": self.default_code,
            "detail": DETAIL,
            "count": len(orders),
            "orders": orders,
        }


class NoRatingsDue(BasePermission):
    """Refuse new business while the person has Ratings Due."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        passes = getattr(view, "ratings_due_passes", None)
        if passes is not None and passes(request):
            return True
        orders = due(request.user)
        if orders:
            raise RatingsPending(orders)
        return True
