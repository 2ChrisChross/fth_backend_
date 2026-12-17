"""Mover web portal pages. The pages are static shells; all data comes
from /api/movers/ with the JWT kept in sessionStorage (see
businesses/static/businesses/portal.js)."""

from django.shortcuts import render

from shared.enums import enum_rows

from .frame import MOVER_FRAME

DOCUMENTS = (
    ("ltfrb_franchise_for_trucking", "LTFRB franchise for trucking"),
    ("vehicle_photo", "Vehicle photo"),
    ("vehicle_driver_license", "Driver's license"),
    ("national_id", "National ID"),
    ("official_receipt", "Official receipt (OR)"),
    ("certificate_of_registration", "Certificate of registration (CR)"),
    ("nbi_clearance", "NBI clearance"),
)


def page(template, **extra):
    def view(request):
        body_types = enum_rows("body_type")
        return render(
            request,
            template,
            {
                "body_types": body_types,
                "body_type_labels": {str(order): value for order, value in body_types},
                "documents": DOCUMENTS,
                **extra,
            },
        )

    return view


register_page = page("movers/register.html")
login_page = page("movers/login.html")
dashboard_page = page("movers/dashboard.html", frame=MOVER_FRAME)
