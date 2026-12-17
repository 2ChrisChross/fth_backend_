import json
import re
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
        self.assertContains(response, "shared/orders_v3.css")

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

    def test_dashboard_has_open_and_chosen_deliveries(self, rows):
        response = self.client.get(reverse("mover_web_dashboard"))
        self.assertContains(response, 'href="#open"', count=2)
        self.assertContains(response, 'href="#chosen"', count=2)
        self.assertContains(response, 'id="open-deliveries"')
        self.assertContains(response, 'id="v3-trip-form"')
        self.assertContains(response, 'id="chosen-deliveries"')

    def test_a_completed_order_notification_opens_trips_where_it_is_listed(self, rows):
        # My deliveries lists only Orders still to carry; a completed Order
        # stays on its Trip's drop-off list.
        html = self.client.get(reverse("mover_web_dashboard")).content.decode()
        routes = json.loads(re.search(r"data-routes='([^']*)'", html).group(1))
        self.assertEqual(routes["order.completed"], "trips")
        self.assertEqual(routes["order"], "chosen")
