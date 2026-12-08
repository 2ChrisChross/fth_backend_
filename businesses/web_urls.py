from django.urls import path
from django.views.generic import TemplateView

urlpatterns = [
    path(
        "",
        TemplateView.as_view(template_name="businesses/register.html"),
        name="buyer_web_register",
    ),
    path(
        "login/",
        TemplateView.as_view(template_name="businesses/login.html"),
        name="buyer_web_login",
    ),
    path(
        "dashboard/",
        TemplateView.as_view(template_name="businesses/dashboard.html"),
        name="buyer_web_dashboard",
    ),
]
