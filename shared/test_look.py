"""The shared look's page frame and icons (UI refresh ticket 05)."""

import re

from django.test import SimpleTestCase

from shared.look import Frame, MenuItem


def menu(count, **phone):
    return [
        MenuItem(
            f"view{n}", f"View {n}", "house", phone_tab=phone.get(f"view{n}", True)
        )
        for n in range(count)
    ]


class FrameTests(SimpleTestCase):
    def test_a_short_menu_is_all_bottom_tabs_on_a_phone(self):
        frame = Frame("buyer", "Buyer", menu(5))
        self.assertEqual(
            [item.key for item in frame.tabs], [f"view{n}" for n in range(5)]
        )
        self.assertEqual(frame.more, ())

    def test_a_long_menu_keeps_four_tabs_and_puts_the_rest_under_more(self):
        items = menu(9, view1=False, view5=False, view6=False, view7=False, view8=False)
        frame = Frame("mover", "Mover", items)
        self.assertEqual(
            [i.key for i in frame.tabs], ["view0", "view2", "view3", "view4"]
        )
        self.assertEqual(
            [i.key for i in frame.more], ["view1", "view5", "view6", "view7", "view8"]
        )

    def test_a_long_menu_may_not_ask_for_more_than_four_tabs(self):
        with self.assertRaisesMessage(ValueError, "at most 4"):
            Frame("mover", "Mover", menu(6))

    def test_a_menu_item_needs_an_icon_stored_in_the_repo(self):
        with self.assertRaisesMessage(ValueError, "no icon 'shopping-kart'"):
            Frame("buyer", "Buyer", [MenuItem("market", "Market", "shopping-kart")])


BUYER_DASHBOARD = "/users/frontend_access/businesses/dashboard/"


class BuyerFrameTests(SimpleTestCase):
    def page(self):
        response = self.client.get(BUYER_DASHBOARD)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def menu_links(self, html, cls):
        return re.findall(rf'<a class="{cls}"[^>]*>(.*?)</a>', html, re.S)

    def test_the_buyer_portal_wears_its_accent(self):
        self.assertRegex(self.page(), r'<body class="fth[^"]*" data-portal="buyer"')

    def test_every_buyer_menu_item_has_an_icon_from_the_sprite(self):
        html = self.page()
        links = self.menu_links(html, "fth-nav-item")
        labels = [re.sub(r"<[^>]+>", "", link).strip() for link in links]
        self.assertEqual(
            labels, ["Marketplace", "Orders", "Messages", "Notifications", "Profile"]
        )
        for link in links + self.menu_links(html, "fth-tab"):
            icon = re.search(r'<use href="#fth-i-([a-z0-9-]+)"', link)
            self.assertIsNotNone(icon, link)
            self.assertIn(f'<symbol id="fth-i-{icon.group(1)}"', html)

    def test_nothing_is_loaded_from_other_sites(self):
        html = self.page()
        self.assertEqual(re.findall(r'(?:src|href)="(?:https?:)?//[^"]*"', html), [])
