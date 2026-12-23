"""Farmer side of the v3 Order flow: list, accept, decline (ticket 09), and
carry Farmer-delivered Orders: Picked Up, Arrived with a photo (ticket 21).
Each Order carries the Buyer's record (ticket 48)."""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from businesses.arrival_photos import (
    arrive_with_photo_or_error,
    photo_slot_response,
    photo_url_response,
)
from businesses.buyer_record import buyer_record_data, with_buyer_record
from businesses.models import OrderStatusChange, OrderTerms
from businesses.order_core import OrderFlowError
from businesses.order_flow import (
    TERMS_RELATED,
    Carriers,
    accept,
    collect_buyer_pickup,
    decline,
    mark_arrived,
    mark_picked_up,
    terms_data,
)
from businesses.order_policy import FARMER as FARMER_VIEWER
from businesses.order_policy import Viewer, actions_data, facts_by_order, facts_for
from businesses.orders_v3 import flow_error_response
from businesses.party_names import annotated_buyer_name, with_buyer_name
from businesses.ratings import summaries, summary_of_user_id
from movers.consolidation_groups import ShippingOrders, pooling_for
from shared.pagination import paginated_response
from shared.throttles import ArrivalPhotoThrottle

from .marketplace import FarmerView
from .shared_pickup import NotShareable, set_shared_pickup


class AcceptOrderSerializer(serializers.Serializer):
    pickup_date = serializers.DateField()


class DeclineOrderSerializer(serializers.Serializer):
    reason = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )


def farmer_terms(user):
    return with_buyer_name(
        with_buyer_record(
            OrderTerms.objects.filter(farmer=user, order__deleted_at__isnull=True)
            .select_related(*TERMS_RELATED)
            .prefetch_related("order__status_changes")
        )
    )


def farmer_order_data(
    terms, ratings=None, facts=None, now=None, carriers=None, shipping=None
):
    """The v3 Order as the Farmer sees it: with their Available Actions
    (``actions``, architecture ticket 01), the Buyer's record, so they know
    whom they're dealing with before accepting (ticket 48), and the Buyer's
    average from 3 revealed Ratings (capstone ticket 37; ``ratings`` is
    ``summaries()``, ``facts`` the policy Facts, ``carriers`` the Carriers
    and ``shipping`` the ShippingOrders group pooling counts, when a list
    works them out once)."""
    buyer_id = terms.order.buyer_id
    facts = facts if facts is not None else facts_for(terms)
    return terms_data(terms, carriers) | {
        "actions": actions_data(
            terms, Viewer(FARMER_VIEWER), now or timezone.now(), facts
        ),
        "buyer_record": buyer_record_data(terms),
        "buyer_rating": ratings.get(buyer_id)
        if ratings is not None
        else summary_of_user_id(buyer_id),
        # The Buyer by their Business name (UI refresh ticket 19).
        "buyer_name": annotated_buyer_name(terms),
        # Group pooling (capstone ticket 12): counts only, never whose.
        "open_to_shared_pickup": terms.open_to_shared_pickup,
        "pooling": pooling_for(terms, shipping),
    }


def farmer_orders_data(page, now=None):
    """farmer_order_data for a list, looking up the Ratings, the policy Facts,
    the Movers carrying the Orders and the Orders group pooling counts once
    (performance ticket 04)."""
    ratings = summaries([item.order.buyer_id for item in page])
    facts = facts_by_order([item.order_id for item in page])
    carriers = Carriers(page)
    shipping = ShippingOrders(page)
    now = now or timezone.now()
    return [
        farmer_order_data(item, ratings, facts[item.order_id], now, carriers, shipping)
        for item in page
    ]


def farmer_orders_by_id(user, order_ids):
    """The Farmer's own v3 Orders among ``order_ids``, as farmer_order_data,
    for their notifications (UI refresh ticket 19)."""
    terms = list(farmer_terms(user).filter(order_id__in=order_ids))
    return {
        item.order_id: item_data
        for item, item_data in zip(terms, farmer_orders_data(terms))
    }


class FarmerOrdersV3View(FarmerView):
    def get(self, request):
        terms = farmer_terms(request.user)
        status = request.query_params.get("status")
        if status:
            terms = terms.filter(status=status)
        return paginated_response(
            request,
            terms.order_by("-order_id"),
            lambda page: farmer_orders_data(page),
        )


class FarmerOrderV3DetailView(FarmerView):
    def get(self, request, order_id):
        terms = get_object_or_404(farmer_terms(request.user), order_id=order_id)
        return Response(farmer_order_data(terms))


class FarmerOrderV3AcceptView(FarmerView):
    def post(self, request, order_id):
        serializer = AcceptOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            accept(request.user, order_id, serializer.validated_data["pickup_date"])
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response(
            farmer_order_data(farmer_terms(request.user).get(order_id=order_id))
        )


class FarmerOrderV3DeclineView(FarmerView):
    def post(self, request, order_id):
        serializer = DeclineOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            decline(request.user, order_id, serializer.validated_data["reason"])
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response(
            farmer_order_data(farmer_terms(request.user).get(order_id=order_id))
        )


class SharedPickupSerializer(serializers.Serializer):
    open_to_shared_pickup = serializers.BooleanField()


class FarmerOrderV3SharedPickupView(FarmerView):
    """The Farmer says whether they are open to a shared pickup with nearby
    Farms (capstone ticket 12), while a Mover is still to carry the Order."""

    def put(self, request, order_id):
        serializer = SharedPickupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        terms = get_object_or_404(farmer_terms(request.user), order_id=order_id)
        try:
            set_shared_pickup(terms, serializer.validated_data["open_to_shared_pickup"])
        except NotShareable as refused:
            return Response({"detail": str(refused)}, status=409)
        return Response(farmer_order_data(terms))


FARMER = OrderStatusChange.Role.FARMER
FARMER_DELIVERS = OrderTerms.Fulfilment.FARMER_DELIVERS
BUYER_PICKUP = OrderTerms.Fulfilment.BUYER_PICKUP


def carried_terms(user, order_id):
    """An Order this Farmer delivers personally."""
    return get_object_or_404(
        farmer_terms(user), order_id=order_id, fulfilment=FARMER_DELIVERS
    )


def farmer_picked_up(farmer, order_id):
    """Picked Up, as the Farmer marks it: they set off with a Farmer-delivered
    Order, or the Buyer collected a Buyer Pickup Order, which requests its
    Payment (ticket 39). The Farmer API and the PICKED SMS Command (ticket 18)
    both use it. Raises Http404 for an Order that isn't theirs or that a
    Mover carries, and OrderFlowError when its state doesn't allow it."""
    terms = get_object_or_404(
        farmer_terms(farmer),
        order_id=order_id,
        fulfilment__in=(FARMER_DELIVERS, BUYER_PICKUP),
    )
    if not terms.fulfilment_rules.delivered:  # the Buyer collected it
        return collect_buyer_pickup(farmer, order_id)
    return mark_picked_up(
        order_id, farmer, FARMER, farmer=farmer, fulfilment=FARMER_DELIVERS
    )


class FarmerOrderV3PickedUpView(FarmerView):
    def post(self, request, order_id):
        try:
            farmer_picked_up(request.user, order_id)
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response(
            farmer_order_data(farmer_terms(request.user).get(order_id=order_id))
        )


class FarmerOrderV3PhotoSlotView(FarmerView):
    throttle_classes = [ArrivalPhotoThrottle]

    def post(self, request, order_id):
        carried_terms(request.user, order_id)
        return photo_slot_response(request.user, order_id, request.data)


class FarmerOrderV3ArrivedView(FarmerView):
    throttle_classes = [ArrivalPhotoThrottle]

    def post(self, request, order_id):
        terms = carried_terms(request.user, order_id)

        def arrive(key):
            return mark_arrived(
                order_id,
                request.user,
                FARMER,
                key,
                farmer=request.user,
                fulfilment=FARMER_DELIVERS,
            )

        try:
            refusal = arrive_with_photo_or_error(
                request.user,
                order_id,
                terms,
                Viewer(FARMER_VIEWER),
                request.data,
                arrive,
            )
        except OrderFlowError as error:
            return flow_error_response(error)
        if refusal is not None:
            return refusal
        return Response(farmer_order_data(carried_terms(request.user, order_id)))


class FarmerOrderV3PhotoView(FarmerView):
    def get(self, request, order_id):
        terms = get_object_or_404(farmer_terms(request.user), order_id=order_id)
        return photo_url_response(terms)
