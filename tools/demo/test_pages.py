"""The pages the screenshot command visits are real pages of the website."""

from django.test import SimpleTestCase
from django.urls import Resolver404, resolve

from tools.demo.pages import PORTALS, STAFF_LOGIN


class ScreenshotPlanTests(SimpleTestCase):
    def test_register_pages_are_captured_at_their_real_urls(self):
        registers = {name: dict(p.public)["register"] for name, p in PORTALS.items()}

        self.assertEqual(
            registers,
            {
                "buyer": "/users/frontend_access/businesses/",
                "farmer": "/users/frontend_access/farmers/",
                "mover": "/users/frontend_access/movers/",
            },
        )

    def test_every_page_in_the_plan_exists(self):
        urls = [STAFF_LOGIN]
        for portal in PORTALS.values():
            urls += [portal.login, portal.dashboard, *dict(portal.public).values()]
        for url in urls:
            with self.subTest(url=url):
                try:
                    resolve(url)
                except Resolver404:
                    self.fail(f"{url} is not a page of the website")
