"""The Farmer portal on the shared page frame (UI refresh ticket 09)."""

import re

from django.test import SimpleTestCase

FARMER_DASHBOARD = "/users/frontend_access/farmers/dashboard/"


def labels(links):
    return [re.sub(r"<[^>]+>", "", link).strip() for link in links]


class FarmerFrameTests(SimpleTestCase):
    def page(self):
        response = self.client.get(FARMER_DASHBOARD)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def links(self, html, cls):
        return re.findall(rf'<a class="{cls}"[^>]*>(.*?)</a>', html, re.S)

    def test_the_farmer_portal_wears_its_green_accent(self):
        self.assertRegex(self.page(), r'<body class="fth[^"]*" data-portal="farmer"')

    def test_every_menu_item_has_an_icon_from_the_sprite(self):
        html = self.page()
        sidebar = re.search(r'<aside class="fth-sidebar">.*?</aside>', html, re.S)
        links = self.links(sidebar.group(0), "fth-nav-item")
        self.assertEqual(
            labels(links),
            ["Home", "Orders", "Farms", "Messages", "Notifications", "Profile"],
        )
        for link in links + self.links(html, "fth-tab"):
            icon = re.search(r'<use href="#fth-i-([a-z0-9-]+)"', link)
            self.assertIsNotNone(icon, link)
            self.assertIn(f'<symbol id="fth-i-{icon.group(1)}"', html)

    def test_a_phone_shows_four_daily_tabs_and_more(self):
        html = self.page()
        tabbar = re.search(r'<nav class="fth-tabbar".*?</nav>', html, re.S).group(0)
        self.assertEqual(
            labels(self.links(tabbar, "fth-tab")),
            ["Home", "Orders", "Farms", "Messages"],
        )
        self.assertIn(">More</span>", tabbar)

    def test_the_orders_menu_item_counts_the_orders_that_need_the_farmer(self):
        html = self.page()
        orders = [link for link in self.links(html, "fth-nav-item") if "Orders" in link]
        self.assertIn("data-orders-count", orders[0])

    def test_an_order_notification_opens_that_order(self):
        self.assertIn('"order":"orders/{order_id}"', self.page())

    def test_decline_is_red_not_the_main_button(self):
        dialog = re.search(
            r'<dialog id="decline-dialog".*?</dialog>', self.page(), re.S
        ).group(0)
        submit = re.search(r'<button type="submit"[^>]*>', dialog).group(0)
        self.assertIn("is-danger-solid", submit)
        self.assertNotIn("is-primary", submit)

    def test_words_follow_the_glossary(self):
        html = self.page()
        for word in ("Alerts", "Active sales", "Bulk Buyer"):
            self.assertNotIn(word, html)

    def test_nothing_is_loaded_from_other_sites(self):
        # The map's OpenStreetMap credit links out; nothing is loaded from it.
        html = self.page()
        loads = re.findall(r'src="(?:https?:)?//[^"]*"', html)
        loads += re.findall(r'<link[^>]*href="(?:https?:)?//[^"]*"', html)
        self.assertEqual(loads, [])
