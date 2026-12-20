from django.urls import path

from . import fake_sms_views

app_name = "sms"

urlpatterns = [
    # Development only (SMS_PROVIDER=fake with DEBUG); 404 otherwise.
    path("fake/", fake_sms_views.fake_sms, name="fake_sms"),
]
