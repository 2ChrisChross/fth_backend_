"""The Fake SMS page (development only; see fake_sms.py): the latest texts
the SMS port logged, newest first. It answers 404 unless DEBUG is on and the
fake provider is the configured one."""

from django.conf import settings
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET

from .fake_sms import FakeSmsProvider
from .models import SmsMessage
from .sms import SmsUnavailable, get_provider


def require_fake_provider():
    if not settings.DEBUG:
        raise Http404
    try:
        provider = get_provider()
    except SmsUnavailable:
        raise Http404 from None
    if not isinstance(provider, FakeSmsProvider):
        raise Http404


@require_GET
def fake_sms(request):
    require_fake_provider()
    texts = SmsMessage.objects.select_related("user")[:100]
    return render(request, "shared/fake_sms.html", {"texts": texts})
