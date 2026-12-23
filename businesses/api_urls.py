from django.urls import path

from payments.views import OrderPayView
from shared.account_api import (
    BuyerAuthentication,
    BuyerProfileView,
    CodeRequestView,
    LoginView,
    LogoutView,
    RefreshView,
)
from shared.conversation_urls import conversation_patterns
from shared.map_pin_api import map_pin_patterns
from shared.notification_api import notification_patterns
from shared.push_api import push_patterns
from shared.sms_settings_api import sms_setting_patterns

from . import registration_v2
from .commerce import (
    DeliveryCompaniesView,
    ListingsView,
    OrderCancelView,
    OrdersV2View,
    OrdersView,
)
from .farmer_profile import FarmerProfileView
from .orders_v3 import (
    ListingQuoteV3View,
    ListingsV3View,
    OrdersV3BatchView,
    OrdersV3View,
    OrderV3ArrivalPhotoView,
    OrderV3DetailView,
    OrderV3ReportProblemView,
    OrderV3UnchosenChoiceView,
    OrderV3WithdrawView,
    ProduceCategoriesV3View,
    buyer_orders_by_id,
)
from .ratings_api import rating_patterns
from .standing import BuyerStandingView, StrikeReviewView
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
        BuyerProfileView.as_view(),
        name="me",
    ),
    # The Buyer's own Strikes and Unpaid blocks (UI refresh ticket 08).
    path("strikes/", BuyerStandingView.as_view(), name="strikes"),
    path(
        "strikes/<int:strike_id>/review/",
        StrikeReviewView.as_view(),
        name="strike_review",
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
    # v3 Order flow: propose at an Agreed Price; the Farmer accepts or declines.
    path("v3/listings/", ListingsV3View.as_view(), name="v3_listings"),
    path(
        "v3/listings/<int:listing_id>/quote/",
        ListingQuoteV3View.as_view(),
        name="v3_listing_quote",
    ),
    path(
        "v3/produce-categories/",
        ProduceCategoriesV3View.as_view(),
        name="v3_produce_categories",
    ),
    # A Farmer's profile for Buyers, by the feed's farmer_id (mobile-app-asks
    # ticket 03).
    path(
        "farmers/<int:farmer_id>/",
        FarmerProfileView.as_view(),
        name="farmer_profile",
    ),
    path("v3/orders/", OrdersV3View.as_view(), name="v3_orders"),
    path("v3/orders/batch/", OrdersV3BatchView.as_view(), name="v3_orders_batch"),
    path(
        "v3/orders/<int:order_id>/",
        OrderV3DetailView.as_view(),
        name="v3_order_detail",
    ),
    path(
        "v3/orders/<int:order_id>/withdraw/",
        OrderV3WithdrawView.as_view(),
        name="v3_order_withdraw",
    ),
    path("v3/orders/<int:order_id>/pay/", OrderPayView.as_view(), name="v3_order_pay"),
    path(
        "v3/orders/<int:order_id>/arrival-photo/",
        OrderV3ArrivalPhotoView.as_view(),
        name="v3_order_arrival_photo",
    ),
    path(
        "v3/orders/<int:order_id>/report-problem/",
        OrderV3ReportProblemView.as_view(),
        name="v3_order_report_problem",
    ),
    path(
        "v3/orders/<int:order_id>/unchosen-choice/",
        OrderV3UnchosenChoiceView.as_view(),
        name="v3_order_unchosen_choice",
    ),
]

urlpatterns += conversation_patterns(BuyerAuthentication)
urlpatterns += notification_patterns(BuyerAuthentication, buyer_orders_by_id)
urlpatterns += sms_setting_patterns(BuyerAuthentication)
urlpatterns += map_pin_patterns(BuyerAuthentication)
urlpatterns += push_patterns(BuyerAuthentication)
urlpatterns += rating_patterns(BuyerAuthentication)
