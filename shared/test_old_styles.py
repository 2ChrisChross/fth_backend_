"""The old portal stylesheets are retired (UI refresh ticket 17).

Every portal page is on the shared look, so the Farmer-based base
stylesheet, the Buyer and Mover recolourings and the old Order card's
styles are gone, and no page links a stylesheet that isn't there."""

import re
from unittest.mock import patch

from django.contrib.staticfiles import finders
from django.test import SimpleTestCase

OLD_STYLESHEETS = (
    "farmers/farmer_portal.css",
    "businesses/buyer.css",
    "movers/movers.css",
    "shared/orders_v3.css",
)

PAGES = (
    "/users/frontend_access/farmers/",
    "/users/frontend_access/farmers/login/",
    "/users/frontend_access/farmers/dashboard/",
    "/users/frontend_access/businesses/",
    "/users/frontend_access/businesses/login/",
    "/users/frontend_access/businesses/dashboard/",
    "/users/frontend_access/movers/",
    "/users/frontend_access/movers/login/",
    "/users/frontend_access/movers/dashboard/",
    "/dashboard/login/",
)


# The Mover pages read the body types from the database.
@patch("movers.web_views.enum_rows", return_value=[(1, "Other")])
class OldStylesheetsTests(SimpleTestCase):
    def test_the_old_portal_stylesheets_are_deleted(self, rows):
        for name in OLD_STYLESHEETS:
            with self.subTest(stylesheet=name):
                self.assertIsNone(finders.find(name))

    def test_every_page_links_only_stylesheets_that_exist(self, rows):
        for url in PAGES:
            with self.subTest(page=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                links = re.findall(
                    r'<link rel="stylesheet" href="/static/([^"?]+)',
                    response.content.decode(),
                )
                self.assertTrue(links)
                for name in links:
                    self.assertIsNotNone(finders.find(name), name)
