from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from farmers import r2
from farmers.models import FarmerDocumentRequest
from farmers.registration_v2 import (
    FarmerRegistrationV2Serializer,
    UploadSlotsSerializer,
    create_farmer_registration_v2,
    request_upload_marker,
    store_requested_upload,
)
from farmers.views import _farmer_from_credentials
from farmers.workflows import (
    FarmerWorkflowConflict,
    FarmerWorkflowValidationError,
    submit_farmer_document,
)
from shared.throttles import LoginAccountThrottle


class UploadThrottle(AnonRateThrottle):
    scope = "farmer_upload"
    rate = "60/hour"


class RegistrationThrottle(AnonRateThrottle):
    scope = "farmer_register_v2"
    rate = "20/hour"


def _storage_unavailable(exc):
    return Response(
        {"detail": f"Document storage is not available: {exc}"},
        status=status.HTTP_503_SERVICE_UNAVAILABLE,
    )


def _invalid_credentials():
    return Response(
        {"detail": "Invalid username or password."},
        status=status.HTTP_401_UNAUTHORIZED,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([UploadThrottle])
def registration_upload_slots(request):
    """Return a presigned upload URL for each registration document."""
    data = request.data if isinstance(request.data, dict) else {}
    serializer = UploadSlotsSerializer(data=data)
    serializer.is_valid(raise_exception=True)
    try:
        slots = [
            r2.create_upload_slot(item["doc_type"], item["content_type"], item["size"])
            for item in serializer.validated_data["files"]
        ]
    except r2.UploadError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except r2.R2NotConfigured as exc:
        return _storage_unavailable(exc)
    return Response({"uploads": slots})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([RegistrationThrottle])
def register_user_v2(request):
    data = request.data if isinstance(request.data, dict) else {}
    serializer = FarmerRegistrationV2Serializer(data=data)
    serializer.is_valid(raise_exception=True)
    try:
        result = create_farmer_registration_v2(serializer.validated_data, request)
    except r2.UploadError as exc:
        return Response({"uploads": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
    except r2.R2NotConfigured as exc:
        return _storage_unavailable(exc)
    user = result["user"]
    return Response(
        {
            "message": "Registration successful.",
            "user_id": user.user_id,
            "username": user.username,
            "phone_id": result["phone"].phone_id,
            "farm_id": result["farm"].farm_id,
            "code_request_id": result["code_request"].request_id,
            "language_order_id": result["language_order_id"],
            "role_order_id": result["role_order_id"],
            "onboarding_status_order_id": result["onboarding_status_order_id"],
            "payment_method_order_id": result["payment_method_order_id"],
            "document_type_order_ids": result["document_type_order_ids"],
            "document_count": result["document_count"],
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([UploadThrottle, LoginAccountThrottle])
def document_request_upload_slot(request, request_id):
    farmer = _farmer_from_credentials(request.data)
    if farmer is None:
        return _invalid_credentials()
    get_object_or_404(
        FarmerDocumentRequest,
        request_id=request_id,
        user=farmer,
        status=FarmerDocumentRequest.Status.PENDING,
    )
    try:
        size = request.data.get("size")
        slot = r2.create_upload_slot(
            request_upload_marker(request_id),
            str(request.data.get("content_type") or ""),
            size,
        )
    except r2.UploadError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except r2.R2NotConfigured as exc:
        return _storage_unavailable(exc)
    return Response(slot)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([UploadThrottle, LoginAccountThrottle])
def submit_document_request_v2(request, request_id):
    farmer = _farmer_from_credentials(request.data)
    if farmer is None:
        return _invalid_credentials()
    stored = None
    try:
        payload = r2.read_upload_token(request.data.get("upload_token"))
        if payload["doc_type"] != request_upload_marker(request_id):
            raise r2.UploadError("Upload token is for a different request.")
        r2.verify_upload(payload)
        stored = store_requested_upload(payload, farmer.user_id, request_id)
        doc_request = submit_farmer_document(
            request_id, farmer, "", request=request, upload=stored
        )
    except r2.UploadError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except r2.R2NotConfigured as exc:
        return _storage_unavailable(exc)
    except FarmerDocumentRequest.DoesNotExist:
        _discard_stored(stored)
        return Response(
            {"detail": "Request not found."}, status=status.HTTP_404_NOT_FOUND
        )
    except FarmerWorkflowValidationError as exc:
        _discard_stored(stored)
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except FarmerWorkflowConflict as exc:
        _discard_stored(stored)
        return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
    try:
        r2.delete_object(payload["key"])
    except Exception:
        pass
    return Response(
        {"request_id": doc_request.request_id, "status": doc_request.status}
    )


def _discard_stored(stored):
    if stored:
        try:
            r2.delete_object(stored["storage_key"])
        except Exception:
            pass
