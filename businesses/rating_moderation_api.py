"""Rating moderation endpoints for the people on an Order (capstone ticket
39), mounted beside the Rating endpoints by ``rating_patterns``:
/api/<role>/ratings/…

- ``GET given/``: the Ratings the person gave, newest first, each with its
  comment's state; a comment Staff did not show carries the reason and
  whether it can still be rewritten (supports ``?limit``/``offset``).
- ``PUT given/<rating_id>/comment/``: rewrite a comment Staff did not show,
  within the 7 days. Body ``{"comment": "..."}``; an empty one removes it.
- ``POST received/<rating_id>/review/``: the person rated asks for a Rating
  Review of one revealed Rating, once. Body ``{"reason": "..."}``; 201.

The rules are in ``businesses.rating_moderation``; Staff decide on the
dashboard (``dashboard/rating_moderation.py``)."""

from django.urls import path
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.pagination import paginated_response

from .models import Rating
from .order_core import OrderFlowError
from .orders_v3 import flow_error_response
from .rating_moderation import ask_for_review, rewrite_comment
from .ratings import my_rating_data, received_data


class CommentSerializer(serializers.Serializer):
    comment = serializers.CharField(
        required=False, allow_blank=True, default="", trim_whitespace=False
    )


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(
        required=False, allow_blank=True, default="", trim_whitespace=False
    )


class RatingsGivenView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return paginated_response(
            request,
            Rating.objects.filter(rater=request.user).order_by("-given_at", "-pk"),
            lambda page: [my_rating_data(rating) for rating in page],
        )


class RewriteCommentView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request, rating_id):
        serializer = CommentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            rating = rewrite_comment(
                request.user, rating_id, serializer.validated_data["comment"]
            )
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response(my_rating_data(rating))


class AskRatingReviewView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, rating_id):
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            rating = ask_for_review(
                request.user, rating_id, serializer.validated_data["reason"]
            )
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response(received_data(rating), status=201)


def moderation_patterns(authentication):
    kwargs = {"authentication_classes": [authentication]}
    return [
        path(
            "ratings/given/",
            RatingsGivenView.as_view(**kwargs),
            name="ratings_given",
        ),
        path(
            "ratings/given/<int:rating_id>/comment/",
            RewriteCommentView.as_view(**kwargs),
            name="rewrite_rating_comment",
        ),
        path(
            "ratings/received/<int:rating_id>/review/",
            AskRatingReviewView.as_view(**kwargs),
            name="ask_rating_review",
        ),
    ]
