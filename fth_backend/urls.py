"""
URL configuration for fth_backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import RedirectView

from shared import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("users/frontend_access/farmers/", include("farmers.web_urls")),
    path("users/frontend_access/businesses/", include("businesses.web_urls")),
    path("users/frontend_access/movers/", include("movers.web_urls")),
    # Old Mover portal address (ticket 06): permanent redirect for bookmarks.
    re_path(
        r"^users/frontend_access/logistics/(?P<rest>.*)$",
        RedirectView.as_view(
            url="/users/frontend_access/movers/%(rest)s",
            permanent=True,
            query_string=True,
        ),
    ),
    path("", include("dashboard.urls")),
    path("api/farmers/", include("farmers.api_urls")),
    path("api/businesses/", include("businesses.api_urls")),
    path("api/movers/", include("movers.api_urls")),
    # Deprecated alias of /api/movers/ (ticket 04); responses carry a
    # Deprecation header. Reversing "logistics_api:*" gives this prefix.
    path(
        "api/logistics/",
        include(("movers.api_urls", "movers_api"), namespace="logistics_api"),
    ),
    path("api/payments/", include("payments.urls")),
    # SMS (ADR 0007): the Fake SMS page, and the inbound webhook (ticket 16).
    path("api/sms/", include("shared.sms_urls")),
    path("api/", include("shared.api_urls")),
    path("", views.index, name="index"),
]
