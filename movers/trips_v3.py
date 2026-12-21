"""Trips for v3 Deliveries (ticket 21).

A Mover Manager puts chosen Deliveries (from any Farms, for any Buyers) on a
Trip with one Carrier, within the Vehicle's weight cap. Each Delivery then
moves Accepted -> Picked Up -> Arrived on its own; Arrived needs a photo and
requests the Buyer's Payment (ticket 40). The Trip
is In transit from the first pickup and Completed once every Delivery on it
has arrived, which frees its Driver and Vehicle.
"""

from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from businesses.arrival_photos import (
    arrive_with_photo_or_error,
    photo_slot_response,
    photo_url_response,
)
from businesses.models import OrderStatusChange
from businesses.order_core import OrderFlowError
from businesses.order_flow import mark_arrived, mark_picked_up
from businesses.order_policy import MOVER as MOVER_VIEWER
from businesses.order_policy import NOT_FOR_A_TRIP, Facts, Viewer, require
from businesses.orders_v3 import flow_error_response
from businesses.ratings_gate import NoRatingsDue
from shared.throttles import ArrivalPhotoThrottle

from .models import Delivery, DeliveryTrip, TripManifest
from .open_deliveries import chosen_delivery_data, deliveries_chosen_by
from .operations import (
    PLANNED,
    CarrierBusy,
    MoverView,
    TripInputSerializer,
    company_for,
    lock_carrier,
    trip_data,
)
from .releases import release
from .route_suggestion import (
    StopOrderInvalid,
    Suggestion,
    save_stop_order,
    suggest,
)
from .trip_progress import advance_trip

MOVER = OrderStatusChange.Role.MOVER


class TripV3InputSerializer(TripInputSerializer):
    # Ask the server to suggest the stop order (capstone ticket 13).
    optimize = serializers.BooleanField(default=False)


def suggested_trip_data(trip_id, suggestion):
    """The Trip as it now stands, and whether its stop order was suggested
    (`optimized`) or the Mover's kept, and why (`optimize_detail`)."""
    return trip_data(DeliveryTrip.objects.select_related("driver").get(pk=trip_id)) | {
        "optimized": suggestion.optimized,
        "optimize_detail": suggestion.detail,
    }


def may_add_to_trip(company, delivery):
    """The Order policy's ``add_to_trip`` for one of the Mover's locked
    Deliveries: Accepted, and not on a Trip yet. Ratings Due is asked by the
    view's NoRatingsDue for now (ticket 02 moves it into the operation)."""
    facts = Facts(
        delivery_mover_id=delivery.mover_id, delivery_trip_id=delivery.trip_id
    )
    try:
        require(
            delivery.order.terms,
            Viewer(MOVER_VIEWER, mover_id=company.pk),
            "add_to_trip",
            timezone.now(),
            facts,
        )
    except OrderFlowError:
        return False
    return True


class TripsV3View(MoverView):
    """POST /api/movers/v3/trips/: put chosen Deliveries on a Trip and, with
    `optimize`, have the server suggest their stop order."""

    # New business waits while Ratings are Due (ticket 40).
    permission_classes = [*MoverView.permission_classes, NoRatingsDue]

    def post(self, request):
        company = company_for(request.user)
        serializer = TripV3InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            try:
                driver, vehicle = lock_carrier(
                    company, data["driver_id"], data["vehicle_id"]
                )
            except CarrierBusy as busy:
                return Response({"detail": str(busy)}, status=409)
            deliveries = list(
                Delivery.objects.active()
                .select_for_update(of=("self",))
                .filter(mover=company, order_id__in=data["order_ids"])
                .select_related("order__terms")
            )
            if len(deliveries) != len(data["order_ids"]) or not all(
                may_add_to_trip(company, delivery) for delivery in deliveries
            ):
                raise serializers.ValidationError({"order_ids": [NOT_FOR_A_TRIP]})
            weight = sum(
                (delivery.order.terms.quantity_kg for delivery in deliveries),
                Decimal("0"),
            )
            capacity = vehicle.max_weight_capacity_kg
            if not capacity or weight > capacity:
                raise serializers.ValidationError(
                    {"order_ids": ["These Deliveries exceed the vehicle's weight cap."]}
                )
            trip = DeliveryTrip.objects.create(
                planned_by=request.user,
                driver=driver,
                vehicle=vehicle,
                trip_status=PLANNED,
                eta=data.get("eta"),
                weight_utilization_pct=(weight / capacity * 100).quantize(
                    Decimal("0.01")
                ),
            )
            by_order = {delivery.order_id: delivery for delivery in deliveries}
            for sequence, order_id in enumerate(data["order_ids"], start=1):
                delivery = by_order[order_id]
                delivery.trip = trip
                delivery.save(update_fields=["trip"])
                TripManifest.objects.create(
                    trip=trip, order_id=order_id, dropoff_sequence=sequence
                )
        # The router is asked only once the Trip is saved and its locks freed.
        suggestion = suggest(trip.pk) if data["optimize"] else Suggestion(False, None)
        return Response(suggested_trip_data(trip.pk, suggestion), status=201)


class TripOptimizeView(MoverView):
    """POST /api/movers/v3/trips/{trip_id}/optimize/: suggest the stop order
    of one of the Mover's Planned v3 Trips (capstone ticket 13)."""

    def post(self, request, trip_id):
        company = company_for(request.user)
        trip = get_object_or_404(
            DeliveryTrip.objects.filter(deleted_at__isnull=True),
            pk=trip_id,
            pk__in=Delivery.objects.filter(mover=company).values("trip_id"),
        )
        try:
            suggestion = suggest(trip.pk)
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response(suggested_trip_data(trip.pk, suggestion))


class StopOrderInputSerializer(serializers.Serializer):
    # Every Order on the Trip once, in the order the Carrier collects them.
    pickup_order_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False
    )
    # The drop-off order, as `order_ids` in the Trip data; kept if left out.
    order_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False, required=False
    )


class TripStopsView(MoverView):
    """PUT /api/movers/v3/trips/{trip_id}/stops/: save the Mover's own
    pickup and drop-off order on one of their Planned v3 Trips (capstone
    ticket 31)."""

    def put(self, request, trip_id):
        company = company_for(request.user)
        trip = get_object_or_404(
            DeliveryTrip.objects.filter(deleted_at__isnull=True),
            pk=trip_id,
            pk__in=Delivery.objects.filter(mover=company).values("trip_id"),
        )
        serializer = StopOrderInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            save_stop_order(trip.pk, data["pickup_order_ids"], data.get("order_ids"))
        except StopOrderInvalid as invalid:
            raise serializers.ValidationError(invalid.errors) from invalid
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response(
            trip_data(DeliveryTrip.objects.select_related("driver").get(pk=trip.pk))
        )


def carried_by(company):
    """OrderTerms filters, checked under the Order's lock: this Mover still
    holds the Delivery (Staff may have reopened it a moment ago)."""
    return {
        "order__deliveries__mover": company,
        "order__deliveries__released_at__isnull": True,
    }


def trip_under_lock(company, order_id):
    """The Delivery's Trip, read after the Order is locked."""
    trip_id = (
        Delivery.objects.active()
        .filter(order_id=order_id, mover=company)
        .values_list("trip_id", flat=True)
        .first()
    )
    if trip_id is None:
        raise OrderFlowError("Put this Delivery on a Trip first.")
    return trip_id


def my_delivery(company, order_id):
    return get_object_or_404(deliveries_chosen_by(company), order_id=order_id)


class DeliveryPickedUpView(MoverView):
    def post(self, request, order_id):
        company = company_for(request.user)
        my_delivery(company, order_id)
        try:
            with transaction.atomic():
                # On a Trip and Accepted (``order_policy.mover_picked_up``).
                mark_picked_up(
                    order_id,
                    request.user,
                    MOVER,
                    viewer=Viewer(MOVER_VIEWER, mover_id=company.pk),
                    **carried_by(company),
                )
                advance_trip(trip_under_lock(company, order_id))
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response(chosen_delivery_data(my_delivery(company, order_id)))


class DeliveryPhotoSlotView(MoverView):
    throttle_classes = [ArrivalPhotoThrottle]

    def post(self, request, order_id):
        my_delivery(company_for(request.user), order_id)
        return photo_slot_response(request.user, order_id, request.data)


class DeliveryArrivedView(MoverView):
    throttle_classes = [ArrivalPhotoThrottle]

    def post(self, request, order_id):
        company = company_for(request.user)
        delivery = my_delivery(company, order_id)

        viewer = Viewer(MOVER_VIEWER, mover_id=company.pk)

        def arrive(key):
            with transaction.atomic():
                mark_arrived(
                    order_id,
                    request.user,
                    MOVER,
                    key,
                    viewer=viewer,
                    **carried_by(company),
                )
                advance_trip(trip_under_lock(company, order_id))

        try:
            refusal = arrive_with_photo_or_error(
                request.user,
                order_id,
                delivery.order.terms,
                viewer,
                request.data,
                arrive,
            )
        except OrderFlowError as error:
            return flow_error_response(error)
        if refusal is not None:
            return refusal
        return Response(chosen_delivery_data(my_delivery(company, order_id)))


class DeliveryPhotoView(MoverView):
    def get(self, request, order_id):
        delivery = get_object_or_404(
            Delivery.objects.active().select_related("order__terms"),
            mover=company_for(request.user),
            order_id=order_id,
        )
        return photo_url_response(delivery.order.terms)


class DeliveryReleaseView(MoverView):
    """POST: give a chosen Delivery back before pickup (ticket 23). Less than
    24 hours before the Pickup Date this records a Strike."""

    def post(self, request, order_id):
        try:
            strike = release(company_for(request.user), order_id)
        except OrderFlowError as error:
            return flow_error_response(error)
        return Response(
            {"order_id": order_id, "released": True, "strike": bool(strike)}
        )
