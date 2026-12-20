from django.urls import path

from . import fake_sms_views
from .sms_inbound import SmsInboundView

app_name = "sms"

urlpatterns = [
    path("inbound/", SmsInboundView.as_view(), name="inbound"),
    # Development only (SMS_PROVIDER=fake with DEBUG); 404 otherwise.
    path("fake/", fake_sms_views.fake_sms, name="fake_sms"),
]
