from django.urls import path

from shared.account_api import (
    CodeRequestView,
    LoginView,
    LogisticsAuthentication,
    LogoutView,
    ProfileView,
    RefreshView,
)
from shared.conversation_urls import conversation_patterns
from shared.notification_api import notification_patterns

from . import registration_v2
from .operations import (
    DeliveriesView,
    TripDetailView,
    TripsView,
    VehicleDetailView,
    VehiclesView,
)
from .views import register, verify_code

app_name = "logistics_api"

urlpatterns = [
    path("register/", register, name="register"),
    path(
        "v2/register/upload-urls/",
        registration_v2.upload_slots,
        name="register_v2_upload_urls",
    ),
    path("v2/register/", registration_v2.register, name="register_v2"),
    path("v2/reapply/", registration_v2.reapply, name="reapply_v2"),
    path("verify-code/", verify_code, name="verify_code"),
    path(
        "code-requests/", CodeRequestView.as_view(kind="logistics"), name="code_request"
    ),
    path("login/", LoginView.as_view(role="Logistics_Manager"), name="login"),
    path(
        "token/refresh/",
        RefreshView.as_view(role="Logistics_Manager"),
        name="token_refresh",
    ),
    path(
        "logout/",
        LogoutView.as_view(authentication_classes=[LogisticsAuthentication]),
        name="logout",
    ),
    path(
        "me/",
        ProfileView.as_view(
            authentication_classes=[LogisticsAuthentication], role="Logistics_Manager"
        ),
        name="me",
    ),
    path("vehicles/", VehiclesView.as_view(), name="vehicles"),
    path(
        "vehicles/<int:vehicle_id>/", VehicleDetailView.as_view(), name="vehicle_detail"
    ),
    path("deliveries/", DeliveriesView.as_view(), name="deliveries"),
    path("trips/", TripsView.as_view(), name="trips"),
    path("trips/<int:trip_id>/", TripDetailView.as_view(), name="trip_detail"),
]

urlpatterns += conversation_patterns(LogisticsAuthentication)
urlpatterns += notification_patterns(LogisticsAuthentication)
