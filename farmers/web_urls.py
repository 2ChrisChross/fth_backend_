from django.conf import settings
from django.urls import path
from django.views.generic import TemplateView

from shared.account_pages import AccountPage

from . import web_views
from .frame import FARMER_FRAME


class FarmerDashboardView(TemplateView):
    template_name = "farmers/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["enable_mock_buyers"] = settings.ENABLE_MOCK_BUYERS
        context["frame"] = FARMER_FRAME
        return context


urlpatterns = [
    path(
        "",
        AccountPage.as_view(
            template_name="farmers/registration_preview.html",
            extra_context={"documents": web_views.FARMER_DOCUMENTS},
        ),
        name="farmer_registration_preview",
    ),
    path("address-check/", web_views.address_check, name="farmer_web_address_check"),
    path(
        "login/",
        AccountPage.as_view(template_name="farmers/login.html"),
        name="farmer_web_login",
    ),
    path(
        "dashboard/",
        FarmerDashboardView.as_view(),
        name="farmer_web_dashboard",
    ),
    path("map/assets/<str:asset>", web_views.map_asset, name="farmer_web_map_asset"),
    path(
        "map/glyphs/<str:fontstack>/<str:glyph_range>",
        web_views.map_glyph,
        name="farmer_web_map_glyph",
    ),
    path(
        "map/tiles/<int:zoom>/<int:x>/<int:y>.pbf",
        web_views.map_tile,
        name="farmer_web_map_tile",
    ),
    path("map/lookup/", web_views.map_lookup, name="farmer_web_map_lookup"),
]
