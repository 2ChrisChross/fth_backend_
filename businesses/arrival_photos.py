"""The photo taken when a v3 Order arrives at the Business (ticket 21).

Whoever carries the Order (Mover or Farmer) asks for an upload slot, uploads the image
straight to private storage, then sends the slot's token with "Arrived". The
Buyer, the Farmer and whoever carried it can view it through short-lived links.
"""

import logging
import uuid

from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from farmers import r2

from .order_core import OrderFlowError
from .order_policy import facts_for, require

logger = logging.getLogger(__name__)


class PhotoSlotInput(serializers.Serializer):
    content_type = serializers.CharField()
    size = serializers.IntegerField(min_value=1)


class ArrivedInput(serializers.Serializer):
    photo = serializers.CharField(help_text="The upload token from photo-slot/.")


def purpose(order_id):
    return f"arrival:{order_id}"


def photo_slot_response(user, order_id, data):
    serializer = PhotoSlotInput(data=data)
    serializer.is_valid(raise_exception=True)
    try:
        slot = r2.create_image_slot(
            purpose(order_id),
            user.pk,
            serializer.validated_data["content_type"],
            serializer.validated_data["size"],
            bind_size=True,
        )
    except r2.UploadError as error:
        return Response({"detail": str(error)}, status=400)
    except r2.R2NotConfigured:
        logger.exception("Photo storage is not configured")
        return Response({"detail": "Photo storage is unavailable."}, status=503)
    return Response(slot)


def arrive_with_photo(user, order_id, token, mark_arrived):
    """Copy the uploaded photo to its Delivery key, then call mark_arrived(key).

    If mark_arrived fails, the copy is deleted (nothing points to it) and the
    error is raised again; the pending upload stays so it can be sent again.
    On success, the pending upload is deleted. Returns what mark_arrived returns.

    Raises r2.UploadError (bad or foreign upload) or r2.R2NotConfigured before
    anything is copied.
    """
    item = r2.read_upload_token(token)
    if (
        item["doc_type"] != purpose(order_id)
        or item["user_id"] != user.pk
        or item["content_type"] not in r2.IMAGE_TYPES
    ):
        raise r2.UploadError("This photo upload is not for this Order.")
    etag = r2.verify_upload(item, require_stable=True)
    key = f"deliveries/{order_id}/{uuid.uuid4()}.{r2.IMAGE_TYPES[item['content_type']]}"
    r2.copy_object(
        item["key"], key, expected_etag=etag, content_type=item["content_type"]
    )
    try:
        result = mark_arrived(key)
    except BaseException:
        _discard(key, "Could not remove an unused arrival photo")
        raise
    _discard(item["key"], "Could not remove a pending arrival photo")
    return result


def arrive_with_photo_or_error(user, order_id, terms, viewer, data, mark_arrived):
    """Handle an "Arrived" request from whoever carries the Order: check the
    photo token and that ``viewer`` may mark the Order (``terms``) Arrived
    (the Order policy), then arrive_with_photo. Returns None once it arrived,
    or else an error Response to send back. An OrderFlowError from
    mark_arrived is raised for the caller to answer."""
    serializer = ArrivedInput(data=data)
    serializer.is_valid(raise_exception=True)
    try:
        # Asked before the photo is copied; mark_arrived asks again under
        # the Order's lock.
        require(terms, viewer, "arrived", timezone.now(), facts_for(terms))
    except OrderFlowError as error:
        return Response({"detail": error.message}, status=error.status_code)
    try:
        arrive_with_photo(
            user, order_id, serializer.validated_data["photo"], mark_arrived
        )
    except r2.UploadError as error:
        return Response({"photo": [str(error)]}, status=400)
    except r2.R2NotConfigured:
        return Response({"detail": "Photo storage is unavailable."}, status=503)
    return None


def _discard(key, message):
    try:
        r2.delete_object(key)
    except Exception:
        logger.exception(message)


def photo_url_response(terms):
    if not terms.arrival_photo_key:
        return Response({"detail": "No arrival photo yet."}, status=404)
    url = r2.safe_view_url(terms.arrival_photo_key)
    if url is None:
        return Response({"detail": "Photo storage is unavailable."}, status=503)
    return Response({"url": url})
