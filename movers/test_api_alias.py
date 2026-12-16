"""Ticket 04: every Mover endpoint answers under /api/movers/ as well as the
deprecated /api/logistics/ prefix."""

import os
from unittest import skipUnless

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import URLPattern, resolve, reverse
from rest_framework.test import APIClient

from movers import api_urls
from shared.middleware import DeprecatedLogisticsApiMiddleware

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


def sample_route(pattern):
    """A concrete path for a URL pattern, filling any <int:...> with 1."""
    route = str(pattern.pattern)
    for name in pattern.pattern.converters:
        route = route.replace(f"<int:{name}>", "1").replace(f"<str:{name}>", "x")
    return route


class MoversAliasRouteTests(SimpleTestCase):
    def test_every_logistics_route_resolves_to_the_same_view_under_movers(self):
        patterns = [p for p in api_urls.urlpatterns if isinstance(p, URLPattern)]
        self.assertTrue(patterns)
        for pattern in patterns:
            route = sample_route(pattern)
            with self.subTest(route=route):
                old = resolve(f"/api/logistics/{route}")
                new = resolve(f"/api/movers/{route}")
                self.assertEqual(old.func, new.func)
                self.assertEqual(old.url_name, new.url_name)

    def test_reverse_names_give_movers_and_the_alias_keeps_its_prefix(self):
        self.assertEqual(reverse("logistics_api:vehicles"), "/api/logistics/vehicles/")
        self.assertEqual(reverse("movers_api:vehicles"), "/api/movers/vehicles/")


class DeprecationHeaderTests(SimpleTestCase):
    def run_middleware(self, path):
        middleware = DeprecatedLogisticsApiMiddleware(lambda request: HttpResponse())
        return middleware(RequestFactory().get(path))

    def test_logistics_prefix_is_marked_deprecated_with_its_successor(self):
        response = self.run_middleware("/api/logistics/trips/4/")
        self.assertEqual(response["Deprecation"], "true")
        self.assertEqual(
            response["Link"], '</api/movers/trips/4/>; rel="successor-version"'
        )

    def test_other_paths_are_untouched(self):
        for path in ("/api/movers/trips/", "/api/businesses/orders/", "/"):
            with self.subTest(path=path):
                self.assertNotIn("Deprecation", self.run_middleware(path))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class MoversAliasRequestTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def test_both_prefixes_answer_and_only_logistics_is_deprecated(self):
        payload = {"phone_number": "+639170000999", "verification_code": "ABCD2345"}
        movers = APIClient().post("/api/movers/verify-code/", payload, format="json")
        logistics = APIClient().post(
            "/api/logistics/verify-code/", payload, format="json"
        )
        self.assertEqual(movers.status_code, 200)
        self.assertEqual(movers.data, logistics.data)
        self.assertNotIn("Deprecation", movers)
        self.assertEqual(logistics["Deprecation"], "true")


class OldPortalAddressTests(SimpleTestCase):
    def test_old_mover_portal_address_redirects(self):
        response = self.client.get("/users/frontend_access/logistics/login/?next=x")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(
            response["Location"], "/users/frontend_access/movers/login/?next=x"
        )
