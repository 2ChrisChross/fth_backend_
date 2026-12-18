"""The shared look's page frame and icons (UI refresh ticket 05)."""

import re
from unittest.mock import patch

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
        sidebar = re.search(r'<aside class="fth-sidebar">.*?</aside>', html, re.S)[0]
        links = self.menu_links(sidebar, "fth-nav-item")
        labels = [re.sub(r"<[^>]+>", "", link).strip() for link in links]
        self.assertEqual(
            labels,
            ["Home", "Marketplace", "Orders", "Messages", "Notifications", "Profile"],
        )
        # On a phone, Notifications and Profile sit under More.
        tabs = self.menu_links(html, "fth-tab")
        self.assertEqual(
            [re.sub(r"<[^>]+>", "", link).strip() for link in tabs],
            ["Home", "Marketplace", "Orders", "Messages"],
        )
        more = self.menu_links(html, "fth-nav-item")[len(links) :]
        for link in links + tabs + more:
            icon = re.search(r'<use href="#fth-i-([a-z0-9-]+)"', link)
            self.assertIsNotNone(icon, link)
            self.assertIn(f'<symbol id="fth-i-{icon.group(1)}"', html)

    def test_nothing_is_loaded_from_other_sites(self):
        html = self.page()
        self.assertEqual(re.findall(r'(?:src|href)="(?:https?:)?//[^"]*"', html), [])


class PhoneBellTests(SimpleTestCase):
    """On a phone, Notifications sit under More in the Buyer, Farmer and
    Mover portals, so the top bar has a bell with the unread count, the same
    in all three (UI refresh ticket 18)."""

    PAGES = {
        "buyer": BUYER_DASHBOARD,
        "farmer": "/users/frontend_access/farmers/dashboard/",
        "mover": "/users/frontend_access/movers/dashboard/",
    }

    # The Mover page reads its body types from the database.
    @patch("movers.web_views.enum_rows", return_value=[])
    def test_each_portal_has_a_bell_with_the_unread_count_in_the_top_bar(self, rows):
        for portal, url in self.PAGES.items():
            with self.subTest(portal):
                html = self.client.get(url).content.decode()
                topbar = re.search(
                    r'<header class="fth-topbar">.*?</header>', html, re.S
                )[0]
                bell = re.findall(
                    r'<a class="fth-btn is-quiet fth-bell" href="#notifications"'
                    r' aria-label="Notifications">(.*?)</a>',
                    topbar,
                    re.S,
                )
                self.assertEqual(len(bell), 1, topbar)
                self.assertIn('<use href="#fth-i-bell"', bell[0])
                self.assertIn(
                    '<span class="fth-count" data-notification-count></span>', bell[0]
                )

    def test_a_portal_with_notifications_as_a_tab_has_no_bell(self):
        frame = Frame(
            "buyer",
            "Buyer",
            [
                MenuItem("home", "Home", "house"),
                MenuItem("notifications", "Notifications", "bell"),
            ],
        )
        self.assertIsNone(frame.bell)


class GroupedMenuTests(SimpleTestCase):
    """A server-rendered portal (Staff) groups its menu under headings and
    shows queue counts it already knows (UI refresh ticket 13)."""

    def render(self, frame):
        from django.template.loader import render_to_string

        return render_to_string("shared/frame.html", {"frame": frame})

    def frame(self, active=""):
        return Frame(
            "staff",
            "Staff",
            [
                MenuItem("home", "Needs attention", "inbox", href="/home/", count=4),
                MenuItem("people", "Farmers", "sprout", href="/f/", group="Accounts"),
                MenuItem(
                    "codes",
                    "Code Requests",
                    "badge-check",
                    href="/c/",
                    group="Accounts",
                    count=3,
                    phone_tab=True,
                ),
                MenuItem(
                    "orders", "Orders", "package", href="/o/", group="Orders", count=0
                ),
                MenuItem(
                    "payouts",
                    "Payouts",
                    "wallet",
                    href="/p/",
                    group="Money",
                    phone_tab=False,
                ),
                MenuItem(
                    "rates",
                    "Rate Card",
                    "scale",
                    href="/r/",
                    group="Money",
                    phone_tab=False,
                ),
            ],
            active=active,
        )

    def test_the_sidebar_puts_a_heading_above_each_group_once(self):
        sidebar = self.render(self.frame()).split(
            '<nav class="fth-nav" aria-label="Main">'
        )[1]
        sidebar = sidebar.split("</nav>")[0]
        headings = re.findall(r'<h2 class="fth-nav-group"[^>]*>(.*?)</h2>', sidebar)
        self.assertEqual(headings, ["Accounts", "Orders", "Money"])
        self.assertLess(sidebar.index("Needs attention"), sidebar.index("Accounts"))
        self.assertLess(sidebar.index("Accounts"), sidebar.index("Farmers"))
        self.assertLess(sidebar.index("Money"), sidebar.index("Rate Card"))

    def test_a_known_count_is_drawn_and_a_zero_count_is_left_empty(self):
        html = self.render(self.frame())
        self.assertEqual(
            self.link(html, "codes").count('<span class="fth-count">3</span>'), 1
        )
        self.assertIn('<span class="fth-count"></span>', self.link(html, "orders"))
        self.assertNotIn("fth-count", self.link(html, "people"))

    def link(self, html, key):
        """The first menu link for ``key`` (the sidebar's)."""
        return re.search(rf'data-menu-key="{key}"[^>]*>(.*?)</a>', html, re.S).group(1)

    def test_more_is_marked_current_when_the_page_is_under_it(self):
        html = self.render(self.frame(active="rates"))
        self.assertRegex(html, r'class="fth-tab is-current" data-fth-more-toggle')
        self.assertNotRegex(
            self.render(self.frame(active="codes")), r"fth-tab is-current"
        )
