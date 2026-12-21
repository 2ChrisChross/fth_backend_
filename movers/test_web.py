import json
import re
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import reverse

from movers.registration_v2 import DOCUMENT_TYPES


@patch("movers.web_views.enum_rows", return_value=[(1, "Other"), (2, "Flatbed")])
class MoverWebPortalTests(SimpleTestCase):
    def test_register_page_lists_every_document_and_body_type(self, rows):
        response = self.client.get(reverse("mover_web_register"))
        self.assertEqual(response.status_code, 200)
        for name in DOCUMENT_TYPES:
            self.assertContains(response, f'data-doc-type="{name}"')
        self.assertContains(response, '<option value="Flatbed">Flatbed</option>')
        self.assertContains(response, 'name="company_barangay"')
        self.assertContains(response, "movers/register.js")
        # Capstone ticket 34: what the weight cap is used for.
        self.assertContains(response, "Open Deliveries show whether they fit")

    def test_login_page_configures_shared_portal_scripts(self, rows):
        response = self.client.get(reverse("mover_web_login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-api="/api/movers"')
        self.assertContains(response, 'data-storage="fth_movers"')
        self.assertContains(response, "businesses/login.js")
        self.assertEqual(
            response.content.decode().count('data-doc-type="'), len(DOCUMENT_TYPES)
        )

    def test_dashboard_embeds_body_type_labels_and_messages(self, rows):
        response = self.client.get(reverse("mover_web_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<option value="2">Flatbed</option>')
        self.assertContains(response, 'id="body-types"')
        self.assertContains(response, 'data-api="/api/movers"')

    def test_dashboard_shows_payouts_and_strikes(self, rows):
        response = self.client.get(reverse("mover_web_dashboard"))
        self.assertContains(response, 'id="mover-payouts"')
        self.assertContains(response, 'id="strike-list"')

    def test_a_strike_notification_opens_the_profile(self, rows):
        # Architecture ticket 07: strike.recorded and strike.reviewed open
        # the Strikes on Profile, where a Strike Review is asked.
        response = self.client.get(reverse("mover_web_dashboard"))
        self.assertContains(response, '"strike":"profile"')

    def test_dashboard_loads_the_road_distance_credit_before_its_script(self, rows):
        html = self.client.get(reverse("mover_web_dashboard")).content.decode()
        self.assertIn("shared/orders_v3.js", html)
        self.assertLess(
            html.index("shared/orders_v3.js"), html.index("movers/dashboard.js")
        )

    def test_dashboard_lets_the_manager_keep_drivers_and_pick_one_per_trip(self, rows):
        response = self.client.get(reverse("mover_web_dashboard"))
        self.assertContains(response, 'id="driver-form"')
        self.assertContains(response, 'name="licence_number"')
        self.assertContains(response, '<select name="driver_id" required>')
        self.assertContains(response, 'href="#drivers"', count=2)

    def test_profile_has_the_payout_number_panel(self, rows):
        response = self.client.get(reverse("mover_web_dashboard"))
        self.assertContains(response, 'data-payout-number data-api="/api/movers"')
        self.assertContains(response, "shared/payout_number.js")
        self.assertContains(response, 'name="gcash_number"')

    def test_dashboard_has_open_deliveries_and_mine_in_look_d(self, rows):
        response = self.client.get(reverse("mover_web_dashboard"))
        self.assertContains(response, 'href="#open"', count=2)
        self.assertContains(response, 'href="#orders"', count=2)
        self.assertContains(response, 'id="open-list" class="fth-orders-mount"')
        self.assertContains(response, 'id="mine-list" class="fth-orders-mount"')
        self.assertContains(response, 'id="v3-trip-form"')
        html = response.content.decode()
        for script in ("shared/orders_v3.js", "shared/orders_list.js"):
            self.assertLess(html.index(script), html.index("movers/dashboard.js"))

    def test_open_deliveries_show_sort_and_pickup_within_and_the_rest_behind_filters(
        self, rows
    ):
        # Capstone ticket 09: every filter the API takes, by its query name.
        html = self.client.get(reverse("mover_web_dashboard")).content.decode()
        form = re.search(r'<form id="open-filters".*?</form>', html, re.S).group(0)
        shown, hidden = form.split('<details class="mover-filters-more">')
        for name in ("sort", "max_km_to_pickup"):
            self.assertIn(f'name="{name}"', shown)
        for name in (
            "max_km",
            "max_km_from_dropoff",
            "pickup_from",
            "pickup_to",
            "min_kg",
            "max_kg",
            "min_lead_days",
            "max_lead_days",
        ):
            self.assertIn(f'name="{name}"', hidden)
        for value in ("-pickup_date", "-fee", "-fee_per_km", "distance", "weight"):
            self.assertIn(f'<option value="{value}">', form)
        self.assertEqual(form.count("Straight line from your company address"), 2)
        for element in ("save", "clear", "count"):
            self.assertIn(f'id="open-filters-{element}"', form)
        # Capstone ticket 34: "fits one of my vehicles", behind Filters.
        self.assertIn('<select name="fits_my_vehicles">', hidden)
        self.assertIn('<option value="true">Fits one of my Vehicles</option>', hidden)

    def test_the_vehicle_form_says_what_the_weight_cap_is_used_for(self, rows):
        # Capstone ticket 34: the Mover Manager sets it, and it shows which
        # Open Deliveries fit.
        html = self.client.get(reverse("mover_web_dashboard")).content.decode()
        form = re.search(r'<form id="vehicle-form".*?</form>', html, re.S).group(0)
        self.assertIn("You set each Vehicle's weight cap, not your Drivers.", form)
        self.assertIn("which Open Deliveries and suggested groups fit", form)

    def test_notifications_about_an_order_open_it_under_mine(self, rows):
        # Every Order notification, "order.completed" too, opens
        # #orders/<order_id> (code review P12); Mine says where a completed
        # Order's Delivery Fee shows (the Payouts on the profile).
        html = self.client.get(reverse("mover_web_dashboard")).content.decode()
        routes = json.loads(re.search(r"data-routes='([^']*)'", html).group(1))
        self.assertEqual(routes["order"], "orders/{order_id}")
        self.assertEqual(routes["delivery"], "orders/{order_id}")
        self.assertNotIn("order.completed", routes)


@patch("movers.web_views.enum_rows", return_value=[(1, "Other")])
class MoverFrameTests(SimpleTestCase):
    def page(self):
        return self.client.get(reverse("mover_web_dashboard")).content.decode()

    def links(self, html, cls):
        return re.findall(rf'<a class="{cls}" href="#(\w+)"', html)

    def test_the_mover_portal_wears_its_blue_accent_on_the_shared_frame(self, rows):
        html = self.page()
        self.assertRegex(html, r'<body class="fth[^"]*" data-portal="mover"')
        self.assertIn("shared/look.css", html)

    def test_a_phone_shows_four_daily_tabs_and_more(self, rows):
        html = self.page()
        self.assertEqual(
            self.links(html, "fth-tab"), ["open", "orders", "trips", "messages"]
        )
        self.assertIn("data-fth-more-toggle", html)
        more = html[html.index('id="fth-more"') :]
        for key in ("home", "vehicles", "drivers", "notifications", "profile"):
            self.assertIn(f'href="#{key}"', more)

    def test_the_computer_menu_starts_at_home(self, rows):
        self.assertEqual(
            self.links(self.page(), "fth-nav-item")[:5],
            ["home", "open", "orders", "trips", "messages"],
        )

    def test_the_old_deliveries_tab_is_hidden_until_the_page_finds_old_deliveries(
        self, rows
    ):
        html = self.page()
        self.assertIn('data-menu-key="deliveries"', html)
        self.assertIn("movers/mover_look.css", html)
        css = Path(__file__).parent / "static" / "movers" / "mover_look.css"
        self.assertRegex(
            css.read_text(encoding="utf-8"),
            r'body:not\(\[data-legacy="shown"\]\) \[data-menu-key="deliveries"\]',
        )

    def test_every_page_is_on_the_shared_look_without_the_old_stylesheets(self, rows):
        # Ticket 12 moved Trips, Vehicles, Drivers and Profile; ticket 17
        # deletes the old files.
        html = self.page()
        for old in (
            "movers/movers.css",
            "farmers/farmer_portal.css",
            "businesses/buyer.css",
            "shared/orders_v3.css",
        ):
            self.assertNotIn(old, html)
        self.assertNotIn('class="panel', html)
        self.assertNotIn("stack-form", html)

    def test_vehicles_and_drivers_have_tidy_add_forms_in_glossary_words(self, rows):
        html = self.page()
        self.assertNotIn("Truck", html)
        self.assertNotIn("Delivery date", html)
        vehicles = html[html.index('id="vehicle-form"') :]
        vehicles = vehicles[: vehicles.index("</form>")]
        self.assertIn('class="fth-field"', vehicles)
        self.assertIn('name="is_refrigerated" type="checkbox"', vehicles)
        self.assertIn("Add Vehicle", vehicles)
        drivers = html[html.index('id="driver-form"') :]
        self.assertIn("Add Driver", drivers[: drivers.index("</form>")])

    def test_no_window_confirm_is_left_in_the_mover_dashboard(self, rows):
        script = Path(__file__).parent / "static" / "movers" / "dashboard.js"
        self.assertNotRegex(script.read_text(encoding="utf-8"), r"(?<![\w.])confirm\(")
