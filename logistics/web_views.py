"""Logistics web portal pages. The pages are static shells; all data comes
from /api/logistics/ with the JWT kept in sessionStorage (see
businesses/static/businesses/portal.js)."""

from django.shortcuts import render

from shared.enums import enum_rows

DOCUMENTS = (
    ("ltfrb_franchise_for_trucking", "LTFRB franchise for trucking"),
    ("vehicle_photo", "Vehicle photo"),
    ("vehicle_driver_license", "Driver's license"),
    ("national_id", "National ID"),
    ("official_receipt", "Official receipt (OR)"),
    ("certificate_of_registration", "Certificate of registration (CR)"),
    ("nbi_clearance", "NBI clearance"),
)


def page(template):
    def view(request):
        body_types = enum_rows("body_type")
        return render(
            request,
            template,
            {
                "body_types": body_types,
                "body_type_labels": {str(order): value for order, value in body_types},
                "documents": DOCUMENTS,
            },
        )

    return view


register_page = page("logistics/register.html")
login_page = page("logistics/login.html")
dashboard_page = page("logistics/dashboard.html")
