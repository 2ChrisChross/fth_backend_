"""Rating endpoints (capstone ticket 37), mounted under each role's API by
rating_patterns(authentication): /api/<role>/ratings/…

- ``GET to-give/``: the Orders on which the person can still give or change
  a Rating, newest completed first, each with the people to rate.
- ``GET orders/<order_id>/``: the same for one Order the person is on, even
  once its window closed (``open`` false).
- ``PUT orders/<order_id>/<rated>/``: give or change one Rating;
  ``rated`` is ``buyer``, ``farmer`` or ``mover``. Body ``{"stars": 1-5,
  "comment": "..."}`` or ``{"no_opinion": true}``. 201 when given, 200 when
  changed.
- ``GET received/``: the person's revealed Ratings, with what each was
  about (supports ``?limit``/``offset``).
- ``GET summary/``: the person's own average, count and approved comments.
- Ratings Due (ticket 40): ``due/``, ``due/orders/<order_id>/skip/`` and
  ``due/skip-all/``, in ``businesses.ratings_due_api``.

The rules are in ``businesses.ratings``."""

from django.http import Http404
from django.urls import path
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.pagination import paginated_response

from .models import OrderTerms, Rating
from .order_core import OrderFlowError
from .orders_v3 import flow_error_response
from .rating_moderation_api import moderation_patterns
from .ratings import (
    answer,
    my_rating_data,
    order_ratings_data,
    own_summary,
    received,
    received_data,
    to_give,
)
from .ratings_due_api import ratings_due_patterns


class AnswerSerializer(serializers.Serializer):
    stars = serializers.IntegerField(required=False, allow_null=True)
    no_opinion = serializers.BooleanField(required=False, default=False)
    comment = serializers.CharField(
        required=False, allow_blank=True, default="", trim_whitespace=False
    )


class RatingView(APIView):
    permission_classes = [IsAuthenticated]


class RatingsToGiveView(RatingView):
    def get(self, request):
        return Response(to_give(request.user))


class OrderRatingsView(RatingView):
    def get(self, request, order_id):
        terms = (
            OrderTerms.objects.filter(order_id=order_id, order__deleted_at__isnull=True)
            .select_related("order__buyer", "farmer", "crop__crop_type", "crop__farm")
            .select_related("listing")
            .first()
        )
        item = order_ratings_data(terms, request.user) if terms else None
        if item is None:
            raise Http404
        return Response(item)


class GiveRatingView(RatingView):
    def put(self, request, order_id, rated):
        if rated not in Rating.Party.values:
            raise Http404
        serializer = AnswerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            rating, created = answer(
                request.user,
                order_id,
                rated,
                stars=data.get("stars"),
                no_opinion=data["no_opinion"],
                comment=data["comment"],
            )
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response(my_rating_data(rating), status=201 if created else 200)


class RatingsReceivedView(RatingView):
    def get(self, request):
        return paginated_response(
            request,
            received(request.user),
            lambda page: [received_data(rating) for rating in page],
        )


class RatingSummaryView(RatingView):
    def get(self, request):
        return Response(own_summary(request.user))


def rating_patterns(authentication):
    kwargs = {"authentication_classes": [authentication]}
    return ratings_due_patterns(kwargs) + [
        # Ticket 39: given/, rewriting a comment, asking for a Rating Review.
        *moderation_patterns(authentication),
        path(
            "ratings/to-give/",
            RatingsToGiveView.as_view(**kwargs),
            name="ratings_to_give",
        ),
        path(
            "ratings/received/",
            RatingsReceivedView.as_view(**kwargs),
            name="ratings_received",
        ),
        path(
            "ratings/summary/",
            RatingSummaryView.as_view(**kwargs),
            name="ratings_summary",
        ),
        path(
            "ratings/orders/<int:order_id>/",
            OrderRatingsView.as_view(**kwargs),
            name="order_ratings",
        ),
        path(
            "ratings/orders/<int:order_id>/<str:rated>/",
            GiveRatingView.as_view(**kwargs),
            name="give_rating",
        ),
    ]
