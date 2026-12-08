from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from shared.audit import _log_audit_change, _serialize_model
from shared.code_workflows import verify_account_code
from shared.enums import enum_rows
from shared.models import AccountCodeRequest, PhoneNumber, User
from shared.phones import normalize_phone
from shared.registration import (
    create_address,
    create_registration_documents,
    resolve_enum_order_id,
)
from shared.throttles import CODE_THROTTLES, RegisterIPThrottle

from .models import LogisticsCompany, Vehicle
from .serializers import LogisticsRegistrationSerializer


def create_logistics_account(data, role_id, body_type_id, request):
    """Create the user, phone, company, first vehicle and review request.

    Runs inside the caller's transaction. Returns (user, vehicle). V1 then
    stores document URLs; V2 stores private R2 documents.
    """
    vehicle_data = data["vehicle"]
    personal_address = create_address(data["personal_address"], "residence")
    company_address = create_address(data["company_address"], "logistics_business")
    user = User.objects.create(
        username=data["username"],
        password_hash=make_password(data["password"]),
        date_of_birth=data["date_of_birth"],
        personal_address=personal_address,
        role=role_id,
        is_verified=0,
        first_name=data["first_name"],
        middle_name=data.get("middle_name") or None,
        last_name=data["last_name"],
    )
    PhoneNumber.objects.create(
        user=user,
        mobile_number=normalize_phone(data["phone_number"]),
        phone_type="mobile",
        contact_status=1,
        is_verified=0,
    )
    logistics_company = LogisticsCompany.objects.create(
        user=user,
        address=company_address,
        business_name=data["company_name"],
        contact_phone=data["company_phone"],
        contact_email=data["company_email"],
        is_verified=0,
        date_time_created=timezone.now(),
    )
    vehicle = Vehicle.objects.create(
        user=user,
        logistics_business=logistics_company,
        truck_model=vehicle_data["model"],
        plate_number=vehicle_data["plate_number"],
        max_weight_capacity_kg=vehicle_data["max_weight_capacity_kg"],
        max_volume_capacity_m3=vehicle_data["max_volume_capacity_m3"],
        body_type=body_type_id,
        is_refrigerated=int(vehicle_data["is_refrigerated"]),
        current_health_status=0,
    )
    AccountCodeRequest.objects.create(user=user, kind="logistics")
    _log_audit_change(
        user=user,
        action_type="CREATE",
        target_table="VEHICLES",
        target_id=vehicle.vehicle_id,
        old_values={},
        new_values=_serialize_model(vehicle),
        request=request,
    )
    return user, vehicle


def registration_preconditions(data):
    """Role and body type lookups shared by V1 and V2. Returns ids or a Response."""
    role_id = resolve_enum_order_id("role", "Logistics_Manager")
    if role_id is None:
        return Response({"role": ["This role is not configured."]}, status=400)
    body_type_id = resolve_enum_order_id("body_type", data["vehicle"]["body_type"])
    # resolve_enum_order_id passes digits through unchecked; only allow
    # configured body types.
    if body_type_id not in {ordering for ordering, _ in enum_rows("body_type")}:
        return Response(
            {"vehicle": {"body_type": ["Select a valid body type."]}},
            status=400,
        )
    if User.objects.filter(username=data["username"]).exists():
        return Response({"username": ["This username is already in use."]}, status=409)
    return role_id, body_type_id


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RegisterIPThrottle])
def register(request):
    request_data = request.data if isinstance(request.data, dict) else {}
    serializer = LogisticsRegistrationSerializer(data=request_data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=400)
    data = serializer.validated_data
    checked = registration_preconditions(data)
    if isinstance(checked, Response):
        return checked
    role_id, body_type_id = checked

    try:
        with transaction.atomic():
            user, vehicle = create_logistics_account(
                data, role_id, body_type_id, request
            )
            create_registration_documents(
                user,
                data["documents"],
                vehicle=lambda document_type: (
                    vehicle if document_type == "vehicle_photo" else None
                ),
            )
    except IntegrityError:
        return Response(
            {"non_field_errors": ["Registration conflicts with an existing record."]},
            status=409,
        )

    return Response(status=201)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes(CODE_THROTTLES)
def verify_code(request):
    data = request.data if isinstance(request.data, dict) else {}
    phone_number = str(data.get("phone_number") or "").strip()
    verification_code = str(data.get("verification_code") or "").strip()
    return Response(
        {"valid": verify_account_code(phone_number, verification_code, "logistics")},
        status=200,
    )
