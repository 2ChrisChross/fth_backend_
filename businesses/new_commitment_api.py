"""The HTTP side of the New Commitment gate (architecture ticket 02).

The operations raise ``new_commitments.NewCommitmentRefused`` themselves;
this module only turns it into the answer the mobile app and the portals
have always read. ``exception_handler`` is DRF's ``EXCEPTION_HANDLER``, so a
refusal raised anywhere in a view is answered the same way:

- Ratings Due: 403 ``{"code": "ratings_pending", "detail": "...", "count": 1,
  "orders": [<as GET ratings/due/ lists them>]}``, as since ticket 40;
- an overdue Payment or an Unpaid block: 409 ``{"detail": "...", "code":
  "payment_overdue" | "unpaid_block"}``, the same status and message as
  before, with the code added.

Everything else goes to DRF's own handler.
"""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework.views import set_rollback

from .new_commitments import RATINGS_DUE, NewCommitmentRefused

# The Ratings Due refusal's code on the API (ticket 40), kept for the app.
RATINGS_PENDING = "ratings_pending"


def refusal_status(refused):
    if refused.code == RATINGS_DUE:
        return status.HTTP_403_FORBIDDEN
    return status.HTTP_409_CONFLICT


def refusal_body(refused):
    if refused.code == RATINGS_DUE:
        # The Orders kept as given (not turned into strings), so they read
        # as GET ratings/due/ gives them.
        return {
            "code": RATINGS_PENDING,
            "detail": refused.message,
            "count": len(refused.orders),
            "orders": refused.orders,
        }
    return {"detail": refused.message, "code": refused.code}


def exception_handler(exc, context):
    if isinstance(exc, NewCommitmentRefused):
        set_rollback()
        return Response(refusal_body(exc), status=refusal_status(exc))
    return drf_exception_handler(exc, context)
