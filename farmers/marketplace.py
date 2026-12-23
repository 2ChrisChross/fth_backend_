from decimal import ROUND_HALF_UP, Decimal, localcontext

from django.db import transaction
from django.db.models import F, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from businesses.commerce import ORDER_RELATED, order_assignment, order_data
from businesses.new_commitments import CHANGE_LISTING, gate
from shared.models import Address, Order
from shared.pagination import paginated_response

from . import listings, r2
from .authentication import FarmerJWTAuthentication
from .crop_stages import STAGE_KEYS, stage_key, stage_orderings
from .farm_addresses import change_farm_address
from .freshness import crop_freshness, record_harvest
from .listings import copy_calendar, owned_listings
from .models import (
    Crop,
    CropCalendar,
    CropType,
    Farm,
    ListingOperatingExpense,
)
from .reference_prices import latest_by_crop_type, latest_for, reference_price_data
from .regional_calendar import calendar_data


class FarmerView(APIView):
    authentication_classes = [FarmerJWTAuthentication]
    permission_classes = [IsAuthenticated]


class FarmAddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = (
            "street_address",
            "barangay",
            "municipality_city",
            "province",
            "postal_code",
            "country",
            "gps_coordinates",
        )
        extra_kwargs = {
            # The house number and street may be left out (capstone ticket 46).
            "street_address": {
                "required": False,
                "allow_blank": True,
                "allow_null": False,
                "default": "",
            },
            "barangay": {"required": True, "allow_blank": False, "allow_null": False},
            "municipality_city": {
                "required": True,
                "allow_blank": False,
                "allow_null": False,
            },
            "province": {"required": True, "allow_blank": False, "allow_null": False},
            "postal_code": {
                "required": True,
                "allow_blank": False,
                "allow_null": False,
            },
        }


class FarmSerializer(serializers.ModelSerializer):
    address = FarmAddressSerializer()
    farm_size_hectares = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0")
    )
    farm_name = serializers.CharField(
        max_length=100, required=False, allow_blank=True, allow_null=True
    )
    photo_url = serializers.SerializerMethodField()

    class Meta:
        model = Farm
        fields = ("farm_id", "farm_name", "farm_size_hectares", "address", "photo_url")
        read_only_fields = ("farm_id",)

    def get_photo_url(self, farm):
        return r2.safe_view_url(farm.photo_storage_key)

    @transaction.atomic
    def create(self, validated_data):
        address = Address.objects.create(
            **validated_data.pop("address"), address_type="farm"
        )
        validated_data["farm_name"] = (
            validated_data.get("farm_name") or ""
        ).strip() or None
        return Farm.objects.create(
            user=self.context["request"].user, address=address, **validated_data
        )

    @transaction.atomic
    def update(self, instance, validated_data):
        address_data = validated_data.pop("address", None)
        if address_data is not None:
            # Its crop calendars follow the Farm (capstone ticket 30).
            change_farm_address(
                instance, address_data, FarmAddressSerializer.Meta.fields
            )
        if "farm_size_hectares" in validated_data:
            instance.farm_size_hectares = validated_data["farm_size_hectares"]
        if "farm_name" in validated_data:
            instance.farm_name = (validated_data["farm_name"] or "").strip() or None
        instance.save()
        return instance


def farm_data(farm):
    return FarmSerializer(farm).data


class CropListingInput(serializers.Serializer):
    farm_id = serializers.IntegerField(min_value=1, required=False)
    crop_type_id = serializers.IntegerField(min_value=1, required=False)
    crop_id = serializers.IntegerField(min_value=1, required=False)
    batch_number = serializers.CharField(
        max_length=255, required=False, allow_blank=True
    )
    title = serializers.CharField(max_length=255)
    # Amounts are read here; never negative is the Listing module's rule.
    available_stock_kg = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False
    )
    price_per_kg = serializers.DecimalField(max_digits=12, decimal_places=2)
    is_active = serializers.BooleanField()
    farmer_delivers = serializers.BooleanField(default=False)

    def validate(self, attrs):
        if "crop_id" in attrs:
            if "farm_id" in attrs or "crop_type_id" in attrs:
                raise serializers.ValidationError(
                    "Choose an existing crop or a farm and crop type, not both."
                )
            if "available_stock_kg" in attrs:
                raise serializers.ValidationError(
                    "Update existing crop stock separately after creating the listing."
                )
        elif "farm_id" not in attrs or "crop_type_id" not in attrs:
            raise serializers.ValidationError(
                "Provide an existing crop ID, or both a farm ID and crop type ID."
            )
        elif "available_stock_kg" not in attrs:
            raise serializers.ValidationError(
                {"available_stock_kg": "Enter available stock for the new crop."}
            )
        return attrs


class CropListingUpdate(serializers.Serializer):
    batch_number = serializers.CharField(
        max_length=255, required=False, allow_blank=True
    )
    title = serializers.CharField(max_length=255, required=False)
    available_stock_kg = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False
    )
    price_per_kg = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False
    )
    is_active = serializers.BooleanField(required=False)
    farmer_delivers = serializers.BooleanField(required=False)


class ListingOperatingExpenseSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0")
    )

    class Meta:
        model = ListingOperatingExpense
        fields = ("expense_id", "tag", "amount", "expense_date")
        read_only_fields = ("expense_id",)


class ListingMarkupSerializer(serializers.Serializer):
    markup_per_kg = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0")
    )


def suggested_price(total, quantity, markup):
    if total is None or quantity is None or quantity <= 0:
        return None
    with localcontext() as context:
        context.prec = max(28, len(total.as_tuple().digits) + 20)
        return (total / quantity + markup).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )


def listing_pricing_data(listing):
    calendar = listing.calendar
    if calendar is not None and calendar.crop_id != listing.crop_id:
        raise serializers.ValidationError(
            {"calendar": "The listing calendar does not belong to its crop."}
        )
    total = listing.operating_expenses.not_deleted().aggregate(total=Sum("amount"))[
        "total"
    ]
    quantity = calendar.expected_quantity_kg if calendar else None
    price = suggested_price(total, quantity, listing.markup_per_kg)
    reason = None
    if total is None:
        reason = "no_expenses"
    elif quantity is None or quantity <= 0:
        reason = "missing_quantity"
    return {
        "listing_id": listing.pk,
        "markup_per_kg": format(listing.markup_per_kg, ".2f"),
        "total_expenses": format(total, ".2f") if total is not None else None,
        "expected_quantity_kg": format(quantity, ".2f")
        if quantity is not None
        else None,
        "suggested_price_per_kg": str(price) if price is not None else None,
        "unavailable_reason": reason,
        # Beside the suggestion: a reference, not a set price (ticket 03).
        "reference_price": reference_price_data(
            latest_for(listing.crop.crop_type_id if listing.crop else None)
        ),
    }


class ListingCalendarSerializer(serializers.ModelSerializer):
    packing_duration_days = serializers.IntegerField(
        required=False, allow_null=True, min_value=0, max_value=32767
    )
    preorder_lead_time_days = serializers.IntegerField(
        required=False, allow_null=True, min_value=0, max_value=32767
    )
    expected_quantity_kg = serializers.DecimalField(
        required=False,
        allow_null=True,
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
    )
    actual_harvested_kg = serializers.DecimalField(
        required=False,
        allow_null=True,
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
    )
    # The Crop Stage the Farmer plans or reports; never worked out from dates.
    crop_stage = serializers.ChoiceField(
        choices=STAGE_KEYS, required=False, allow_null=True, write_only=True
    )

    class Meta:
        model = CropCalendar
        fields = (
            "calendar_id",
            "land_preparation_start",
            "land_preparation_end",
            "planting_start",
            "planting_end",
            "harvesting_start",
            "harvesting_end",
            "packing_duration_days",
            "expected_quantity_kg",
            "actual_harvested_kg",
            "preorder_lead_time_days",
            "delivery_date",
            "crop_stage",
        )
        read_only_fields = ("calendar_id",)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # A list passes the stage orderings once (``stage_orderings`` in the
        # context), so each calendar asks the database nothing more.
        data["crop_stage"] = stage_key(
            instance.calendar_status, self.context.get("stage_orderings")
        )
        return data

    def validate_crop_stage(self, value):
        if value is None:
            return None
        ordering = stage_orderings().get(value)
        if ordering is None:
            raise serializers.ValidationError("Crop stages are not configured.")
        return ordering

    def validate(self, attrs):
        if "crop_stage" in attrs:
            attrs["calendar_status"] = attrs.pop("crop_stage")
        for stage in ("land_preparation", "planting", "harvesting"):
            start_field, end_field = f"{stage}_start", f"{stage}_end"
            start = attrs.get(start_field, getattr(self.instance, start_field, None))
            end = attrs.get(end_field, getattr(self.instance, end_field, None))
            if start and end and start > end:
                raise serializers.ValidationError(
                    {end_field: "The end date must not be before the start date."}
                )
        return attrs


def listing_calendar_data(listing, orderings=None):
    """The body of ``GET listings/<id>/calendar/`` for ``listing`` (every
    field null when it has no calendar), or None when its calendar belongs to
    another Crop, which that route answers with a 400 (mobile-app asks ticket
    02). ``orderings`` are the stage orderings, read once for a list."""
    calendar = listing.calendar
    if calendar is not None and calendar.crop_id != listing.crop_id:
        return None
    context = {} if orderings is None else {"stage_orderings": orderings}
    return ListingCalendarSerializer(calendar or CropCalendar(), context=context).data


def crop_image_url(crop):
    return r2.safe_view_url(crop.image_storage_key) or crop.crop_image_url


def farmer_listing_data(listing):
    crop = listing.crop
    return {
        "listing_id": listing.pk,
        "farm_id": crop.farm_id,
        "crop_id": crop.pk,
        "crop_type_id": crop.crop_type_id,
        "crop_name": crop.crop_type.crop_name if crop.crop_type else None,
        "batch_number": crop.batch_number,
        "title": listing.listing_title,
        "available_stock_kg": crop.available_stock_kg,
        "price_per_kg": listing.listing_price_per_kg,
        "is_active": listing.is_active == 1,
        "farmer_delivers": listing.farmer_delivers,
        "calendar_id": listing.calendar_id,
        "image_url": crop_image_url(crop),
        # An estimate from the harvest and the shelf life (ticket 01).
        "freshness": crop_freshness(crop),
    }


# Reporting these Crop Stages says the Crop is harvested (ticket 01).
HARVESTED_STAGES = ("harvesting", "ready_for_delivery")


class FarmsView(FarmerView):
    def get(self, request):
        farms = (
            Farm.objects.filter(user=request.user, deleted_at__isnull=True)
            .select_related("address")
            .order_by("farm_id")
        )
        return paginated_response(
            request, farms, lambda page: FarmSerializer(page, many=True).data
        )

    def post(self, request):
        if "farm_id" in request.data:
            farm_id = serializers.IntegerField(min_value=1).run_validation(
                request.data["farm_id"]
            )
            if Farm.objects.filter(pk=farm_id, user=request.user).exists():
                raise serializers.ValidationError(
                    {
                        "farm_id": (
                            "This farmer already has a farm with this ID. "
                            "Use Update farm."
                        )
                    }
                )
            raise serializers.ValidationError(
                {
                    "farm_id": (
                        "Farm IDs are assigned automatically. "
                        "Clear the ID to add a farm."
                    )
                }
            )
        serializer = FarmSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=201)


class FarmDetailView(FarmerView):
    @transaction.atomic
    def patch(self, request, farm_id):
        farm = (
            Farm.objects.select_for_update()
            .filter(pk=farm_id, user=request.user, deleted_at__isnull=True)
            .first()
        )
        if farm is None:
            raise NotFound("Active farm not found for this farmer.")
        serializer = FarmSerializer(farm, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


def pickable_crop_types(user):
    """The crop types a Farmer may pick for a Crop: those in an active
    Produce Category (tickets 05 and 25), approved or the Farmer's own
    waiting for Staff (ticket 43)."""
    return (
        CropType.objects.visible_to(user)
        .exclude(proposal_status=CropType.Proposal.REJECTED)
        .filter(category__isnull=False, category__retired_at__isnull=True)
    )


class CropTypesView(FarmerView):
    """The crop types a Farmer may list: only those in an active Produce
    Category (capstone tickets 05 and 25), with the category's key and name
    so an app can group its picker by category. The Farmer's own Proposed
    Crop Types waiting for Staff are among them, marked ``waiting`` (ticket
    43): usable on their Farm, not yet listable."""

    def get(self, request):
        types = list(
            pickable_crop_types(request.user)
            .order_by("crop_name", "crop_type_id")
            .values(
                "crop_type_id",
                "crop_name",
                "category",
                "proposal_status",
                category_name=F("category__name"),
            )
        )
        # Each with its latest Reference Price (capstone ticket 33).
        prices = latest_by_crop_type([item["crop_type_id"] for item in types])
        for item in types:
            item["reference_price"] = reference_price_data(
                prices.get(item["crop_type_id"])
            )
        return Response(types)


class CropTypeReferencePriceView(FarmerView):
    """A crop type's latest Reference Price for the price screen before a
    Listing exists (capstone ticket 33): the same object as a Listing's
    pricing, or null. A reference, not a set price."""

    def get(self, request, crop_type_id):
        crop_type = get_object_or_404(
            CropType.objects.visible_to(request.user), pk=crop_type_id
        )
        return Response(
            {
                "crop_type_id": crop_type.pk,
                "crop_name": crop_type.crop_name,
                "reference_price": reference_price_data(latest_for(crop_type.pk)),
            }
        )


class CropTypeCalendarView(FarmerView):
    """A crop type's regional crop calendar (capstone ticket 08): its typical
    seasons in Central Luzon, for planning only."""

    def get(self, request, crop_type_id):
        crop_type = get_object_or_404(
            CropType.objects.visible_to(request.user), pk=crop_type_id
        )
        return Response(calendar_data(crop_type))


def owned_crops(user):
    return Crop.objects.filter(
        farm__user=user, farm__deleted_at__isnull=True, deleted_at__isnull=True
    )


def crop_data(crop):
    return {
        "crop_id": crop.pk,
        "farm_id": crop.farm_id,
        "crop_type_id": crop.crop_type_id,
        "crop_name": crop.crop_type.crop_name if crop.crop_type else None,
        "batch_number": crop.batch_number,
        "available_stock_kg": crop.available_stock_kg,
        "price_per_kg": crop.price_per_kg,
        "image_url": crop_image_url(crop),
    }


def pickable_crop_type(user, crop_type_id):
    """One of the Farmer's pickable crop types, or a refusal (ticket 43)."""
    crop_type = (
        pickable_crop_types(user)
        .select_related("category")
        .filter(pk=crop_type_id)
        .first()
    )
    if crop_type is None:
        raise serializers.ValidationError(
            {"crop_type_id": ["Choose one of your crop types."]}
        )
    return crop_type


class CropInput(serializers.Serializer):
    farm_id = serializers.IntegerField(min_value=1)
    crop_type_id = serializers.IntegerField(min_value=1)
    batch_number = serializers.CharField(
        max_length=255, required=False, allow_blank=True
    )


class CropTypeChange(serializers.Serializer):
    crop_type_id = serializers.IntegerField(min_value=1)


class CropsView(FarmerView):
    def get(self, request):
        crops = (
            owned_crops(request.user).select_related("crop_type").order_by("crop_id")
        )
        return paginated_response(
            request, crops, lambda page: [crop_data(crop) for crop in page]
        )

    @transaction.atomic
    def post(self, request):
        """A Crop on one of the Farmer's Farms, not listed (ticket 43): of
        any crop type they may pick, their own waiting ones included."""
        serializer = CropInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        farm = get_object_or_404(
            Farm.objects.select_for_update(),
            pk=data["farm_id"],
            user=request.user,
            deleted_at__isnull=True,
        )
        crop = Crop.objects.create(
            farm=farm,
            crop_type=pickable_crop_type(request.user, data["crop_type_id"]),
            batch_number=data.get("batch_number", ""),
        )
        return Response(crop_data(crop), status=201)


class CropDetailView(FarmerView):
    @transaction.atomic
    def patch(self, request, crop_id):
        """Change the crop type of a Crop never listed (ticket 43), e.g.
        away from a Proposed Crop Type Staff rejected."""
        serializer = CropTypeChange(data=request.data)
        serializer.is_valid(raise_exception=True)
        crop = get_object_or_404(
            owned_crops(request.user).select_for_update(of=("self",)), pk=crop_id
        )
        if crop.marketplace_listings.exists():
            raise serializers.ValidationError(
                {"crop_type_id": ["A Crop that has been listed keeps its crop type."]}
            )
        crop.crop_type = pickable_crop_type(
            request.user, serializer.validated_data["crop_type_id"]
        )
        crop.save(update_fields=["crop_type"])
        return Response(crop_data(crop))


class CropCalendarView(FarmerView):
    """A Crop's own crop calendar (ticket 43), for a Crop not yet listed:
    its latest calendar, which a new Listing of the Crop starts from."""

    def get_crop(self, request, crop_id, lock=False):
        crops = owned_crops(request.user).select_related("farm")
        if lock:
            crops = crops.select_for_update(of=("self",))
        return get_object_or_404(crops, pk=crop_id)

    def get(self, request, crop_id):
        crop = self.get_crop(request, crop_id)
        calendar = crop.calendars.order_by("-calendar_id").first()
        return Response(ListingCalendarSerializer(calendar or CropCalendar()).data)

    @transaction.atomic
    def patch(self, request, crop_id):
        crop = self.get_crop(request, crop_id, lock=True)
        calendar = crop.calendars.select_for_update().order_by("-calendar_id").first()
        candidate = calendar or CropCalendar(
            crop=crop, pickup_address=crop.farm.address
        )
        serializer = ListingCalendarSerializer(
            candidate, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        if not serializer.validated_data:
            raise serializers.ValidationError("Provide at least one schedule field.")
        if calendar and (
            calendar.marketplace_listings.exists() or calendar.order_items.exists()
        ):
            # A Listing's or an Order's calendar is never changed from here.
            serializer.instance = copy_calendar(calendar)
        saved = serializer.save()
        if request.data.get("crop_stage") in HARVESTED_STAGES:
            crop = (
                Crop.objects.select_for_update(of=("self",))
                .select_related("crop_type")
                .get(pk=crop.pk)
            )
            record_harvest(crop, stock_entered=False)
            crop.save(update_fields=["harvested_at", "expires_at", "stock_entered_at"])
        return Response(ListingCalendarSerializer(saved).data)


class ListingExpensesView(FarmerView):
    def get_listing(self, request, listing_id):
        return get_object_or_404(owned_listings(request.user), pk=listing_id)

    def get(self, request, listing_id):
        listing = self.get_listing(request, listing_id)
        expenses = listing.operating_expenses.not_deleted().order_by("expense_id")
        return Response(ListingOperatingExpenseSerializer(expenses, many=True).data)

    def post(self, request, listing_id):
        expense = add_expense(request.user, listing_id, request.data)
        return Response(ListingOperatingExpenseSerializer(expense).data, status=201)


def add_expense(user, listing_id, data):
    """Log an operating expense on one of the Farmer's Listings, validated as
    the expenses API does (the EXP SMS Command, ticket 17). Returns the
    expense; raises ValidationError, or Http404 for a Listing not theirs."""
    listing = get_object_or_404(owned_listings(user), pk=listing_id)
    serializer = ListingOperatingExpenseSerializer(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.save(listing=listing)


class ListingExpenseDetailView(FarmerView):
    def get_expense(self, request, listing_id, expense_id):
        return get_object_or_404(
            ListingOperatingExpense.objects.not_deleted().filter(
                listing__in=owned_listings(request.user), listing_id=listing_id
            ),
            pk=expense_id,
        )

    def patch(self, request, listing_id, expense_id):
        expense = self.get_expense(request, listing_id, expense_id)
        serializer = ListingOperatingExpenseSerializer(
            expense, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, listing_id, expense_id):
        expense = self.get_expense(request, listing_id, expense_id)
        # A soft delete (soft deletes ticket 01): the line is kept, marked.
        expense.deleted_at = timezone.now()
        expense.save(update_fields=["deleted_at"])
        return Response(status=204)


class ListingPricingView(FarmerView):
    def get_listing(self, request, listing_id):
        return get_object_or_404(
            owned_listings(request.user).select_related("calendar"), pk=listing_id
        )

    def get(self, request, listing_id):
        return Response(listing_pricing_data(self.get_listing(request, listing_id)))

    @transaction.atomic
    def patch(self, request, listing_id):
        listing = self.get_listing(request, listing_id)
        serializer = ListingMarkupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # Changing a Listing's price is a New Commitment (ticket 02), asked
        # once the body is valid, as for every other one.
        gate(request.user, CHANGE_LISTING)
        listing.markup_per_kg = serializer.validated_data["markup_per_kg"]
        listing.save(update_fields=["markup_per_kg"])
        return Response(listing_pricing_data(listing))


class ListingCalendarView(FarmerView):
    def get_calendar(self, listing):
        calendar = listing.calendar
        if calendar is not None and calendar.crop_id != listing.crop_id:
            raise serializers.ValidationError(
                {"calendar": "The listing calendar does not belong to its crop."}
            )
        return calendar

    def get(self, request, listing_id):
        listing = get_object_or_404(
            owned_listings(request.user).select_related("calendar"), pk=listing_id
        )
        calendar = self.get_calendar(listing)
        return Response(ListingCalendarSerializer(calendar or CropCalendar()).data)

    @transaction.atomic
    def patch(self, request, listing_id):
        listing = get_object_or_404(
            owned_listings(request.user)
            .select_for_update(of=("self",))
            .select_related("crop__farm"),
            pk=listing_id,
        )
        calendar = None
        if listing.calendar_id:
            calendar = get_object_or_404(
                CropCalendar.objects.select_for_update(), pk=listing.calendar_id
            )
            listing.calendar = calendar
            self.get_calendar(listing)
        candidate = calendar or CropCalendar(
            crop=listing.crop, pickup_address=listing.crop.farm.address
        )
        serializer = ListingCalendarSerializer(
            candidate, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        if not serializer.validated_data:
            raise serializers.ValidationError("Provide at least one schedule field.")
        # Changing a Listing's schedule is a New Commitment, as editing the
        # Listing is (ticket 40's list, kept by architecture ticket 02), asked
        # once the body is valid, as for every other one.
        gate(request.user, CHANGE_LISTING)
        if calendar and (
            calendar.marketplace_listings.exclude(pk=listing.pk).exists()
            or calendar.order_items.exists()
        ):
            serializer.instance = copy_calendar(calendar)
        # A schedule edit keeps the Farmer's reported Crop Stage (ticket 07).
        saved = serializer.save()
        if request.data.get("crop_stage") in HARVESTED_STAGES:
            crop = (
                Crop.objects.select_for_update(of=("self",))
                .select_related("crop_type")
                .get(pk=listing.crop_id)
            )
            record_harvest(crop, stock_entered=False)
            crop.save(update_fields=["harvested_at", "expires_at", "stock_entered_at"])
        if listing.calendar_id != saved.pk:
            listing.calendar = saved
            listing.save(update_fields=["calendar"])
        return Response(ListingCalendarSerializer(saved).data)


class FarmerListingsView(FarmerView):
    def get(self, request):
        listings = (
            owned_listings(request.user)
            .select_related("crop", "crop__crop_type", "calendar")
            .order_by("listing_id")
        )
        return paginated_response(request, listings, listings_with_calendars)

    def post(self, request):
        serializer = CropListingInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        listing = create_listing(request.user, serializer.validated_data)
        return Response(farmer_listing_data(listing), status=201)


def listings_with_calendars(page):
    """The items of ``GET listings/``: each Listing with its ``calendar``, as
    ``listings/<id>/calendar/`` answers it (mobile-app asks ticket 02), with
    no query per Listing (the calendars come with ``select_related``)."""
    orderings = stage_orderings() if page else {}
    return [
        {
            **farmer_listing_data(listing),
            "calendar": listing_calendar_data(listing, orderings),
        }
        for listing in page
    ]


# The app's side of the Listing module (architecture ticket 05): the views
# read the JSON (CropListingInput, CropListingUpdate) and answer a refusal
# with the status and body the app has always had.

# What DRF's get_object_or_404 answered before the module.
NOT_FOUND_DETAIL = {
    listings.FARM_NOT_FOUND: "No Farm matches the given query.",
    listings.CROP_NOT_FOUND: "No Crop matches the given query.",
    listings.CROP_TYPE_NOT_FOUND: "No CropType matches the given query.",
    listings.LISTING_NOT_FOUND: "No MarketplaceListing matches the given query.",
}
# The one refusal whose field error was always a bare string, not a list.
BARE_MESSAGE = (listings.CROP_HAS_NO_TYPE,)


def http_error(refused):
    """A ListingRefused as the DRF error the app reads: 404 ``detail`` for
    what isn't the Farmer's, else 400 ``{field: [message]}``."""
    if refused.code in NOT_FOUND_DETAIL:
        return NotFound(NOT_FOUND_DETAIL[refused.code])
    message = refused.message
    if refused.code not in BARE_MESSAGE:
        message = [message]
    return serializers.ValidationError({refused.field: message})


def new_listing(data):
    """CropListingInput's validated ``data`` as a NewListing."""
    if "crop_id" in data:
        crop = listings.ExistingCrop(
            crop_id=data["crop_id"], batch_number=data.get("batch_number")
        )
    else:
        crop = listings.NewCrop(
            farm_id=data["farm_id"],
            crop_type_id=data["crop_type_id"],
            available_stock_kg=data["available_stock_kg"],
            batch_number=data.get("batch_number", ""),
        )
    return listings.NewListing(
        crop=crop,
        title=data["title"],
        price_per_kg=data["price_per_kg"],
        is_active=data["is_active"],
        farmer_delivers=data["farmer_delivers"],
    )


def listing_change(data):
    """CropListingUpdate's validated ``data`` as a ListingChange."""
    return listings.ListingChange(
        **{name: data[name] for name in CropListingUpdate().fields if name in data}
    )


def create_listing(user, data, now=None):
    """``POST listings/``: post CropListingInput's validated ``data``
    (``listings.post``). Raises the DRF error for a refusal, and lets the
    New Commitment gate's refusal through to its own handler."""
    try:
        return listings.post(user, new_listing(data), now)
    except listings.ListingRefused as refused:
        raise http_error(refused) from None


class FarmerListingDetailView(FarmerView):
    def patch(self, request, listing_id):
        serializer = CropListingUpdate(data=request.data)
        serializer.is_valid(raise_exception=True)
        listing = update_listing(request.user, listing_id, serializer.validated_data)
        return Response(farmer_listing_data(listing))

    def delete(self, request, listing_id):
        delete_listing(request.user, listing_id)
        return Response(status=204)


def update_listing(user, listing_id, data, now=None):
    """``PATCH listings/<id>/``: change one of the Farmer's Listings with
    CropListingUpdate's validated ``data`` (``listings.change``; exactly
    ``{"is_active": false}`` takes it down and never waits)."""
    try:
        return listings.change(user, listing_id, listing_change(data), now)
    except listings.ListingRefused as refused:
        raise http_error(refused) from None


def delete_listing(user, listing_id, now=None):
    """``DELETE listings/<id>/`` (mobile-app asks ticket 01): delete one of
    the Farmer's Listings (``listings.delete``: taken down and marked deleted;
    never waits). The same 404 as PATCH for one not theirs or already
    deleted."""
    try:
        return listings.delete(user, listing_id, now)
    except listings.ListingRefused as refused:
        raise http_error(refused) from None


def delivery_status(order):
    assignment = order_assignment(order)
    if assignment is None:
        return "not_assigned"
    if assignment.trip is None:
        return "awaiting_trip"
    return {1: "planned", 2: "in_transit", 3: "completed"}.get(
        assignment.trip.trip_status, "unknown"
    )


def farmer_order_data(order):
    return {
        **order_data(order),
        "crop_id": order.reservation.crop_id,
        "buyer_id": order.buyer_id,
        "delivery_status": delivery_status(order),
    }


class FarmerOrdersView(FarmerView):
    def get(self, request):
        orders = (
            Order.objects.filter(
                reservation__crop__farm__user=request.user,
                deleted_at__isnull=True,
                reservation__isnull=False,
            )
            .select_related(*ORDER_RELATED, "delivery_assignment__trip")
            .prefetch_related("items")
            .order_by("-order_id")
        )
        return paginated_response(
            request, orders, lambda page: [farmer_order_data(order) for order in page]
        )
