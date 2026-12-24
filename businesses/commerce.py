import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import F, Prefetch, Q
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from farmers import r2
from farmers.models import Crop, CropStagePhoto, MarketplaceListing
from movers.models import DeliveryAssignment, Mover
from shared.account_api import BuyerAuthentication
from shared.blocks import without_blocked
from shared.models import Order, OrderItem, User
from shared.notifications import notify_order_cancelled, notify_order_placed
from shared.pagination import paginated_response
from shared.registration import resolve_enum_order_id

from .models import OrderRequest, OrderReservation
from .new_commitments import PROPOSE_ORDER, gate
from .order_core import REQUEST_KEY_REUSED, REQUEST_KEY_REUSED_TEXT


class OrderInputSerializer(serializers.Serializer):
    listing_id = serializers.IntegerField(min_value=1)
    quantity_kg = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    delivery_date = serializers.DateField(required=False, allow_null=True)
    delivery_company_id = serializers.IntegerField(
        min_value=1, required=False, allow_null=True
    )

    def validate_delivery_date(self, value):
        if value is not None and value < timezone.localdate():
            raise serializers.ValidationError("Delivery date cannot be in the past.")
        return value


class OrderV2InputSerializer(OrderInputSerializer):
    idempotency_key = serializers.UUIDField()
    confirm_repeat = serializers.BooleanField(default=False)

    def validate_delivery_date(self, value):
        return value


def order_fingerprint(data):
    payload = {
        "listing_id": data["listing_id"],
        "quantity_kg": str(data["quantity_kg"]),
        "delivery_date": str(data["delivery_date"])
        if data.get("delivery_date")
        else None,
        "delivery_company_id": data.get("delivery_company_id"),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def available_listings(buyer=None):
    """The v1/v2 feed. A deleted Farmer's Listings and the growth photos a
    Farmer deleted are not on it (soft deletes ticket 01), nor, for the
    ``buyer`` viewing it, the Listings of a Farmer blocked with them either
    way (business blocks ticket 01)."""
    listings = (
        MarketplaceListing.objects.filter(
            is_active=1,
            deleted_at__isnull=True,
            crop__deleted_at__isnull=True,
            crop__farm__isnull=False,
            crop__farm__deleted_at__isnull=True,
            crop__farm__user__deleted_at__isnull=True,
            crop__available_stock_kg__gt=0,
            listing_price_per_kg__gte=0,
            calendar__isnull=False,
            calendar__crop_id=F("crop_id"),
        )
        .filter(
            Q(crop__expires_at__isnull=True) | Q(crop__expires_at__gt=timezone.now())
        )
        .select_related("crop", "crop__crop_type", "crop__farm__user", "calendar")
        .prefetch_related(
            Prefetch(
                "crop__stage_photos", queryset=CropStagePhoto.objects.not_deleted()
            )
        )
    )
    return without_blocked(listings, buyer, "crop__farm__user_id")


def listing_data(listing, farmer_role):
    crop = listing.crop
    farmer = crop.farm.user
    can_message = (
        farmer
        and farmer.is_verified == 1
        and not farmer.deleted_at
        and farmer_role is not None
        and farmer.role == farmer_role
    )
    return {
        "listing_id": listing.listing_id,
        "title": listing.listing_title,
        "crop_name": crop.crop_type.crop_name if crop.crop_type else None,
        "farm_name": crop.farm.farm_name,
        "farmer_id": farmer.pk if can_message else None,
        "calendar_id": listing.calendar_id,
        "price_per_kg": listing.listing_price_per_kg,
        "available_stock_kg": crop.available_stock_kg,
        "image_url": r2.safe_view_url(crop.image_storage_key) or crop.crop_image_url,
        "stage_photos": [
            {
                "stage": photo.stage,
                "stage_label": photo.get_stage_display(),
                "taken_on": photo.taken_on,
                "caption": photo.caption,
                "photo_url": r2.safe_view_url(photo.storage_key),
            }
            for photo in crop.stage_photos.all()
            if photo.deleted_at is None
        ],
    }


# select_related() paths that let order_data() run without extra queries.
ORDER_RELATED = (
    "reservation__crop__farm",
    "reservation__crop__crop_type",
    "delivery_assignment__mover__user",
)


def order_assignment(order):
    try:
        return order.delivery_assignment
    except ObjectDoesNotExist:
        return None


def order_data(order):
    assignment = order_assignment(order)
    crop = order.reservation.crop
    farm = crop.farm
    manager = assignment.mover.user if assignment else None
    return {
        "order_id": order.order_id,
        "total_payment": order.total_payment,
        "delivery_date": order.delivery_date,
        "order_status": order.order_status,
        "reservation_status": order.reservation.status,
        "created_at": order.created_at,
        "delivery_company_id": assignment.mover_id if assignment else None,
        "trip_id": assignment.trip_id if assignment else None,
        "crop_name": crop.crop_type.crop_name if crop.crop_type else None,
        "farm_name": farm.farm_name if farm else None,
        "farmer_id": farm.user_id if farm else None,
        "buyer_id": order.buyer_id,
        "delivery_manager_id": (
            manager.pk
            if manager and manager.is_verified == 1 and not manager.deleted_at
            else None
        ),
        "items": [
            {
                "calendar_id": item.calendar_id,
                "quantity_kg": item.quantity_ordered_kg,
                "price_per_kg": item.price_at_purchase,
            }
            for item in order.items.all()
        ],
    }


class BuyerView(APIView):
    authentication_classes = [BuyerAuthentication]
    permission_classes = [IsAuthenticated]


class ListingsView(BuyerView):
    def get(self, request):
        listings = available_listings(request.user).order_by("listing_id")
        farmer_role = resolve_enum_order_id("role", "Farmer")
        return paginated_response(
            request,
            listings,
            lambda page: [listing_data(listing, farmer_role) for listing in page],
        )


def available_companies(role_id, buyer=None, farmer_id=None):
    """The Movers a Buyer may name on a v1/v2 Order: not deleted, with a
    verified, undeleted Mover Manager; for the ``buyer``, none whose Manager
    has a live block either way with them, nor with the Listing's Farmer
    (``farmer_id``) when one is named (business blocks ticket 02)."""
    companies = Mover.objects.filter(
        date_time_deleted__isnull=True,
        user__deleted_at__isnull=True,
        user__is_verified=1,
        user__role=role_id,
    )
    for person in (buyer, farmer_id):
        companies = without_blocked(companies, person, "user_id")
    return companies


class DeliveryCompaniesView(BuyerView):
    def get(self, request):
        role_id = resolve_enum_order_id("role", "Mover_Manager")
        if role_id is None:
            return Response({"detail": "Mover role is not configured."}, status=503)
        companies = available_companies(role_id, request.user).order_by("mover_id")
        return Response(
            [
                {
                    "company_id": company.pk,
                    "mover_name": company.mover_name,
                    # Deprecated: the pre-rename key, kept for older clients.
                    "business_name": company.mover_name,
                    "manager_id": company.user_id,
                }
                for company in companies
            ]
        )


class OrdersView(BuyerView):
    """The older Order flow (v1 ``orders/``, v2 ``v2/orders/``). Proposing
    is a New Commitment: it asks the gate in its own transaction
    (architecture ticket 02)."""

    protected_order = False

    def get(self, request):
        orders = (
            Order.objects.filter(
                buyer=request.user, deleted_at__isnull=True, reservation__isnull=False
            )
            .select_related(*ORDER_RELATED)
            .prefetch_related("items")
            .order_by("-order_id")
        )
        return paginated_response(
            request, orders, lambda page: [order_data(order) for order in page]
        )

    def post(self, request):
        serializer_class = (
            OrderV2InputSerializer if self.protected_order else OrderInputSerializer
        )
        serializer = serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            fingerprint = None
            if self.protected_order:
                User.objects.select_for_update(no_key=True).get(pk=request.user.pk)
                fingerprint = order_fingerprint(data)
                previous = (
                    OrderRequest.objects.select_related("order__reservation")
                    .filter(buyer=request.user, key=data["idempotency_key"])
                    .first()
                )
                if previous:
                    if previous.fingerprint != fingerprint:
                        return Response(
                            {
                                "detail": REQUEST_KEY_REUSED_TEXT,
                                "code": REQUEST_KEY_REUSED,
                            },
                            status=409,
                        )
                    return Response(order_data(previous.order))
                if (
                    data.get("delivery_date")
                    and data["delivery_date"] < timezone.localdate()
                ):
                    raise ValidationError(
                        {"delivery_date": ["Delivery date cannot be in the past."]}
                    )
            # A retry answered above commits to nothing new.
            gate(request.user, PROPOSE_ORDER)
            listing = (
                available_listings(request.user)
                .select_for_update(of=("self",))
                .filter(pk=data["listing_id"])
                .first()
            )
            if listing is None:
                raise ValidationError({"listing_id": ["Listing is not available."]})
            crop = Crop.objects.select_for_update().get(pk=listing.crop_id)
            if self.protected_order and not data["confirm_repeat"]:
                matches = OrderReservation.objects.filter(
                    order__buyer=request.user,
                    order__deleted_at__isnull=True,
                    status=OrderReservation.Status.RESERVED,
                    crop__farm_id=crop.farm_id,
                )
                if crop.crop_type_id is not None:
                    matches = matches.filter(
                        Q(crop__crop_type_id=crop.crop_type_id)
                        | Q(crop__crop_type__isnull=True)
                    )
                order_ids = list(matches.values_list("order_id", flat=True))
                if order_ids:
                    return Response(
                        {
                            "code": "repeat_order_confirmation_required",
                            "detail": (
                                "You may already have an active reservation for "
                                "this crop from this farm. Confirm to place another "
                                "order."
                            ),
                            "order_ids": order_ids,
                        },
                        status=409,
                    )
            if (
                listing.calendar.crop_id != crop.pk
                or crop.deleted_at is not None
                or crop.available_stock_kg is None
                or crop.available_stock_kg < data["quantity_kg"]
                or (crop.expires_at is not None and crop.expires_at <= timezone.now())
            ):
                raise ValidationError(
                    {"quantity_kg": ["Requested stock is unavailable."]}
                )
            total = data["quantity_kg"] * listing.listing_price_per_kg
            total = total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if total >= Decimal("10000000000"):
                raise ValidationError({"quantity_kg": ["Order total is too large."]})
            company = None
            destination = None
            if data.get("delivery_company_id") is not None:
                role_id = resolve_enum_order_id("role", "Mover_Manager")
                if role_id is None:
                    return Response(
                        {"detail": "Mover role is not configured."}, status=503
                    )
                company = (
                    available_companies(
                        role_id, request.user, listing.crop.farm.user_id
                    )
                    .filter(pk=data["delivery_company_id"])
                    .first()
                )
                if company is None:
                    raise ValidationError(
                        {"delivery_company_id": ["Company is not available."]}
                    )
                business = (
                    request.user.businesses.filter(
                        date_time_deleted__isnull=True, address__isnull=False
                    )
                    .order_by("business_id")
                    .first()
                )
                if business is None or listing.calendar.pickup_address_id is None:
                    raise ValidationError(
                        {
                            "delivery_company_id": [
                                "Pickup and business addresses are required."
                            ]
                        }
                    )
                destination = business.address
            now = timezone.now()
            order = Order.objects.create(
                buyer=request.user,
                total_payment=total,
                delivery_date=data.get("delivery_date"),
                created_at=now,
                updated_at=now,
            )
            OrderItem.objects.create(
                order=order,
                calendar=listing.calendar,
                quantity_ordered_kg=data["quantity_kg"],
                price_at_purchase=listing.listing_price_per_kg,
            )
            OrderReservation.objects.create(
                order=order,
                crop=crop,
                pickup_address=listing.calendar.pickup_address,
                destination_address=destination,
            )
            crop.available_stock_kg -= data["quantity_kg"]
            crop.save(update_fields=["available_stock_kg"])
            if company is not None:
                DeliveryAssignment.objects.create(order=order, mover=company)
            if self.protected_order:
                OrderRequest.objects.create(
                    buyer=request.user,
                    key=data["idempotency_key"],
                    fingerprint=fingerprint,
                    order=order,
                )
            notify_order_placed(order, data["quantity_kg"], company)
        return Response(order_data(order), status=201)


class OrdersV2View(OrdersView):
    protected_order = True


class OrderCancelView(BuyerView):
    def post(self, request, order_id):
        with transaction.atomic():
            assignment = (
                DeliveryAssignment.objects.select_for_update()
                .filter(order_id=order_id, order__buyer=request.user)
                .first()
            )
            reservation = (
                OrderReservation.objects.select_for_update()
                .filter(order_id=order_id, order__buyer=request.user)
                .first()
            )
            if reservation is None:
                return Response({"detail": "Order not found."}, status=404)
            if reservation.status != OrderReservation.Status.RESERVED:
                return Response({"detail": "Order cannot be cancelled."}, status=409)
            if assignment is not None and assignment.trip_id is not None:
                return Response(
                    {"detail": "Order is already assigned to a trip."}, status=409
                )
            crop = Crop.objects.select_for_update().get(pk=reservation.crop_id)
            quantity = reservation.order.items.get().quantity_ordered_kg
            if crop.available_stock_kg is None or quantity is None:
                return Response(
                    {"detail": "Stock cannot be restored automatically."}, status=409
                )
            if crop.available_stock_kg + quantity >= Decimal("10000000000"):
                return Response(
                    {"detail": "Restored stock would exceed the allowed maximum."},
                    status=409,
                )
            crop.available_stock_kg += quantity
            crop.save(update_fields=["available_stock_kg"])
            reservation.status = OrderReservation.Status.CANCELLED
            reservation.save(update_fields=["status"])
            reservation.order.updated_at = timezone.now()
            reservation.order.save(update_fields=["updated_at"])
            notify_order_cancelled(
                reservation.order, assignment.mover if assignment else None
            )
        return Response(order_data(reservation.order))
