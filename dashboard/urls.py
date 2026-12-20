from django.urls import include, path

from . import message_reports
from .account_pages import buyer_detail, mover_detail
from .account_views import (
    account_code_request_detail,
    account_code_requests,
    account_document_view,
)
from .assisted_registration import register_farmer
from .attention import needs_attention
from .code_views import code_letter, code_reveal
from .crop_names import crop_names
from .crop_types import crop_types
from .farmer_views import farmer_detail
from .map_pins import add_map_pin
from .marketplace_order_views import marketplace_order_detail, marketplace_order_list
from .marketplace_orders import marketplace_orders
from .monitoring import consolidation, listings
from .payout_numbers import payout_numbers
from .payouts import payouts
from .rate_card import rate_card
from .rating_moderation import rating_moderation
from .reference_prices import reference_prices
from .regional_calendar import regional_calendar
from .simulator import (
    simulator_farmer_api,
    simulator_farmer_detail,
    simulator_farmers,
    simulator_map_asset,
    simulator_map_glyph,
    simulator_map_lookup,
    simulator_map_tile,
    simulator_page,
    simulator_register,
)
from .sms_tester import sms_tester, sms_tester_send, sms_tester_texts
from .strike_reviews import strike_reviews
from .verification_views import verification_requests
from .views import (
    DashboardLoginView,
    businesses_dashboard,
    dashboard_audit_logs,
    dashboard_logout,
    dashboard_reports,
    dashboard_user_delete,
    farmer_code_request_detail,
    farmer_code_requests,
    farmer_delete,
    farmer_document_view,
    farmer_photo_view,
    farmers_dashboard,
    movers_dashboard,
)
from .weight_thresholds import weight_thresholds

farmer_urlpatterns = [
    path("", farmers_dashboard, name="dashboard"),
    path("<int:user_id>/", farmer_detail, name="detail"),
    path("delete/<int:user_id>/", farmer_delete, name="delete"),
]

business_urlpatterns = [
    path("", businesses_dashboard, name="dashboard"),
    path("<int:business_id>/", buyer_detail, name="detail"),
]

movers_urlpatterns = [
    path("", movers_dashboard, name="dashboard"),
    path("<int:mover_id>/", mover_detail, name="detail"),
]

urlpatterns = [
    path("dashboard/rate-card/", rate_card, name="dashboard_rate_card"),
    path(
        "dashboard/weight-thresholds/",
        weight_thresholds,
        name="dashboard_weight_thresholds",
    ),
    path(
        "dashboard/consolidation/",
        consolidation,
        name="dashboard_consolidation",
    ),
    path("dashboard/listings/", listings, name="dashboard_listings"),
    path("dashboard/crop-types/", crop_types, name="dashboard_crop_types"),
    path(
        "dashboard/crop-types/<int:crop_type_id>/calendar/",
        regional_calendar,
        name="dashboard_regional_calendar",
    ),
    path(
        "dashboard/reference-prices/",
        reference_prices,
        name="dashboard_reference_prices",
    ),
    path("dashboard/crop-names/", crop_names, name="dashboard_crop_names"),
    # Capstone ticket 29: 404 unless SMS_PROVIDER=fake.
    path("dashboard/sms-tester/", sms_tester, name="dashboard_sms_tester"),
    path(
        "dashboard/sms-tester/send/",
        sms_tester_send,
        name="dashboard_sms_tester_send",
    ),
    path(
        "dashboard/sms-tester/texts/",
        sms_tester_texts,
        name="dashboard_sms_tester_texts",
    ),
    path(
        "dashboard/register-farmer/",
        register_farmer,
        name="dashboard_register_farmer",
    ),
    path("dashboard/payout-numbers/", payout_numbers, name="dashboard_payout_numbers"),
    path("dashboard/payouts/", payouts, name="dashboard_payouts"),
    path("dashboard/strike-reviews/", strike_reviews, name="dashboard_strike_reviews"),
    path("dashboard/ratings/", rating_moderation, name="dashboard_rating_moderation"),
    path(
        "dashboard/marketplace-orders/",
        marketplace_orders,
        name="dashboard_marketplace_orders",
    ),
    path(
        "dashboard/marketplace-orders/all/",
        marketplace_order_list,
        name="dashboard_marketplace_order_list",
    ),
    path(
        "dashboard/marketplace-orders/<int:order_id>/",
        marketplace_order_detail,
        name="dashboard_marketplace_order_detail",
    ),
    path("dashboard/login/", DashboardLoginView.as_view(), name="dashboard_login"),
    path("dashboard/logout/", dashboard_logout, name="dashboard_logout"),
    path("dashboard/local-test/<str:section>/", simulator_page, name="local_simulator"),
    path(
        "dashboard/local-map/assets/<str:asset>",
        simulator_map_asset,
        name="local_map_asset",
    ),
    path(
        "dashboard/local-map/glyphs/<str:fontstack>/<str:glyph_range>",
        simulator_map_glyph,
        name="local_map_glyph",
    ),
    path(
        "dashboard/local-map/tiles/<int:zoom>/<int:x>/<int:y>.pbf",
        simulator_map_tile,
        name="local_map_tile",
    ),
    path("dashboard/local-map/lookup/", simulator_map_lookup, name="local_map_lookup"),
    path(
        "dashboard/local-test-farmers/",
        simulator_farmers,
        name="local_simulator_farmers",
    ),
    path(
        "dashboard/local-test/farmers/<int:farmer_id>/api/<path:action>",
        simulator_farmer_api,
        name="local_simulator_farmer_api",
    ),
    path(
        "dashboard/local-test/farmers/<int:farmer_id>/",
        simulator_farmer_detail,
        name="local_simulator_farmer_detail",
    ),
    path(
        "dashboard/verification-requests/",
        verification_requests,
        name="dashboard_verification_requests",
    ),
    path(
        "dashboard/local-test/<str:section>/register/",
        simulator_register,
        name="local_simulator_register",
    ),
    path(
        "dashboard/farmer-code-requests/",
        farmer_code_requests,
        name="dashboard_code_requests",
    ),
    path(
        "dashboard/farmer-code-requests/<int:request_id>/",
        farmer_code_request_detail,
        name="dashboard_code_request_detail",
    ),
    path(
        "dashboard/account-code-requests/<str:kind>/",
        account_code_requests,
        name="dashboard_account_code_requests",
    ),
    path(
        "dashboard/account-code-requests/<str:kind>/<int:request_id>/",
        account_code_request_detail,
        name="dashboard_account_code_request_detail",
    ),
    path(
        "dashboard/code-requests/<str:kind>/<int:request_id>/show-code/",
        code_reveal,
        name="dashboard_code_reveal",
    ),
    path(
        "dashboard/code-requests/<str:kind>/<int:request_id>/letter/",
        code_letter,
        name="dashboard_code_letter",
    ),
    path(
        "dashboard/account-code-requests/<str:kind>/<int:request_id>/documents/<int:doc_id>/",
        account_document_view,
        name="dashboard_account_document",
    ),
    path("dashboard/", needs_attention, name="dashboard_home"),
    path(
        "dashboard/map-pins/<int:address_id>/",
        add_map_pin,
        name="dashboard_add_map_pin",
    ),
    path(
        "dashboard/farmer-documents/<int:doc_id>/",
        farmer_document_view,
        name="dashboard_farmer_document",
    ),
    path(
        "dashboard/farmer-photos/<str:kind>/<int:object_id>/",
        farmer_photo_view,
        name="dashboard_farmer_photo",
    ),
    path("dashboard/audit-logs/", dashboard_audit_logs, name="dashboard_audit_logs"),
    path("dashboard/reports/", dashboard_reports, name="dashboard_reports"),
    path(
        "dashboard/message-reports/",
        message_reports.reports,
        name="dashboard_message_reports",
    ),
    path(
        "dashboard/message-reports/<int:report_id>/",
        message_reports.detail,
        name="dashboard_message_report_detail",
    ),
    path(
        "dashboard/message-reports/<int:report_id>/images/<int:image_id>/",
        message_reports.image,
        name="dashboard_message_report_image",
    ),
    path(
        "dashboard/delete/<int:user_id>/",
        dashboard_user_delete,
        name="dashboard_user_delete",
    ),
    path(
        "dashboard/farmers/",
        include((farmer_urlpatterns, "farmers"), namespace="farmers"),
    ),
    path(
        "dashboard/businesses/",
        include((business_urlpatterns, "businesses"), namespace="businesses"),
    ),
    path(
        "dashboard/movers/",
        include((movers_urlpatterns, "movers"), namespace="movers"),
    ),
]
