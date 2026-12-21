from django.urls import path

from businesses.ratings_api import rating_patterns
from payments.my_payouts import MoverPayoutsView
from shared.account_api import (
    CodeRequestView,
    LoginView,
    LogoutView,
    MoverAuthentication,
    MoverProfileView,
    RefreshView,
)
from shared.conversation_urls import conversation_patterns
from shared.map_pin_api import map_pin_patterns
from shared.notification_api import notification_patterns
from shared.payout_numbers import MoverPayoutNumberView
from shared.push_api import push_patterns
from shared.sms_settings_api import sms_setting_patterns

from . import registration_v2
from .consolidation_groups import ChooseGroupView, ConsolidationGroupsView
from .open_deliveries import (
    ChooseDeliveryView,
    ChosenDeliveriesView,
    OpenDeliveriesView,
    OpenDeliveryFiltersView,
    mover_orders_by_id,
)
from .operations import (
    DeliveriesView,
    DriverDetailView,
    DriversView,
    TripDetailView,
    TripsView,
    VehicleDetailView,
    VehiclesView,
)
from .road_matrix import RoadMatrixView
from .strikes import StrikeReviewView, StrikesView
from .trips_v3 import (
    DeliveryArrivedView,
    DeliveryPhotoSlotView,
    DeliveryPhotoView,
    DeliveryPickedUpView,
    DeliveryReleaseView,
    TripOptimizeView,
    TripStopsView,
    TripsV3View,
)
from .views import register, verify_code

app_name = "movers_api"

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
    path("code-requests/", CodeRequestView.as_view(kind="movers"), name="code_request"),
    path("login/", LoginView.as_view(role="Mover_Manager"), name="login"),
    path(
        "token/refresh/",
        RefreshView.as_view(role="Mover_Manager"),
        name="token_refresh",
    ),
    path(
        "logout/",
        LogoutView.as_view(authentication_classes=[MoverAuthentication]),
        name="logout",
    ),
    path(
        "me/",
        MoverProfileView.as_view(),
        name="me",
    ),
    path("vehicles/", VehiclesView.as_view(), name="vehicles"),
    path(
        "vehicles/<int:vehicle_id>/", VehicleDetailView.as_view(), name="vehicle_detail"
    ),
    path(
        "payout-number/",
        MoverPayoutNumberView.as_view(),
        name="payout_number",
    ),
    path(
        "payouts/",
        MoverPayoutsView.as_view(),
        name="payouts",
    ),
    path("strikes/", StrikesView.as_view(), name="strikes"),
    # A Strike Review of one of the Mover's own Strikes (architecture ticket 07).
    path(
        "strikes/<int:strike_id>/review/",
        StrikeReviewView.as_view(),
        name="strike_review",
    ),
    path("drivers/", DriversView.as_view(), name="drivers"),
    path("drivers/<int:driver_id>/", DriverDetailView.as_view(), name="driver_detail"),
    path("deliveries/", DeliveriesView.as_view(), name="deliveries"),
    path("open-deliveries/", OpenDeliveriesView.as_view(), name="open_deliveries"),
    path(
        "open-deliveries/groups/",
        ConsolidationGroupsView.as_view(),
        name="consolidation_groups",
    ),
    path(
        "open-deliveries/groups/choose/",
        ChooseGroupView.as_view(),
        name="choose_consolidation_group",
    ),
    path(
        "open-deliveries/filters/",
        OpenDeliveryFiltersView.as_view(),
        name="open_delivery_filters",
    ),
    path(
        "open-deliveries/<int:order_id>/choose/",
        ChooseDeliveryView.as_view(),
        name="choose_delivery",
    ),
    path("v3/deliveries/", ChosenDeliveriesView.as_view(), name="chosen_deliveries"),
    path("v3/trips/", TripsV3View.as_view(), name="trips_v3"),
    path(
        "v3/trips/<int:trip_id>/optimize/",
        TripOptimizeView.as_view(),
        name="trip_optimize",
    ),
    path("v3/road-matrix/", RoadMatrixView.as_view(), name="road_matrix"),
    path(
        "v3/trips/<int:trip_id>/stops/",
        TripStopsView.as_view(),
        name="trip_stops",
    ),
    path(
        "v3/deliveries/<int:order_id>/picked-up/",
        DeliveryPickedUpView.as_view(),
        name="delivery_picked_up",
    ),
    path(
        "v3/deliveries/<int:order_id>/photo-slot/",
        DeliveryPhotoSlotView.as_view(),
        name="delivery_photo_slot",
    ),
    path(
        "v3/deliveries/<int:order_id>/arrived/",
        DeliveryArrivedView.as_view(),
        name="delivery_arrived",
    ),
    path(
        "v3/deliveries/<int:order_id>/photo/",
        DeliveryPhotoView.as_view(),
        name="delivery_photo",
    ),
    path(
        "v3/deliveries/<int:order_id>/release/",
        DeliveryReleaseView.as_view(),
        name="delivery_release",
    ),
    path("trips/", TripsView.as_view(), name="trips"),
    path("trips/<int:trip_id>/", TripDetailView.as_view(), name="trip_detail"),
]

urlpatterns += conversation_patterns(MoverAuthentication)
urlpatterns += notification_patterns(MoverAuthentication, mover_orders_by_id)
urlpatterns += sms_setting_patterns(MoverAuthentication)
urlpatterns += map_pin_patterns(MoverAuthentication)
urlpatterns += push_patterns(MoverAuthentication)
urlpatterns += rating_patterns(MoverAuthentication)
