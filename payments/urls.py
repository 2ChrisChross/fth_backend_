from django.urls import path

from .views import XenditWebhookView

app_name = "payments"

urlpatterns = [
    path("xendit/webhook/", XenditWebhookView.as_view(), name="xendit_webhook"),
]
