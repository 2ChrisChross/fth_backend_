"""The Fake SMS page (local development only; see fake_sms.py): the latest
texts the SMS port logged, newest first, and a form to text the server as any
phone, which goes through the same handling as the inbound webhook. It
answers 404 unless DEBUG is on and the fake provider is the configured one:
anyone who can open it can text as anyone. On a server, Staff use the SMS
tester instead (``dashboard/sms_tester.py``, capstone ticket 29), which needs
a permission and is audited."""

import uuid

from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .fake_sms import NAME, fake_provider_on, full_texts
from .models import SmsMessage
from .sms import InboundSms


def require_fake_provider():
    if not settings.DEBUG or not fake_provider_on():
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
    # The log masks Confirmation Codes; the fake provider's own copy of what
    # it "sent" (FAKE_SMS_TEXTS, kept a day) shows them, so a demo can reply
    # YES. An older text shows as logged.
    sent = full_texts(texts)
    for sms in texts:
        sms.shown = sent.get(sms.pk, sms.text)
    return render(request, "shared/fake_sms.html", {"texts": texts})
