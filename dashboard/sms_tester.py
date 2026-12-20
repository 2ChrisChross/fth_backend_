"""The Staff SMS tester (capstone ticket 29, ADR 0008): try two-way SMS on a
test server before a real provider is chosen.

While the fake provider is on (``SMS_PROVIDER=fake``, DEBUG on or off), Staff
with ``api.test_sms`` (in no group) text the server as any phone and read the
latest Texts sent and received, Confirmation Codes in full. A Text is handled
exactly like one from the inbound webhook: the fake provider parses it and
``shared.sms_inbound.receive`` handles it. The full texts come from the fake
provider's own table (``FAKE_SMS_TEXTS``), so they show from any worker or
cron process; ``SMS_MESSAGES`` still masks every code.

Anyone with the permission can act as any Farmer by text, so this is for test
servers only. Every page, endpoint and method answers 404 once a real
provider is set (or SMS is off). Every use is audited: ``SMS_TESTER_TEXTED``
(the Text received, with the phone) and ``SMS_TESTER_READ`` (the phone
filter and how many Texts were shown), never a text or code.

- ``GET/POST /dashboard/sms-tester/``: the page (form POST, then redirect);
- ``POST /dashboard/sms-tester/send/``: JSON ``{"phone", "text"}``;
- ``GET /dashboard/sms-tester/texts/?phone=&limit=``: JSON, newest first.
"""

import json
import uuid
from functools import wraps
from urllib.parse import urlencode

from django.contrib import messages
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from shared.audit import log_staff_audit_change
from shared.fake_sms import fake_provider_on, full_texts
from shared.models import SmsMessage
from shared.phones import normalize_phone, phone_lookup_values
from shared.sms import get_provider
from shared.sms_inbound import receive

from .frame import staff_frame
from .permissions import dashboard_permission_required

PERMISSION = "api.test_sms"
TEXTS_SHOWN = 50
MAX_TEXTS = 200


def fake_sms_only(view):
    """404 before anything else (even the sign-in redirect) unless the fake
    provider is on: with a real provider the tester does not exist."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not fake_provider_on():
            raise Http404
        return view(request, *args, **kwargs)

    return wrapped


def tester_view(view):
    return fake_sms_only(never_cache(dashboard_permission_required(PERMISSION)(view)))


def text_as(request, phone, text):
    """Text the server as ``phone``, like the inbound webhook. Returns the
    logged SmsMessage received, or None when the request is not a Text."""
    provider = get_provider()
    inbound = provider.parse_inbound(
        {"message_id": f"tester-{uuid.uuid4().hex}", "from": phone, "text": text}
    )
    if inbound is None:
        return None
    receive(provider.name, inbound)
    sms = SmsMessage.objects.get(
        direction=SmsMessage.Direction.IN,
        provider=provider.name,
        provider_message_id=inbound.provider_message_id,
    )
    log_staff_audit_change(
        request.user,
        None,
        "SMS_TESTER_TEXTED",
        "SMS_MESSAGES",
        sms.pk,
        new_values={"phone": sms.phone},
        request=request,
    )
    return sms


def latest_texts(request, phone="", limit=TEXTS_SHOWN):
    """The latest Texts, newest first (for one phone if given), each with
    ``shown``: the full text the fake provider kept, or the logged text."""
    texts = SmsMessage.objects.all()
    phone = normalize_phone(phone.strip()) if phone and phone.strip() else ""
    if phone:
        texts = texts.filter(phone__in=phone_lookup_values(phone))
    texts = list(texts[:limit])
    sent = full_texts(texts)
    for sms in texts:
        sms.shown = sent.get(sms.pk, sms.text)
    log_staff_audit_change(
        request.user,
        None,
        "SMS_TESTER_READ",
        "SMS_MESSAGES",
        None,
        new_values={"phone": phone or None, "texts": len(texts)},
        request=request,
    )
    return texts


def as_json(sms):
    return {
        "sms_id": sms.pk,
        "created_at": sms.created_at.isoformat(),
        "direction": sms.direction,
        "status": sms.status,
        "phone": sms.phone,
        "user_id": sms.user_id,
        "message_id": sms.message_id,
        "text": sms.shown,
    }


@tester_view
@require_http_methods(["GET", "POST"])
def sms_tester(request):
    if request.method == "POST":
        phone = request.POST.get("phone", "")
        if text_as(request, phone, request.POST.get("text", "")) is None:
            messages.error(request, "Give the phone to text as.")
        url = reverse("dashboard_sms_tester")
        phone = normalize_phone(phone.strip())
        return redirect(f"{url}?{urlencode({'phone': phone})}" if phone else url)
    phone = request.GET.get("phone", "")
    return render(
        request,
        "dashboard/sms_tester.html",
        {
            "frame": staff_frame(request.user, "sms_tester"),
            "section": "sms_tester",
            "phone": phone,
            "texts": latest_texts(request, phone),
        },
    )


@tester_view
@require_http_methods(["POST"])
def sms_tester_send(request):
    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        body = None
    if not isinstance(body, dict):
        return JsonResponse({"detail": "Send a JSON object."}, status=400)
    phone, text = body.get("phone"), body.get("text", "")
    if not isinstance(phone, str) or not isinstance(text, str):
        return JsonResponse({"detail": "phone and text must be text."}, status=400)
    sms = text_as(request, phone, text)
    if sms is None:
        return JsonResponse({"detail": "Give the phone to text as."}, status=400)
    return JsonResponse({"received": True, "sms_id": sms.pk, "phone": sms.phone})


@tester_view
@require_GET
def sms_tester_texts(request):
    try:
        limit = min(max(int(request.GET.get("limit", TEXTS_SHOWN)), 1), MAX_TEXTS)
    except ValueError:
        return JsonResponse({"detail": "limit must be a number."}, status=400)
    texts = latest_texts(request, request.GET.get("phone", ""), limit)
    return JsonResponse({"texts": [as_json(sms) for sms in texts]})
