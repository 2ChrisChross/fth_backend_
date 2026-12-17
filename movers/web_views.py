"""Mover web portal pages. The pages are static shells; all data comes
from /api/movers/ with the JWT kept in sessionStorage (see
businesses/static/businesses/portal.js)."""

from django.shortcuts import render

from shared.account_pages import NATIONAL_ID, Document, account_page_context
from shared.enums import enum_rows

from .frame import MOVER_FRAME

# The documents a Mover Manager sends (movers/registration_v2.py
# DOCUMENT_TYPES), as the registration page and the "send your documents
# again" form explain them.
DOCUMENTS = (
    Document("national_id", "Valid ID", *NATIONAL_ID),
    Document(
        "nbi_clearance",
        "NBI clearance",
        "Your NBI clearance.",
        "Part of our check on everyone who carries Orders.",
    ),
    Document(
        "ltfrb_franchise_for_trucking",
        "LTFRB franchise",
        "The LTFRB franchise or permit that lets the first Vehicle carry goods "
        "for hire.",
        "Shows the Vehicle may carry other people's produce.",
    ),
    Document(
        "certificate_of_registration",
        "Certificate of registration (CR)",
        "The LTO certificate of registration of the first Vehicle.",
        "Shows the Vehicle is registered.",
    ),
    Document(
        "official_receipt",
        "Official receipt (OR)",
        "The LTO official receipt of the first Vehicle's latest registration.",
        "Shows the registration is paid and up to date.",
    ),
    Document(
        "vehicle_photo",
        "Vehicle photo",
        "A photo of the first Vehicle with its plate number readable.",
        "Lets us match the Vehicle to its papers.",
    ),
    Document(
        "vehicle_driver_license",
        "Driver's license",
        "The driver's license of the person who will drive the first Vehicle.",
        "Shows the Vehicle has a licensed driver.",
    ),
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
                **account_page_context(),
            },
        )

    return view


register_page = page("movers/register.html")
login_page = page("movers/login.html")
dashboard_page = page("movers/dashboard.html", frame=MOVER_FRAME)
