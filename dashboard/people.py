"""People on the Staff Orders and Money pages (UI refresh ticket 14).

Staff see each Account by name, linked to its Account page when their
permissions open it, with the phone number on the Account for a call:

- a Farmer's page is the Farmer's record (``farmers:detail``);
- a Buyer's is their Business's page (``businesses:detail``) and a Mover
  Manager's their Mover's page (``movers:detail``), the Account pages of
  ticket 15;
- without those (no Business or Mover, or a Staff member who may open only
  Code Requests), their latest Code Request; failing that, the Buyers or
  Movers list searched for their name.

``people(viewer, users)`` looks everyone up at once (five queries however
many rows a page has). Templates draw one with ``{% person people user %}``
(dashboard/templatetags/staff_look.py).
"""

from dataclasses import dataclass
from urllib.parse import urlencode

from django.urls import reverse

from businesses.models import BulkBuyer
from movers.models import Mover
from shared.models import AccountCodeRequest, PhoneNumber
from shared.registration import resolve_enum_order_id

from .permissions import has_dashboard_permission

FARMER_PAGES = ("farmers.view_farmer_applications", "farmers.manage_dashboard_records")
RECORDS = "farmers.manage_dashboard_records"
# The list an Account without a Code Request is found in, by role.
LISTS = {"Bulk_Buyer": "businesses:dashboard", "Mover_Manager": "movers:dashboard"}


@dataclass(frozen=True)
class Person:
    name: str
    username: str
    url: str = ""
    phone: str = ""


def display_name(user):
    """The Account's name, like "Ana Santos"; its username if it has none."""
    name = " ".join(
        part.strip()
        for part in (user.first_name, user.last_name)
        if part and part.strip()
    )
    return name or user.username or f"Account #{user.pk}"


def people(viewer, users):
    """``{user_id: Person}`` for every Account in ``users`` (None skipped)."""
    accounts = {user.pk: user for user in users if user is not None}
    if not accounts:
        return {}
    ids = list(accounts)
    phones = {}
    for phone in PhoneNumber.objects.filter(user_id__in=ids).order_by("-phone_id"):
        if phone.mobile_number:
            phones[phone.user_id] = phone.mobile_number
    requests = {}
    for code_request in AccountCodeRequest.objects.filter(user_id__in=ids).order_by(
        "request_id"
    ):
        requests[code_request.user_id] = code_request
    pages = {}
    for business in BulkBuyer.objects.filter(user_id__in=ids).order_by("business_id"):
        pages[business.user_id] = reverse("businesses:detail", args=[business.pk])
    for mover in Mover.objects.filter(user_id__in=ids).order_by("mover_id"):
        pages[mover.user_id] = reverse("movers:detail", args=[mover.pk])
    farmer_role = resolve_enum_order_id("role", "Farmer")
    lists = {resolve_enum_order_id("role", role): url for role, url in LISTS.items()}
    open_farmers = has_dashboard_permission(viewer, FARMER_PAGES)
    open_lists = has_dashboard_permission(viewer, RECORDS)
    open_accounts = has_dashboard_permission(
        viewer, "farmers.review_farmer_code_requests"
    ) and has_dashboard_permission(viewer, "farmers.view_farmer_applications")

    def url(user):
        if user.role is not None and user.role == farmer_role:
            return reverse("farmers:detail", args=[user.pk]) if open_farmers else ""
        if open_lists and user.pk in pages:
            return pages[user.pk]
        code_request = requests.get(user.pk)
        if code_request and open_accounts:
            return reverse(
                "dashboard_account_code_request_detail",
                kwargs={"kind": code_request.kind, "request_id": code_request.pk},
            )
        found_in = lists.get(user.role) if user.role is not None else None
        search = (user.last_name or user.first_name or "").strip()
        if found_in and search and open_lists:
            return f"{reverse(found_in)}?{urlencode({'q': search})}"
        return ""

    return {
        pk: Person(
            name=display_name(user),
            username=user.username or "",
            url=url(user),
            phone=phones.get(pk, ""),
        )
        for pk, user in accounts.items()
    }
