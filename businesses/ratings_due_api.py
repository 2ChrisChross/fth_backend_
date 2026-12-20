"""Ratings Due endpoints (capstone ticket 40), mounted with the Rating
endpoints under each role's API (``rating_patterns``): /api/<role>/ratings/…

- ``GET due/``: ``{"count": n, "orders": [...]}``, the Orders with Ratings
  Due, newest completed first, each as ``to-give/`` lists it plus
  ``due_since``. The app and the portals call it on opening and after sign-in
  and show the rating screen when ``count`` is above 0.
- ``POST due/orders/<order_id>/skip/``: "Skip this Order": answers everyone
  not yet answered on it with "No opinion". Final.
- ``POST due/skip-all/``: "Skip all": the same for every Order with Ratings
  Due.

Both skips answer ``{"skipped": [order ids], "due": <GET due/>}``. The
"Are you sure?" step is the client's. The rules are in
``businesses.ratings_due``."""

from django.urls import path
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .order_core import OrderFlowError
from .orders_v3 import flow_error_response
from .ratings_due import due_data, skip, skip_all


class RatingsDueView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(due_data(request.user))


class SkipOrderView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, order_id):
        try:
            skip(request.user, order_id)
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response({"skipped": [order_id], "due": due_data(request.user)})


class SkipAllView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        skipped = skip_all(request.user)
        return Response({"skipped": skipped, "due": due_data(request.user)})


def ratings_due_patterns(kwargs):
    return [
        path("ratings/due/", RatingsDueView.as_view(**kwargs), name="ratings_due"),
        path(
            "ratings/due/orders/<int:order_id>/skip/",
            SkipOrderView.as_view(**kwargs),
            name="ratings_due_skip",
        ),
        path(
            "ratings/due/skip-all/",
            SkipAllView.as_view(**kwargs),
            name="ratings_due_skip_all",
        ),
    ]
