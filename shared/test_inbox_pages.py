"""The shared Messages, Notifications and Payout number pieces as each portal
renders them (UI refresh ticket 07)."""

from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from django.urls import reverse

DASHBOARDS = ("farmer_web_dashboard", "buyer_web_dashboard", "mover_web_dashboard")


@patch("movers.web_views.enum_rows", return_value=[(1, "Other")])
class ExampleConversationTests(SimpleTestCase):
    @override_settings(DEBUG=False)
    def test_the_example_conversation_is_absent_with_debug_off(self, rows):
        for name in DASHBOARDS:
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertContains(response, "data-messages-root")
                self.assertNotContains(response, "See an example conversation")

    @override_settings(DEBUG=True)
    def test_the_example_conversation_shows_in_development(self, rows):
        for name in DASHBOARDS:
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertContains(response, "See an example conversation")
