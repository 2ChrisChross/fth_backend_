"""Staff page: register a Farmer who has no smartphone (capstone ticket 19).

The form takes V2 registration's fields and the five documents Staff scanned
or photographed. The Account is SMS-only with SMS on and no password shown;
the Farmer's Code Request then goes through review and the mailed
Verification Code as usual, and the Farmer texts ``VERIFY <code>``. The audit
log's CREATE entry for the Account names the Staff member.
"""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from rest_framework.exceptions import ValidationError

from farmers import r2
from farmers.area_units import SQUARE_METERS_PER_UNIT
from farmers.assisted_registration import (
    StaffFarmerRegistrationSerializer,
    checked_documents,
    register_sms_only_farmer,
)
from farmers.registration_v2 import DOCUMENT_TYPES

from .frame import RECORDS, staff_frame
from .permissions import dashboard_permission_required, has_dashboard_permission

PERMISSION = "farmers.register_farmers"

# (field, label, required); the field names are V2 registration's.
PERSON = (
    ("firstname", "First name", True),
    ("middle_name", "Middle name", False),
    ("lastname", "Last name", True),
    ("phonenumber", "Mobile number (texts go here)", True),
    ("username", "Username (leave empty to make one)", False),
)
HOME = (
    ("region", "Region", True),
    ("province", "Province", True),
    ("municipality", "Municipality or city", True),
    ("baranggay", "Barangay", True),
    # The house number and street may be left out (capstone ticket 46).
    ("house_number", "House number (optional)", False),
    ("street", "Street (optional)", False),
    ("postal_code", "Postal code", True),
)
FARM = (
    ("farm_region", "Region", True),
    ("farm_province", "Province", True),
    ("farm_municipality", "Municipality or city", True),
    ("farm_barangay", "Barangay", True),
    ("farm_house_number", "House number (optional)", False),
    ("farm_street", "Street (optional)", False),
    ("farm_postal_code", "Postal code", True),
)
UNIT_LABELS = {
    "hectare": "hectares",
    "square_meter": "square meters",
    "square_yard": "square yards",
}


def error_lines(detail):
    """Each message in a DRF ValidationError's detail, with its field."""
    if isinstance(detail, dict):
        for field, value in detail.items():
            for line in error_lines(value):
                yield line if field == "non_field_errors" else f"{field}: {line}"
    elif isinstance(detail, list):
        for value in detail:
            yield from error_lines(value)
    else:
        yield str(detail)


def fields(group, values):
    return [
        {
            "name": name,
            "label": label,
            "required": required,
            "value": values.get(name, ""),
        }
        for name, label, required in group
    ]


@never_cache
@dashboard_permission_required(PERMISSION)
def register_farmer(request):
    values = request.POST if request.method == "POST" else {}
    if request.method == "POST":
        serializer = StaffFarmerRegistrationSerializer(data=request.POST)
        try:
            serializer.is_valid(raise_exception=True)
            documents = checked_documents(request.FILES)
            result = register_sms_only_farmer(
                serializer.validated_data, documents, request.user, request
            )
        except ValidationError as error:
            for line in error_lines(error.detail):
                messages.error(request, line)
        except (r2.UploadError, r2.R2NotConfigured) as error:
            messages.error(request, f"The documents could not be stored: {error}")
        else:
            user = result["user"]
            messages.success(
                request,
                f"Registered {user.first_name} {user.last_name} ({user.username}). "
                "Their Code Request is waiting for review.",
            )
            if any(has_dashboard_permission(request.user, perm) for perm in RECORDS):
                return redirect("farmers:detail", user_id=user.pk)
            return redirect("dashboard_register_farmer")
    return render(
        request,
        "dashboard/register_farmer.html",
        {
            "person": fields(PERSON, values),
            "home": fields(HOME, values),
            "farm": fields(FARM, values),
            "farm_size": values.get("farm_size", ""),
            "unit": values.get("farm_size_unit", "hectare"),
            "units": [(unit, UNIT_LABELS[unit]) for unit in SQUARE_METERS_PER_UNIT],
            "documents": [
                (
                    f"file_{index}",
                    doc_type.replace("_", " "),
                    doc_type == r2.PROFILE_PHOTO,
                )
                for index, doc_type in enumerate(DOCUMENT_TYPES, start=1)
            ],
            "frame": staff_frame(request.user, "register_farmer"),
            "section": "register_farmer",
        },
    )
