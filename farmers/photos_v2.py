import uuid
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from farmers import r2
from farmers.area_units import (
    DEFAULT_UNIT,
    MAX_HECTARES,
    MIN_HECTARES,
    SQUARE_METERS_PER_UNIT,
    to_hectares,
)
from farmers.marketplace import FarmerView, farm_data
from farmers.models import Crop, CropStagePhoto, Farm, PastPhoto
from farmers.registration_v2 import HOUSE_NUMBER_MAX, STREET_MAX
from farmers.web_views import check_address
from shared.models import Address
from shared.registration import street_line

PURPOSE_FARM = "farm_photo"
PURPOSE_CROP = "crop_photo"
PURPOSE_STAGE = "stage_photo"
PURPOSES = (PURPOSE_FARM, PURPOSE_CROP, PURPOSE_STAGE)
MAX_STAGE_PHOTOS = 10
CAPTION_MAX = 255


class PhotoThrottle(UserRateThrottle):
    scope = "farmer_photo"
    rate = "120/hour"


class StorageUnavailable(APIException):
    status_code = 503
    default_detail = "Photo storage is not available. Try again later."


class PhotoView(FarmerView):
    throttle_classes = [PhotoThrottle]


def stage_photo_data(photo):
    return {
        "photo_id": photo.photo_id,
        "stage": photo.stage,
        "stage_label": photo.get_stage_display(),
        "taken_on": photo.taken_on,
        "caption": photo.caption,
        "photo_url": r2.safe_view_url(photo.storage_key),
    }


def _discard(key):
    """Erase a stored file: only the pending copy of an upload once it is
    claimed, or a just-uploaded file when its request fails. A photo a
    Farmer gave us is never erased (soft deletes ticket 01)."""
    if not key:
        return
    try:
        r2.delete_object(key)
    except Exception:
        pass


def keep_past_photo(user, key, reason, farm=None, crop=None):
    """Record the main photo a Farmer replaced or removed (soft deletes
    ticket 01): its file stays in storage, owned and placed."""
    if key:
        PastPhoto.objects.create(
            owner=user,
            farm=farm,
            crop=crop,
            storage_key=key,
            reason=reason,
            ended_at=timezone.now(),
        )


def claim_image(user, token, purpose, folder):
    """Check a presigned upload, then move it out of pending/ to its permanent key."""
    try:
        payload = r2.read_upload_token(token)
        if payload["doc_type"] != purpose or payload["user_id"] != user.pk:
            raise r2.UploadError("Upload token is invalid or expired.")
        r2.verify_upload(payload)
        key = (
            f"farmers/{user.pk}/{folder}/{uuid.uuid4()}."
            f"{r2.IMAGE_TYPES[payload['content_type']]}"
        )
        r2.copy_object(payload["key"], key)
    except r2.UploadError as exc:
        raise serializers.ValidationError({"upload_token": [str(exc)]}) from exc
    except r2.R2NotConfigured as exc:
        raise StorageUnavailable() from exc
    _discard(payload["key"])
    return key, payload


def owned_farm(user, farm_id, lock=False):
    queryset = Farm.objects.filter(
        pk=farm_id, user=user, deleted_at__isnull=True
    ).select_related("address")
    farm = (queryset.select_for_update() if lock else queryset).first()
    if farm is None:
        raise NotFound("Active farm not found for this farmer.")
    return farm


def owned_crop(user, crop_id, lock=False):
    queryset = Crop.objects.filter(
        pk=crop_id,
        farm__user=user,
        farm__deleted_at__isnull=True,
        deleted_at__isnull=True,
    )
    crop = (queryset.select_for_update() if lock else queryset).first()
    if crop is None:
        raise NotFound("Active crop not found for this farmer.")
    return crop


class UploadSlotInput(serializers.Serializer):
    purpose = serializers.ChoiceField(choices=PURPOSES)
    content_type = serializers.CharField()
    size = serializers.IntegerField(min_value=1)


class UploadTokenInput(serializers.Serializer):
    upload_token = serializers.CharField()


class StagePhotoInput(UploadTokenInput):
    stage = serializers.ChoiceField(choices=CropStagePhoto.Stage.choices)
    taken_on = serializers.DateField()
    caption = serializers.CharField(
        max_length=CAPTION_MAX, required=False, allow_blank=True
    )

    def validate_taken_on(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("The date taken cannot be in the future.")
        return value


class PhotoUploadSlotView(PhotoView):
    def post(self, request):
        serializer = UploadSlotInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            slot = r2.create_image_slot(
                data["purpose"], request.user.pk, data["content_type"], data["size"]
            )
        except r2.UploadError as exc:
            raise serializers.ValidationError({"detail": [str(exc)]}) from exc
        except r2.R2NotConfigured as exc:
            raise StorageUnavailable() from exc
        return Response(slot)


class FarmPhotoView(PhotoView):
    def put(self, request, farm_id):
        serializer = UploadTokenInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        farm = owned_farm(request.user, farm_id)
        key, _ = claim_image(
            request.user,
            serializer.validated_data["upload_token"],
            PURPOSE_FARM,
            f"farms/{farm.pk}",
        )
        with transaction.atomic():
            old_key = farm.photo_storage_key
            farm.photo_storage_key = key
            farm.save(update_fields=["photo_storage_key"])
            keep_past_photo(request.user, old_key, PastPhoto.Reason.REPLACED, farm=farm)
        return Response({"photo_url": r2.safe_view_url(key)})

    @transaction.atomic
    def delete(self, request, farm_id):
        farm = owned_farm(request.user, farm_id)
        old_key = farm.photo_storage_key
        farm.photo_storage_key = None
        farm.save(update_fields=["photo_storage_key"])
        keep_past_photo(request.user, old_key, PastPhoto.Reason.REMOVED, farm=farm)
        return Response(status=204)


class CropPhotoView(PhotoView):
    def put(self, request, crop_id):
        serializer = UploadTokenInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        crop = owned_crop(request.user, crop_id)
        key, _ = claim_image(
            request.user,
            serializer.validated_data["upload_token"],
            PURPOSE_CROP,
            f"crops/{crop.pk}",
        )
        with transaction.atomic():
            old_key = crop.image_storage_key
            crop.image_storage_key = key
            crop.save(update_fields=["image_storage_key"])
            keep_past_photo(request.user, old_key, PastPhoto.Reason.REPLACED, crop=crop)
        return Response({"photo_url": r2.safe_view_url(key)})

    @transaction.atomic
    def delete(self, request, crop_id):
        crop = owned_crop(request.user, crop_id)
        old_key = crop.image_storage_key
        crop.image_storage_key = None
        crop.save(update_fields=["image_storage_key"])
        keep_past_photo(request.user, old_key, PastPhoto.Reason.REMOVED, crop=crop)
        return Response(status=204)


class CropStagePhotosView(PhotoView):
    def get(self, request, crop_id):
        crop = owned_crop(request.user, crop_id)
        photos = crop.stage_photos.not_deleted()
        stage = request.query_params.get("stage")
        if stage:
            photos = photos.filter(stage=stage)
        return Response([stage_photo_data(photo) for photo in photos])

    @transaction.atomic
    def post(self, request, crop_id):
        serializer = StagePhotoInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        crop = owned_crop(request.user, crop_id, lock=True)
        shown = crop.stage_photos.not_deleted()
        if shown.filter(stage=data["stage"]).count() >= MAX_STAGE_PHOTOS:
            raise serializers.ValidationError(
                {
                    "stage": [
                        f"A crop can have at most {MAX_STAGE_PHOTOS} photos per stage."
                    ]
                }
            )
        key, payload = claim_image(
            request.user,
            data["upload_token"],
            PURPOSE_STAGE,
            f"crops/{crop.pk}/{data['stage']}",
        )
        try:
            photo = CropStagePhoto.objects.create(
                crop=crop,
                stage=data["stage"],
                taken_on=data["taken_on"],
                caption=data.get("caption", ""),
                storage_key=key,
                content_type=payload["content_type"],
                file_size=payload["size"],
            )
        except Exception:
            _discard(key)
            raise
        return Response(stage_photo_data(photo), status=201)


class CropStagePhotoDetailView(PhotoView):
    @transaction.atomic
    def delete(self, request, crop_id, photo_id):
        crop = owned_crop(request.user, crop_id)
        photo = crop.stage_photos.not_deleted().filter(pk=photo_id).first()
        if photo is None:
            raise NotFound("Photo not found for this crop.")
        # A soft delete (soft deletes ticket 01): the row and its file stay.
        photo.deleted_at = timezone.now()
        photo.save(update_fields=["deleted_at"])
        return Response(status=204)


class FarmCreateV2Input(serializers.Serializer):
    farm_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    # The house number and street may be left out (capstone ticket 46).
    house_number = serializers.CharField(
        max_length=HOUSE_NUMBER_MAX, required=False, allow_blank=True
    )
    street = serializers.CharField(
        max_length=STREET_MAX, required=False, allow_blank=True
    )
    barangay = serializers.CharField(max_length=255)
    municipality_city = serializers.CharField(max_length=255)
    province = serializers.CharField(max_length=255)
    postal_code = serializers.CharField(max_length=20)
    gps_coordinates = serializers.CharField(max_length=255)
    farm_size = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0"),
        error_messages={"invalid": "Enter a valid number."},
    )
    farm_size_unit = serializers.ChoiceField(
        choices=tuple(SQUARE_METERS_PER_UNIT), default=DEFAULT_UNIT
    )

    def validate(self, attrs):
        hectares = to_hectares(attrs["farm_size"], attrs["farm_size_unit"])
        if not MIN_HECTARES <= hectares <= MAX_HECTARES:
            raise serializers.ValidationError(
                {
                    "farm_size": [
                        f"Farm size must be between {MIN_HECTARES} and "
                        f"{MAX_HECTARES} hectares."
                    ]
                }
            )
        attrs["hectares"] = hectares
        attrs["address"] = {
            "street_address": street_line(
                attrs.get("house_number"), attrs.get("street")
            ),
            "barangay": attrs["barangay"].strip(),
            "municipality_city": attrs["municipality_city"].strip(),
            "province": attrs["province"].strip(),
            "postal_code": attrs["postal_code"].strip(),
            "gps_coordinates": attrs["gps_coordinates"].strip(),
            "country": "Philippines",
        }
        error = check_address(attrs["address"])
        if error:
            raise serializers.ValidationError({"address": [error]})
        return attrs


class FarmCreateV2View(PhotoView):
    """Add a farm using the same address rules and area units as registration."""

    @transaction.atomic
    def post(self, request):
        serializer = FarmCreateV2Input(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        address = Address.objects.create(**data["address"], address_type="farm")
        farm = Farm.objects.create(
            user=request.user,
            address=address,
            farm_size_hectares=data["hectares"],
            farm_name=data.get("farm_name", "").strip() or None,
        )
        return Response(farm_data(farm), status=201)
