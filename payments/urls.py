from django.urls import path

from . import fake_gcash_views
from .views import XenditWebhookView

app_name = "payments"

urlpatterns = [
    path("xendit/webhook/", XenditWebhookView.as_view(), name="xendit_webhook"),
    # Development only (PAYMENTS_GATEWAY=fake with DEBUG); 404 otherwise.
    path(
        "fake-gcash/payouts/",
        fake_gcash_views.payouts,
        name="fake_gcash_payouts",
    ),
    path(
        "fake-gcash/<str:reference_id>/",
        fake_gcash_views.checkout,
        name="fake_gcash_checkout",
    ),
]
