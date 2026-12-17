"""Staff pages: Reports counts every Vehicle condition and pending Farmer,
and each flash message appears once (UI refresh ticket 03)."""

import os
from unittest import skipUnless

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.messages.storage.cookie import CookieStorage
from django.http import HttpRequest, HttpResponse
from django.test import TestCase

from businesses.test_cancellation import MoneyTestBase
from movers.models import Vehicle
from shared.models import User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
REPORTS = "/dashboard/reports/"


class ReportsCountsTests(TestCase):
    def setUp(self):
        staff = get_user_model().objects.create_superuser(
            username="reports_staff", password="LocalStaff!482"
        )
        self.client.force_login(staff)

    def test_vehicle_conditions_add_up_to_the_vehicle_total(self):
        for plate, condition in (
            ("NEW-1", None),
            ("NEW-2", None),
            ("WAIT-1", 0),
            ("OK-1", 1),
            ("SHOP-1", 2),
            ("OFF-1", 3),
        ):
            Vehicle.objects.create(plate_number=plate, current_health_status=condition)
        page = self.client.get(REPORTS)
        self.assertContains(page, "<strong>6</strong>", html=True)
        self.assertContains(
            page, "1 healthy · 3 pending · 1 maintenance · 1 disabled"
        )

    def test_farmers_with_no_verification_flag_count_as_pending(self):
        User.objects.create(first_name="Blank", role=1, is_verified=None)
        User.objects.create(first_name="Waiting", role=1, is_verified=0)
        User.objects.create(first_name="Verified", role=1, is_verified=1)
        page = self.client.get(REPORTS)
        self.assertContains(page, "1 registered · 2 pending · 0 rejected")


def with_flash_message(client, text):
    """Give the client's next page a flash message, as a redirect after a
    Staff action would."""
    storage = CookieStorage(HttpRequest())
    storage.add(messages.SUCCESS, text)
    response = HttpResponse()
    storage.update(response)
    client.cookies["messages"] = response.cookies["messages"].value


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FlashMessageOnceTests(MoneyTestBase):
    def test_each_staff_page_shows_a_flash_message_once(self):
        order_id = self.accepted_order()
        for url in (
            "/dashboard/rate-card/",
            "/dashboard/payouts/",
            "/dashboard/payout-numbers/",
            "/dashboard/marketplace-orders/",
            f"/dashboard/marketplace-orders/{order_id}/",
        ):
            with self.subTest(url=url):
                with_flash_message(self.page, "Saved the change.")
                page = self.page.get(url)
                self.assertContains(page, "Saved the change.", count=1)
