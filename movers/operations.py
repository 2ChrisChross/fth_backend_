from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from businesses.eta import eta_data, order_eta
from businesses.models import OrderReservation
from businesses.new_commitments import PLAN_TRIP, gate
from shared.account_api import MoverAuthentication
from shared.enums import enum_rows
from shared.notifications import notify_trip
from shared.pagination import paginated_response
from shared.phones import normalize_phone
from shared.routing import ATTRIBUTION

from .models import TRIP_COMPLETED as COMPLETED
from .models import TRIP_IN_TRANSIT as IN_TRANSIT
from .models import TRIP_PLANNED as PLANNED
from .models import (
    DeliveryAssignment,
    DeliveryTrip,
    Driver,
    Mover,
    TripManifest,
    Vehicle,
)


class DriverSerializer(serializers.ModelSerializer):
    """A Mover's Driver record (ticket 08). Drivers are not Accounts."""

    class Meta:
        model = Driver
        fields = (
            "driver_id",
            "full_name",
            "phone_number",
            "licence_number",
            "licence_expiry",
        )
        read_only_fields = ("driver_id",)

    def validate_full_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter the Driver's name.")
        return value

    def validate_phone_number(self, value):
        value = normalize_phone(value)
        if not value:
            raise serializers.ValidationError("Enter the Driver's phone number.")
        return value

    def validate_licence_number(self, value):
        value = value.strip().upper()
        if not value:
            raise serializers.ValidationError("Enter the licence number.")
        return value

    def validate(self, attrs):
        mover = self.context["mover"]
        licence = attrs.get("licence_number")
        if licence:
            others = Driver.objects.filter(
                mover=mover, licence_number=licence, deleted_at__isnull=True
            )
            if self.instance is not None:
                others = others.exclude(pk=self.instance.pk)
            if others.exists():
                raise serializers.ValidationError(
                    {"licence_number": ["Another Driver has this licence number."]}
                )
        return attrs


class VehicleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vehicle
        fields = (
            "vehicle_id",
            "truck_model",
            "plate_number",
            "max_weight_capacity_kg",
            "max_volume_capacity_m3",
            "body_type",
            "is_refrigerated",
            "is_air_conditioned",
        )
        read_only_fields = ("vehicle_id",)
        extra_kwargs = {
            "truck_model": {
                "required": True,
                "allow_null": False,
                "allow_blank": False,
            },
            "plate_number": {
                "required": True,
                "allow_null": False,
                "allow_blank": False,
            },
            "max_weight_capacity_kg": {"required": True, "allow_null": False},
            "max_volume_capacity_m3": {"required": True, "allow_null": False},
            "body_type": {"required": True, "allow_null": False},
        }

    def validate_body_type(self, value):
        if value not in {ordering for ordering, _ in enum_rows("body_type")}:
            raise serializers.ValidationError("Select a configured body type.")
        return value

    def validate_max_weight_capacity_kg(self, value):
        if value <= 0:
            raise serializers.ValidationError("Capacity must be positive.")
        return value

    def validate_max_volume_capacity_m3(self, value):
        if value <= 0:
            raise serializers.ValidationError("Capacity must be positive.")
        return value

    def validate_is_refrigerated(self, value):
        if value not in (0, 1):
            raise serializers.ValidationError("Use 0 or 1.")
        return value

    def validate_is_air_conditioned(self, value):
        if value not in (None, 0, 1):
            raise serializers.ValidationError("Use 0, 1, or null.")
        return value


class TripInputSerializer(serializers.Serializer):
    # The Trip's Carrier: one of the Mover's Drivers with one of its Vehicles.
    driver_id = serializers.IntegerField(min_value=1)
    vehicle_id = serializers.IntegerField(min_value=1)
    order_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), min_length=1, max_length=100
    )
    eta = serializers.DateTimeField(required=False, allow_null=True)

    def validate_order_ids(self, value):
        if len(set(value)) != len(value):
            raise serializers.ValidationError("Order IDs must be unique.")
        return value


class TripStatusSerializer(serializers.Serializer):
    trip_status = serializers.ChoiceField(choices=(IN_TRANSIT, COMPLETED))


def company_for(user):
    return get_object_or_404(Mover, user=user, date_time_deleted__isnull=True)


def trip_data(trip):
    # "v3" Trips carry chosen Deliveries and move on their own as each
    # Delivery is picked up and arrives; "v1" Trips are started and completed
    # by hand.
    flow = "v3" if trip.deliveries.exists() else "v1"
    rows = trip_stops(trip)
    stops = [
        {key: value for key, value in row.items() if not key.startswith("_")}
        for row in rows
    ]
    # The ETA the Mover typed, else the last drop-off's estimate once it has
    # a clock time (capstone ticket 02).
    eta, estimated = trip.eta, False
    last = stops[-1]["eta"] if stops else None
    if eta is None and last is not None and last["arrives_at"] is not None:
        eta, estimated = last["arrives_at"], True
    return {
        "trip_id": trip.pk,
        "vehicle_id": trip.vehicle_id,
        "driver_id": trip.driver_id,
        "driver_name": trip.driver.full_name if trip.driver_id else None,
        "planned_by": trip.planned_by_id,
        "flow": flow,
        # v3 Deliveries are priced by road distance from OpenStreetMap data.
        "route_attribution": ATTRIBUTION if flow == "v3" else None,
        "trip_status": trip.trip_status,
        "eta": eta,
        "eta_is_estimate": estimated,
        "weight_utilization_pct": trip.weight_utilization_pct,
        "order_ids": [stop["order_id"] for stop in stops],
        "stops": stops,
        # The pickup order: the Suggested Stop Order's (capstone ticket 13)
        # or the Mover's own (ticket 31), or None when neither was set.
        "pickup_order_ids": pickup_order_ids(trip, stops),
        # Whose stop order this is: "suggested" by the server, or the
        # "mover"'s own (ticket 31).
        "stop_order_source": "suggested" if trip.route_suggested_at else "mover",
        "route": route_data(trip, rows),
    }


def manifest_terms(manifest):
    """The v3 terms of a Trip stop's Order, or None for an older Order."""
    try:
        return manifest.order.terms
    except ObjectDoesNotExist, AttributeError:
        return None


def trip_started_at(trip, terms_list):
    """When the Trip's first pickup happened, or None before it."""
    times = [terms.picked_up_at for terms in terms_list if terms and terms.picked_up_at]
    return min(times) if times else None


def along_route(started, minutes):
    """The clock time `minutes` after the first pickup, or None."""
    if started is None or minutes is None:
        return None
    return started + timedelta(minutes=minutes)


def stop_eta(terms, manifest, started, suggested):
    """A drop-off's ETA (capstone tickets 02 and 13): the Order's own, or,
    on a Trip with a Suggested Stop Order that has started, the first
    pickup plus the minutes along the route to this drop-off."""
    eta = order_eta(terms) if terms is not None else None
    arrives_at = along_route(started, manifest.dropoff_minutes) if suggested else None
    if eta is None or arrives_at is None:
        return eta
    return eta_data(
        timezone.localdate(arrives_at), arrives_at, manifest.dropoff_minutes
    )


def trip_stops(trip):
    """The Trip's drop-offs in order, each with its ETA (an estimate, or
    None) and its place among the pickups when a stop order was suggested."""
    manifests = list(
        trip.manifests.order_by("dropoff_sequence", "manifest_id").select_related(
            "order__terms"
        )
    )
    terms_list = [manifest_terms(manifest) for manifest in manifests]
    started = trip_started_at(trip, terms_list)
    suggested = trip.route_suggested_at is not None
    return [
        {
            "order_id": manifest.order_id,
            "dropoff_sequence": manifest.dropoff_sequence,
            "pickup_sequence": manifest.pickup_sequence,
            "eta": stop_eta(terms, manifest, started, suggested),
            "_manifest": manifest,
            "_started": started,
        }
        for manifest, terms in zip(manifests, terms_list)
    ]


def pickup_order_ids(trip, stops):
    if not any(stop["pickup_sequence"] is not None for stop in stops):
        return None
    ordered = sorted(stops, key=lambda stop: stop["pickup_sequence"] or 0)
    return [stop["order_id"] for stop in ordered]


def route_data(trip, stops):
    """The Suggested Stop Order as a route: every pickup, then every
    drop-off, with minutes from the first pickup and, once it happened, a
    clock time. A suggestion and an estimate (Delimitation 6)."""
    if trip.route_suggested_at is None:
        return None
    started = stops[0]["_started"] if stops else None

    def stop(kind, item, sequence, minutes):
        return {
            "kind": kind,
            "sequence": sequence,
            "order_id": item["order_id"],
            "minutes_from_start": minutes,
            "arrives_at": along_route(started, minutes),
        }

    pickups = sorted(stops, key=lambda item: item["pickup_sequence"] or 0)
    return {
        "suggestion": True,
        "estimate": True,
        "suggested_at": trip.route_suggested_at,
        "total_km": trip.route_km,
        "total_minutes": trip.route_minutes,
        "stops": [
            stop(
                "pickup",
                item,
                item["pickup_sequence"],
                item["_manifest"].pickup_minutes,
            )
            for item in pickups
        ]
        + [
            stop(
                "dropoff",
                item,
                item["dropoff_sequence"],
                item["_manifest"].dropoff_minutes,
            )
            for item in stops
        ],
    }


def address_data(address):
    if address is None:
        return None
    return {
        "street_address": address.street_address,
        "barangay": address.barangay,
        "municipality_city": address.municipality_city,
        "province": address.province,
        "postal_code": address.postal_code,
        "country": address.country,
        "gps_coordinates": address.gps_coordinates,
    }


class MoverView(APIView):
    authentication_classes = [MoverAuthentication]
    permission_classes = [IsAuthenticated]


class VehiclesView(MoverView):
    def get(self, request):
        company = company_for(request.user)
        vehicles = Vehicle.objects.filter(
            mover=company, deleted_at__isnull=True
        ).order_by("vehicle_id")
        return paginated_response(
            request, vehicles, lambda page: VehicleSerializer(page, many=True).data
        )

    def post(self, request):
        company = company_for(request.user)
        serializer = VehicleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vehicle = serializer.save(user=request.user, mover=company)
        return Response(VehicleSerializer(vehicle).data, status=201)


class VehicleDetailView(MoverView):
    def patch(self, request, vehicle_id):
        company = company_for(request.user)
        with transaction.atomic():
            vehicle = get_object_or_404(
                Vehicle.objects.select_for_update(),
                pk=vehicle_id,
                mover=company,
                deleted_at__isnull=True,
            )
            if vehicle.delivery_trips.in_progress().exists():
                return Response({"detail": "Vehicle has an active trip."}, status=409)
            serializer = VehicleSerializer(vehicle, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return Response(serializer.data)

    def delete(self, request, vehicle_id):
        company = company_for(request.user)
        with transaction.atomic():
            vehicle = get_object_or_404(
                Vehicle.objects.select_for_update(),
                pk=vehicle_id,
                mover=company,
                deleted_at__isnull=True,
            )
            if vehicle.delivery_trips.in_progress().exists():
                return Response({"detail": "Vehicle has an active trip."}, status=409)
            vehicle.deleted_at = timezone.now()
            vehicle.save(update_fields=["deleted_at"])
        return Response(status=204)


def active_driver(company, driver_id, *, lock=False):
    drivers = Driver.objects.select_for_update() if lock else Driver.objects
    return get_object_or_404(
        drivers, pk=driver_id, mover=company, deleted_at__isnull=True
    )


class CarrierBusy(Exception):
    pass


def lock_carrier(company, driver_id, vehicle_id):
    """The Trip's Carrier: lock the Mover's Driver, then its Vehicle (always in
    this order, so two Trips can't book the same Carrier at once). Raises
    Http404 if either isn't the Mover's, CarrierBusy if either is on a Trip
    in progress. Call inside a transaction."""
    driver = active_driver(company, driver_id, lock=True)
    vehicle = get_object_or_404(
        Vehicle.objects.select_for_update(),
        pk=vehicle_id,
        mover=company,
        deleted_at__isnull=True,
    )
    if driver.trips.in_progress().exists():
        raise CarrierBusy("Driver has an active trip.")
    if vehicle.delivery_trips.in_progress().exists():
        raise CarrierBusy("Vehicle has an active trip.")
    return driver, vehicle


class DriversView(MoverView):
    def get(self, request):
        company = company_for(request.user)
        drivers = Driver.objects.filter(
            mover=company, deleted_at__isnull=True
        ).order_by("full_name", "driver_id")
        return paginated_response(
            request, drivers, lambda page: DriverSerializer(page, many=True).data
        )

    def post(self, request):
        company = company_for(request.user)
        serializer = DriverSerializer(data=request.data, context={"mover": company})
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                driver = serializer.save(mover=company)
        except IntegrityError:
            raise ValidationError(
                {"licence_number": ["Another Driver has this licence number."]}
            ) from None
        return Response(DriverSerializer(driver).data, status=201)


class DriverDetailView(MoverView):
    def get(self, request, driver_id):
        driver = active_driver(company_for(request.user), driver_id)
        return Response(DriverSerializer(driver).data)

    def patch(self, request, driver_id):
        company = company_for(request.user)
        try:
            with transaction.atomic():
                driver = active_driver(company, driver_id, lock=True)
                serializer = DriverSerializer(
                    driver, data=request.data, partial=True, context={"mover": company}
                )
                serializer.is_valid(raise_exception=True)
                serializer.save()
        except IntegrityError:
            raise ValidationError(
                {"licence_number": ["Another Driver has this licence number."]}
            ) from None
        return Response(serializer.data)

    def delete(self, request, driver_id):
        company = company_for(request.user)
        with transaction.atomic():
            driver = active_driver(company, driver_id, lock=True)
            if driver.trips.in_progress().exists():
                return Response({"detail": "Driver has an active trip."}, status=409)
            driver.deleted_at = timezone.now()
            driver.save(update_fields=["deleted_at"])
        return Response(status=204)


class DeliveriesView(MoverView):
    def get(self, request):
        company = company_for(request.user)
        assignments = (
            DeliveryAssignment.objects.filter(
                mover=company,
                order__deleted_at__isnull=True,
                order__reservation__status__in=(
                    OrderReservation.Status.RESERVED,
                    OrderReservation.Status.DELIVERED,
                ),
            )
            .select_related(
                "order",
                "order__reservation__pickup_address",
                "order__reservation__destination_address",
                "order__reservation__crop__farm",
            )
            .annotate(quantity_kg=Sum("order__items__quantity_ordered_kg"))
            .order_by("id")
        )
        return paginated_response(
            request,
            assignments,
            lambda page: [
                {
                    "order_id": assignment.order_id,
                    "trip_id": assignment.trip_id,
                    "delivery_date": assignment.order.delivery_date,
                    "reservation_status": assignment.order.reservation.status,
                    "buyer_id": assignment.order.buyer_id,
                    "farmer_id": (
                        assignment.order.reservation.crop.farm.user_id
                        if assignment.order.reservation.crop.farm
                        else None
                    ),
                    "pickup_address": address_data(
                        assignment.order.reservation.pickup_address
                    ),
                    "destination_address": address_data(
                        assignment.order.reservation.destination_address
                    ),
                    "quantity_kg": assignment.quantity_kg,
                }
                for assignment in page
            ],
        )


class TripsView(MoverView):
    """v1 Trips. Planning a Trip is a New Commitment: it asks the gate in its
    transaction (architecture ticket 02)."""

    def get(self, request):
        company = company_for(request.user)
        trips = (
            DeliveryTrip.objects.filter(
                Q(assignments__mover=company) | Q(deliveries__mover=company),
                deleted_at__isnull=True,
            )
            .select_related("driver")
            .distinct()
            .order_by("-trip_id")
        )
        return paginated_response(
            request, trips, lambda page: [trip_data(trip) for trip in page]
        )

    def post(self, request):
        company = company_for(request.user)
        serializer = TripInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            gate(request.user, PLAN_TRIP)
            try:
                driver, vehicle = lock_carrier(
                    company, data["driver_id"], data["vehicle_id"]
                )
            except CarrierBusy as busy:
                return Response({"detail": str(busy)}, status=409)
            assignments = list(
                DeliveryAssignment.objects.select_for_update(of=("self",))
                .filter(
                    mover=company,
                    order_id__in=data["order_ids"],
                    order__reservation__status=OrderReservation.Status.RESERVED,
                )
                .select_related("order", "order__reservation")
                .order_by("order_id")
            )
            if len(assignments) != len(data["order_ids"]) or any(
                assignment.trip_id is not None
                or assignment.order.deleted_at is not None
                for assignment in assignments
            ):
                raise ValidationError(
                    {"order_ids": ["Orders are not available to this company."]}
                )
            if OrderReservation.objects.filter(
                order_id__in=data["order_ids"],
                status=OrderReservation.Status.RESERVED,
            ).count() != len(data["order_ids"]):
                raise ValidationError(
                    {"order_ids": ["Orders are not available to this company."]}
                )
            quantity = sum(
                (
                    assignment.order.items.aggregate(total=Sum("quantity_ordered_kg"))[
                        "total"
                    ]
                    or Decimal("0")
                )
                for assignment in assignments
            )
            if (
                not vehicle.max_weight_capacity_kg
                or quantity > vehicle.max_weight_capacity_kg
            ):
                raise ValidationError(
                    {"order_ids": ["Orders exceed vehicle weight capacity."]}
                )
            trip = DeliveryTrip.objects.create(
                planned_by=request.user,
                driver=driver,
                vehicle=vehicle,
                trip_status=PLANNED,
                eta=data.get("eta"),
                weight_utilization_pct=(
                    quantity / vehicle.max_weight_capacity_kg * 100
                ).quantize(Decimal("0.01")),
            )
            by_order = {assignment.order_id: assignment for assignment in assignments}
            for sequence, order_id in enumerate(data["order_ids"], start=1):
                assignment = by_order[order_id]
                assignment.trip = trip
                assignment.save(update_fields=["trip"])
                TripManifest.objects.create(
                    trip=trip, order=assignment.order, dropoff_sequence=sequence
                )
            notify_trip(trip)
        return Response(trip_data(trip), status=201)


class TripDetailView(MoverView):
    def patch(self, request, trip_id):
        company = company_for(request.user)
        serializer = TripStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = int(serializer.validated_data["trip_status"])
        with transaction.atomic():
            trip = get_object_or_404(
                DeliveryTrip.objects.select_for_update(),
                pk=trip_id,
                pk__in=DeliveryAssignment.objects.filter(mover=company).values(
                    "trip_id"
                ),
            )
            if (trip.trip_status, new_status) not in (
                (PLANNED, IN_TRANSIT),
                (IN_TRANSIT, COMPLETED),
            ):
                return Response(
                    {"detail": "Invalid trip status transition."}, status=409
                )
            trip.trip_status = new_status
            trip.save(update_fields=["trip_status"])
            if new_status == COMPLETED:
                OrderReservation.objects.filter(
                    order__delivery_assignment__trip=trip
                ).update(status=OrderReservation.Status.DELIVERED)
            notify_trip(trip)
        return Response(trip_data(trip))
