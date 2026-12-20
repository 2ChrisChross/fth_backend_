from django.urls import path
from django.views.generic import TemplateView

from businesses.frame import BUYER_FRAME
from businesses.web_views import BUYER_DOCUMENTS, region3_places
from farmers.models import CropType
from shared.account_pages import AccountPage

urlpatterns = [
    path(
        "",
        AccountPage.as_view(
            template_name="businesses/register.html",
            extra_context={"documents": BUYER_DOCUMENTS},
        ),
        name="buyer_web_register",
    ),
    path(
        "login/",
        AccountPage.as_view(
            template_name="businesses/login.html",
            extra_context={"documents": BUYER_DOCUMENTS},
        ),
        name="buyer_web_login",
    ),
    path(
        "dashboard/",
        TemplateView.as_view(
            template_name="businesses/dashboard.html",
            extra_context={
                "frame": BUYER_FRAME,
                "categories": CropType.Category.choices,
                "places": region3_places,
            },
        ),
        name="buyer_web_dashboard",
    ),
]
