"""The Fake SMS page (development only; see fake_sms.py): the latest texts
the SMS port logged, newest first, and a form to text the server as any
phone, which goes through the same handling as the inbound webhook. It
answers 404 unless DEBUG is on and the fake provider is the configured one:
anyone who can open it can text as anyone."""

import uuid

from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .fake_sms import NAME, OUTBOX, FakeSmsProvider
from .models import SmsMessage
from .sms import InboundSms, SmsUnavailable, get_provider


def require_fake_provider():
    if not settings.DEBUG:
        raise Http404
    try:
        provider = get_provider()
    except SmsUnavailable:
        raise Http404 from None
    if not isinstance(provider, FakeSmsProvider):
        raise Http404


@require_http_methods(["GET", "POST"])
def fake_sms(request):
    require_fake_provider()
    if request.method == "POST":
        from .sms_inbound import receive

        phone = request.POST.get("phone", "").strip()
        text = request.POST.get("text", "")
        if phone:
            receive(NAME, InboundSms(f"fake-page-{uuid.uuid4().hex}", phone, text))
        return redirect("sms:fake_sms")
    texts = list(SmsMessage.objects.select_related("user")[:100])
    # The log masks Confirmation Codes; the fake provider's record of what it
    # "sent" (this process only, never stored) shows them, so a demo can reply
    # YES. A text sent before a restart shows as logged.
    sent = {item.provider_message_id: item.text for item in OUTBOX}
    for sms in texts:
        sms.shown = sent.get(sms.provider_message_id, sms.text)
    return render(request, "shared/fake_sms.html", {"texts": texts})
