from django.urls import path

from shared.account_api import (
    BuyerAuthentication,
    CodeRequestView,
    LoginView,
    LogoutView,
    ProfileView,
    RefreshView,
)
from shared.conversation_urls import conversation_patterns
from shared.notification_api import notification_patterns

from . import registration_v2
from .commerce import (
    DeliveryCompaniesView,
    ListingsView,
    OrderCancelView,
    OrdersV2View,
    OrdersView,
)
from .views import register, verify_code

app_name = "businesses_api"

urlpatterns = [
    path("register/", register, name="register"),
    path("v2/register/upload-urls/", registration_v2.upload_slots, name="v2_uploads"),
    path("v2/register/", registration_v2.register, name="v2_register"),
    path("v2/reapply/", registration_v2.reapply, name="v2_reapply"),
    path("verify-code/", verify_code, name="verify_code"),
    path(
        "code-requests/",
        CodeRequestView.as_view(kind="businesses"),
        name="code_request",
    ),
    path("login/", LoginView.as_view(role="Bulk_Buyer"), name="login"),
    path(
        "token/refresh/", RefreshView.as_view(role="Bulk_Buyer"), name="token_refresh"
    ),
    path(
        "logout/",
        LogoutView.as_view(authentication_classes=[BuyerAuthentication]),
        name="logout",
    ),
    path(
        "me/",
        ProfileView.as_view(
            authentication_classes=[BuyerAuthentication], role="Bulk_Buyer"
        ),
        name="me",
    ),
    path("listings/", ListingsView.as_view(), name="listings"),
    path(
        "delivery-companies/",
        DeliveryCompaniesView.as_view(),
        name="delivery_companies",
    ),
    path("orders/", OrdersView.as_view(), name="orders"),
    path("v2/orders/", OrdersV2View.as_view(), name="v2_orders"),
    path(
        "orders/<int:order_id>/cancel/", OrderCancelView.as_view(), name="cancel_order"
    ),
]

urlpatterns += conversation_patterns(BuyerAuthentication)
urlpatterns += notification_patterns(BuyerAuthentication)
