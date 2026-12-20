from django.urls import path

from businesses.ratings_api import rating_patterns
from payments.my_payouts import FarmerPayoutsView
from shared.conversation_urls import conversation_patterns
from shared.map_pin_api import map_pin_patterns
from shared.notification_api import notification_patterns
from shared.payout_numbers import FarmerPayoutNumberView
from shared.push_api import push_patterns
from shared.sms_settings_api import sms_setting_patterns

from .analytics import FarmerAnalyticsView
from .authentication import FarmerJWTAuthentication
from .crop_type_proposals_api import CropTypeProposalsView
from .marketplace import (
    CropCalendarView,
    CropDetailView,
    CropsView,
    CropTypeCalendarView,
    CropTypeReferencePriceView,
    CropTypesView,
    FarmDetailView,
    FarmerListingDetailView,
    FarmerListingsView,
    FarmerOrdersView,
    FarmsView,
    ListingCalendarView,
    ListingExpenseDetailView,
    ListingExpensesView,
    ListingPricingView,
)
from .mock_buyers import MockBuyerDeleteView, MockBuyerReplyView, MockBuyerView
from .orders_v3 import (
    FarmerOrdersV3View,
    FarmerOrderV3AcceptView,
    FarmerOrderV3ArrivedView,
    FarmerOrderV3DeclineView,
    FarmerOrderV3DetailView,
    FarmerOrderV3PhotoSlotView,
    FarmerOrderV3PhotoView,
    FarmerOrderV3PickedUpView,
    FarmerOrderV3SharedPickupView,
    farmer_orders_by_id,
)
from .photos_v2 import (
    CropPhotoView,
    CropStagePhotoDetailView,
    CropStagePhotosView,
    FarmCreateV2View,
    FarmPhotoView,
    PhotoUploadSlotView,
)
from .profile_v2 import change_password_v2, change_phone_v2
from .views import (
    FarmerTokenRefreshView,
    admin_code_request_detail,
    admin_code_requests,
    admin_farmer_document_requests,
    admin_issue_code,
    admin_manually_verify_farmer,
    admin_mark_code_mailed,
    admin_review_code_request,
    admin_revoke_document_request,
    farmer_document_requests,
    farmer_profile,
    login_user,
    logout_user,
    recover_farmer_account,
    register_user,
    request_farmer_code,
    submit_farmer_document_request,
    verify_user_code,
)
from .views_v2 import (
    document_request_upload_slot,
    register_user_v2,
    registration_upload_slots,
    submit_document_request_v2,
)

app_name = "farmers_api"

urlpatterns = [
    path("register/", register_user, name="register"),
    path("v2/register/upload-urls/", registration_upload_slots, name="v2_upload_urls"),
    path("v2/register/", register_user_v2, name="v2_register"),
    path("v2/me/password/", change_password_v2, name="v2_change_password"),
    path("v2/me/phone/", change_phone_v2, name="v2_change_phone"),
    path(
        "v2/document-requests/<int:request_id>/upload-url/",
        document_request_upload_slot,
        name="v2_document_request_upload_url",
    ),
    path(
        "v2/document-requests/<int:request_id>/submit/",
        submit_document_request_v2,
        name="v2_submit_document_request",
    ),
    path("verify-code/", verify_user_code, name="verify_code"),
    path("login/", login_user, name="login"),
    path("token/refresh/", FarmerTokenRefreshView.as_view(), name="token_refresh"),
    path("logout/", logout_user, name="logout"),
    path("me/", farmer_profile, name="me"),
    path("farms/", FarmsView.as_view(), name="farms"),
    path("v2/uploads/", PhotoUploadSlotView.as_view(), name="v2_photo_upload"),
    path("v2/farms/", FarmCreateV2View.as_view(), name="v2_farm_create"),
    path(
        "v2/farms/<int:farm_id>/photo/", FarmPhotoView.as_view(), name="v2_farm_photo"
    ),
    path(
        "v2/crops/<int:crop_id>/photo/", CropPhotoView.as_view(), name="v2_crop_photo"
    ),
    path(
        "v2/crops/<int:crop_id>/stage-photos/",
        CropStagePhotosView.as_view(),
        name="v2_stage_photos",
    ),
    path(
        "v2/crops/<int:crop_id>/stage-photos/<int:photo_id>/",
        CropStagePhotoDetailView.as_view(),
        name="v2_stage_photo_detail",
    ),
    path("farms/<int:farm_id>/", FarmDetailView.as_view(), name="farm_detail"),
    path("crop-types/", CropTypesView.as_view(), name="crop_types"),
    path(
        "crop-types/proposals/",
        CropTypeProposalsView.as_view(),
        name="crop_type_proposals",
    ),
    path(
        "crop-types/<int:crop_type_id>/calendar/",
        CropTypeCalendarView.as_view(),
        name="crop_type_calendar",
    ),
    path(
        "crop-types/<int:crop_type_id>/reference-price/",
        CropTypeReferencePriceView.as_view(),
        name="crop_type_reference_price",
    ),
    path("crops/", CropsView.as_view(), name="crops"),
    path("crops/<int:crop_id>/", CropDetailView.as_view(), name="crop_detail"),
    path(
        "crops/<int:crop_id>/calendar/",
        CropCalendarView.as_view(),
        name="crop_calendar",
    ),
    path("listings/", FarmerListingsView.as_view(), name="listings"),
    path(
        "listings/<int:listing_id>/calendar/",
        ListingCalendarView.as_view(),
        name="listing_calendar",
    ),
    path(
        "listings/<int:listing_id>/expenses/",
        ListingExpensesView.as_view(),
        name="listing_expenses",
    ),
    path(
        "listings/<int:listing_id>/expenses/<int:expense_id>/",
        ListingExpenseDetailView.as_view(),
        name="listing_expense_detail",
    ),
    path(
        "listings/<int:listing_id>/pricing/",
        ListingPricingView.as_view(),
        name="listing_pricing",
    ),
    path(
        "listings/<int:listing_id>/",
        FarmerListingDetailView.as_view(),
        name="listing_detail",
    ),
    path("orders/", FarmerOrdersView.as_view(), name="orders"),
    path("analytics/", FarmerAnalyticsView.as_view(), name="analytics"),
    path("v3/orders/", FarmerOrdersV3View.as_view(), name="v3_orders"),
    path(
        "v3/orders/<int:order_id>/",
        FarmerOrderV3DetailView.as_view(),
        name="v3_order_detail",
    ),
    path(
        "v3/orders/<int:order_id>/accept/",
        FarmerOrderV3AcceptView.as_view(),
        name="v3_order_accept",
    ),
    path(
        "v3/orders/<int:order_id>/decline/",
        FarmerOrderV3DeclineView.as_view(),
        name="v3_order_decline",
    ),
    path(
        "v3/orders/<int:order_id>/picked-up/",
        FarmerOrderV3PickedUpView.as_view(),
        name="v3_order_picked_up",
    ),
    path(
        "v3/orders/<int:order_id>/photo-slot/",
        FarmerOrderV3PhotoSlotView.as_view(),
        name="v3_order_photo_slot",
    ),
    path(
        "v3/orders/<int:order_id>/arrived/",
        FarmerOrderV3ArrivedView.as_view(),
        name="v3_order_arrived",
    ),
    path(
        "v3/orders/<int:order_id>/photo/",
        FarmerOrderV3PhotoView.as_view(),
        name="v3_order_photo",
    ),
    path(
        "v3/orders/<int:order_id>/shared-pickup/",
        FarmerOrderV3SharedPickupView.as_view(),
        name="v3_order_shared_pickup",
    ),
    path("mock-buyers/", MockBuyerView.as_view(), name="mock_buyers"),
    path(
        "mock-buyers/<int:mock_id>/",
        MockBuyerDeleteView.as_view(),
        name="mock_buyer_delete",
    ),
    path(
        "mock-buyers/<int:mock_id>/replies/<int:message_id>/",
        MockBuyerReplyView.as_view(),
        name="mock_buyer_reply",
    ),
    path(
        "payout-number/",
        FarmerPayoutNumberView.as_view(),
        name="payout_number",
    ),
    path(
        "payouts/",
        FarmerPayoutsView.as_view(),
        name="payouts",
    ),
    path("code-requests/", request_farmer_code, name="code_request"),
    path("recover/", recover_farmer_account, name="recover"),
    path(
        "document-requests/",
        farmer_document_requests,
        name="document_requests",
    ),
    path(
        "document-requests/<int:request_id>/submit/",
        submit_farmer_document_request,
        name="submit_document_request",
    ),
    path("admin/code-requests/", admin_code_requests, name="admin_code_requests"),
    path(
        "admin/code-requests/<int:request_id>/",
        admin_code_request_detail,
        name="admin_code_request_detail",
    ),
    path(
        "admin/code-requests/<int:request_id>/review/",
        admin_review_code_request,
        name="admin_review_code_request",
    ),
    path(
        "admin/code-requests/<int:request_id>/issue-code/",
        admin_issue_code,
        name="admin_issue_code",
    ),
    path(
        "admin/code-requests/<int:request_id>/mark-mailed/",
        admin_mark_code_mailed,
        name="admin_mark_code_mailed",
    ),
    path(
        "admin/farmers/<int:user_id>/document-requests/",
        admin_farmer_document_requests,
        name="admin_farmer_document_requests",
    ),
    path(
        "admin/document-requests/<int:request_id>/revoke/",
        admin_revoke_document_request,
        name="admin_revoke_document_request",
    ),
    path(
        "admin/farmers/<int:user_id>/verify/",
        admin_manually_verify_farmer,
        name="admin_manually_verify_farmer",
    ),
]

urlpatterns += conversation_patterns(FarmerJWTAuthentication)
urlpatterns += notification_patterns(FarmerJWTAuthentication, farmer_orders_by_id)
urlpatterns += sms_setting_patterns(FarmerJWTAuthentication)
urlpatterns += map_pin_patterns(FarmerJWTAuthentication)
urlpatterns += push_patterns(FarmerJWTAuthentication)
urlpatterns += rating_patterns(FarmerJWTAuthentication)
