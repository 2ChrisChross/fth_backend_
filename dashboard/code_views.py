"""Show code and Download letter (capstone ticket 45, ADR 0011).

Staff who issue codes can see an issued Verification Code again, and download
its printable letter, while the code works (dashboard/issued_codes.py). Both
are POSTs, so a link cannot trigger them, and each is audited (who, when,
which Code Request; never the code). The letter is built on demand and never
stored.
"""

import base64

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from farmers.models import FarmerCodeRequest
from shared import code_vault
from shared.audit import log_staff_audit_change
from shared.code_letter import build_code_letter, format_code, manila_date
from shared.models import AccountCodeRequest

from . import issued_codes
from .frame import staff_frame
from .permissions import dashboard_permission_required

ISSUE_PERMISSION = "farmers.issue_farmer_codes"
KIND_LABELS = {"farmers": "Farmer", "businesses": "Buyer", "movers": "Mover Manager"}
TARGET_TABLES = {
    "farmers": "FARMER_CODE_REQUESTS",
    "businesses": "ACCOUNT_CODE_REQUESTS",
    "movers": "ACCOUNT_CODE_REQUESTS",
}
REFUSED = (
    "This code can no longer be shown: it was used, has expired or was "
    "replaced, or it was issued before codes could be shown again. Issue a "
    "new code to mail one."
)


def load_code_request(kind, request_id):
    if kind == "farmers":
        queryset = FarmerCodeRequest.objects.all()
    elif kind in ("businesses", "movers"):
        queryset = AccountCodeRequest.objects.filter(kind=kind)
    else:
        raise Http404
    return get_object_or_404(
        queryset.select_related("user", "user__personal_address"),
        request_id=request_id,
    )


def detail_url(kind, request_id):
    if kind == "farmers":
        return reverse("dashboard_code_request_detail", args=[request_id])
    return reverse("dashboard_account_code_request_detail", args=[kind, request_id])


def letter_filename(kind, request_id):
    return f"fth-code-letter-{kind}-{request_id}.pdf"


def code_state(code_request, can_issue):
    """What an issuer sees about a request's code: ``shown`` (Show code and
    Download letter), ``no_key`` (codes are shown once), ``not_kept`` (issued
    before codes were kept), or None (no working code, or not an issuer)."""
    if not can_issue or code_request.status not in issued_codes.SHOWN_STATUSES:
        return None
    if issued_codes.can_show_again(code_request):
        return "shown"
    expires_at = code_request.code_expires_at
    user = code_request.user
    if (
        not expires_at
        or expires_at != user.verification_code_expires_at
        or not issued_codes.still_valid(expires_at)
    ):
        return None
    return "not_kept" if code_vault.enabled() else "no_key"


def issued_message():
    """The message after issuing a code."""
    if code_vault.enabled():
        return (
            "Code issued. Download its letter, print it and mail it; you can "
            "show the code again while it works."
        )
    return "Code issued. Copy and mail it now; it is shown once."


def just_issued_letter(code_request, code, expires_at):
    """For the page shown right after issuing. With a key, the letter is a
    POST like any other download. Without one the code is not kept, so the
    letter goes into that page itself, as a data link, or not at all."""
    if code_vault.enabled():
        return {
            "post": reverse(
                "dashboard_code_letter",
                args=[issued_codes.kind_of(code_request), code_request.request_id],
            )
        }
    expires_at = expires_at or code_request.code_expires_at
    if not expires_at or code_request.status not in issued_codes.SHOWN_STATUSES:
        return None
    pdf = build_code_letter(issued_codes.letter_for(code_request, code, expires_at))
    return {
        "href": "data:application/pdf;base64," + base64.b64encode(pdf).decode(),
        "filename": letter_filename(
            issued_codes.kind_of(code_request), code_request.request_id
        ),
    }


def _audit(request, kind, code_request, action):
    log_staff_audit_change(
        staff_user=request.user,
        user=code_request.user,
        action_type=action,
        target_table=TARGET_TABLES[kind],
        target_id=code_request.request_id,
        request=request,
    )


def _refuse(request, kind):
    messages.error(request, REFUSED)
    return redirect(f"{reverse('dashboard_verification_requests')}?type={kind}")


@never_cache
@require_POST
@dashboard_permission_required(ISSUE_PERMISSION)
def code_reveal(request, kind, request_id):
    code_request = load_code_request(kind, request_id)
    code = issued_codes.code_for(code_request)
    if code is None:
        return _refuse(request, kind)
    _audit(request, kind, code_request, "CODE_REVEALED")
    letter = issued_codes.letter_for(code_request, code)
    return render(
        request,
        "dashboard/code_reveal.html",
        {
            "section": "code_requests",
            "frame": staff_frame(request.user, "code_requests"),
            "kind": kind,
            "kind_label": KIND_LABELS[kind],
            "code_request": code_request,
            "code": format_code(code),
            "letter": letter,
            "valid_until": manila_date(code_request.code_expires_at),
            "detail_url": detail_url(kind, request_id),
        },
    )


@never_cache
@require_POST
@dashboard_permission_required(ISSUE_PERMISSION)
def code_letter(request, kind, request_id):
    code_request = load_code_request(kind, request_id)
    code = issued_codes.code_for(code_request)
    if code is None:
        return _refuse(request, kind)
    pdf = build_code_letter(issued_codes.letter_for(code_request, code))
    _audit(request, kind, code_request, "CODE_LETTER_DOWNLOADED")
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="{letter_filename(kind, request_id)}"'
    )
    return response
