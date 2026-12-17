"""Staff pages: Reports counts every Vehicle condition and pending Farmer,
and each flash message appears once (UI refresh ticket 03)."""

import os
import re
from unittest import skipUnless

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.messages.storage.cookie import CookieStorage
from django.http import HttpRequest, HttpResponse
from django.test import TestCase
from django.utils import timezone

from businesses.test_cancellation import MoneyTestBase
from movers.models import Mover, Vehicle
from shared.models import User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
REPORTS = "/dashboard/reports/"


def card(page, key):
    """The HTML of one Reports card, up to the next card."""
    html = page.content.decode()
    return html.split(f'data-stat="{key}">')[1].split("data-stat=")[0]


def stat(page, key):
    return re.search(r"<strong>(\d+)</strong>", card(page, key)).group(1)


def breakdown(page, key):
    """(label, count, link) of each part of a Reports card."""
    return [
        (label, int(count), href.replace("&amp;", "&"))
        for href, count, label in re.findall(
            r'<li><a href="([^"]*)"[^>]*>(\d+) ([^<]+)</a></li>', card(page, key)
        )
    ]


class ReportsCountsTests(TestCase):
    def setUp(self):
        staff = get_user_model().objects.create_superuser(
            username="reports_staff", password="LocalStaff!482"
        )
        self.client.force_login(staff)

    def test_vehicle_conditions_add_up_to_the_vehicle_total(self):
        mover = Mover.objects.create(
            mover_name="Bautista Hauling",
            contact_phone="+639170000101",
            contact_email="hauling@example.com",
        )
        for plate, condition in (
            ("NEW-1", None),
            ("NEW-2", None),
            ("WAIT-1", 0),
            ("OK-1", 1),
            ("SHOP-1", 2),
            ("OFF-1", 3),
        ):
            Vehicle.objects.create(
                mover=mover, plate_number=plate, current_health_status=condition
            )
        page = self.client.get(REPORTS)
        self.assertEqual(stat(page, "vehicles"), "6")
        # Each condition links to the Movers with such a Vehicle (ticket 15).
        self.assertEqual(
            breakdown(page, "vehicles"),
            [
                ("Healthy", 1, "/dashboard/movers/?condition=healthy"),
                ("Pending", 3, "/dashboard/movers/?condition=pending"),
                ("Maintenance", 1, "/dashboard/movers/?condition=maintenance"),
                ("Disabled", 1, "/dashboard/movers/?condition=disabled"),
            ],
        )

    def test_vehicles_count_as_the_movers_list_shows_them(self):
        # Removed Vehicles, Vehicles of a removed Mover and Vehicles with no
        # Mover aren't on the Movers list the card links to (code review P3).
        now = timezone.now()
        live = Mover.objects.create(
            mover_name="Live Hauling",
            contact_phone="+639170000111",
            contact_email="live@example.com",
        )
        gone = Mover.objects.create(
            mover_name="Gone Hauling",
            contact_phone="+639170000112",
            contact_email="gone@example.com",
            date_time_deleted=now,
        )
        Vehicle.objects.create(mover=live, plate_number="OK-1", current_health_status=1)
        Vehicle.objects.create(
            mover=live, plate_number="OLD-1", current_health_status=1, deleted_at=now
        )
        Vehicle.objects.create(
            mover=gone, plate_number="GONE-1", current_health_status=1
        )
        Vehicle.objects.create(plate_number="LOOSE-1", current_health_status=1)
        page = self.client.get(REPORTS)
        self.assertEqual(stat(page, "vehicles"), "1")
        self.assertEqual(
            breakdown(page, "vehicles"),
            [("Healthy", 1, "/dashboard/movers/?condition=healthy")],
        )

    def test_farmers_with_no_verification_flag_count_as_pending(self):
        User.objects.create(first_name="Blank", role=1, is_verified=None)
        User.objects.create(first_name="Waiting", role=1, is_verified=0)
        User.objects.create(first_name="Verified", role=1, is_verified=1)
        page = self.client.get(REPORTS)
        self.assertEqual(stat(page, "farmers"), "3")
        # A count of none is left out (ticket 15).
        self.assertEqual(
            breakdown(page, "farmers"),
            [
                ("Verified", 1, "/dashboard/farmers/?status_filter=verified"),
                ("Pending", 2, "/dashboard/farmers/?status_filter=pending"),
            ],
        )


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
