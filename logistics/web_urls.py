from django.urls import path

from . import web_views

urlpatterns = [
    path("", web_views.register_page, name="logistics_web_register"),
    path("login/", web_views.login_page, name="logistics_web_login"),
    path("dashboard/", web_views.dashboard_page, name="logistics_web_dashboard"),
]
