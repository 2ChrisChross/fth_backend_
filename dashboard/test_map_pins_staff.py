"""Capstone ticket 48 for Staff: the "No map pin" marker in the Code
Requests queue and on the Farmer and Account pages, and Staff adding a
missing pin there with a reason, audited."""

import json
import os
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from businesses.models import BulkBuyer
from dashboard.test_region3 import BALER
from farmers.models import Farm, FarmerCodeRequest
from movers.models import Mover
from shared.models import AccountCodeRequest, Address, AuditLog, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PIN = BALER["gps_coordinates"]
PLACE = {k: v for k, v in BALER.items() if k != "gps_coordinates"}
MARKER = "No map pin"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class StaffMapPinTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        cls.farmer = User.objects.create(
            username="t48_staff_farmer",
            first_name="Ana",
            last_name="Cruz",
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=0,
        )
        cls.farm = Farm.objects.create(
            user=cls.farmer,
            address=Address.objects.create(**PLACE, gps_coordinates=""),
            farm_name="Hilltop",
        )
        FarmerCodeRequest.objects.create(
            user=cls.farmer, purpose=FarmerCodeRequest.Purpose.VERIFICATION
        )
        cls.buyer = User.objects.create(
            username="t48_staff_buyer",
            role=resolve_enum_order_id("role", "Bulk_Buyer"),
            is_verified=0,
        )
        cls.business = BulkBuyer.objects.create(
            user=cls.buyer,
            business_name="Baler Grocer",
            address=Address.objects.create(**PLACE, gps_coordinates=""),
        )
        AccountCodeRequest.objects.create(user=cls.buyer, kind="businesses")
        cls.mover_user = User.objects.create(
            username="t48_staff_mover",
            role=resolve_enum_order_id("role", "Mover_Manager"),
        )
        cls.mover = Mover.objects.create(
            user=cls.mover_user,
            mover_name="Haul",
            address=Address.objects.create(**PLACE, gps_coordinates=""),
        )

    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            "t48_records", password="unused", is_staff=True
        )
        self.staff.user_permissions.add(
            Permission.objects.get(codename="manage_dashboard_records")
        )
        self.client.force_login(self.staff)

    def add_pin(self, address, gps=PIN, reason="Farmer read it out by phone", **extra):
        return self.client.post(
            reverse("dashboard_add_map_pin", args=[address.pk]),
            {"gps_coordinates": gps, "reason": reason, **extra},
        )

    def farms_page(self):
        return self.client.get(
            reverse("farmers:detail", args=[self.farmer.pk]), {"view": "farms"}
        )

    def test_the_marker_and_the_form_show_until_the_farm_is_pinned(self):
        page = self.farms_page()
        self.assertContains(page, MARKER)
        self.assertContains(
            page, reverse("dashboard_add_map_pin", args=[self.farm.address_id])
        )

        self.add_pin(self.farm.address)

        page = self.farms_page()
        self.assertNotContains(page, MARKER)
        self.assertNotContains(
            page, reverse("dashboard_add_map_pin", args=[self.farm.address_id])
        )

    def test_staff_add_a_farm_pin_with_a_reason_and_it_is_audited(self):
        next_url = reverse("farmers:detail", args=[self.farmer.pk]) + "?view=farms"
        response = self.add_pin(self.farm.address, next=next_url)

        self.assertRedirects(response, next_url, fetch_redirect_response=False)
        self.farm.address.refresh_from_db()
        self.assertEqual(self.farm.address.gps_coordinates, "15.7599900, 121.5608700")
        entry = AuditLog.objects.get(action_type="MAP_PIN_ADDED")
        self.assertEqual(entry.user_id, self.farmer.pk)
        self.assertEqual(entry.staff_user, self.staff)
        self.assertEqual(entry.target_id, self.farm.address_id)
        self.assertEqual(
            json.loads(entry.new_values),
            {
                "gps_coordinates": "15.7599900, 121.5608700",
                "reason": "Farmer read it out by phone",
            },
        )
        self.assertEqual(json.loads(entry.old_values), {"gps_coordinates": ""})

    def test_a_reason_is_required_and_a_wrong_pin_is_refused(self):
        page = reverse("farmers:detail", args=[self.farmer.pk]) + "?view=farms"
        for gps, reason, message in (
            (PIN, "  ", "Give a reason for adding the pin."),
            ("15.1450, 120.5887", "By phone", "but this address is in Barangay I"),
        ):
            with self.subTest(reason=reason):
                response = self.add_pin(self.farm.address, gps, reason, next=page)
                self.assertRedirects(response, page, fetch_redirect_response=False)
                self.assertContains(self.client.get(page), message)
        self.farm.address.refresh_from_db()
        self.assertEqual(self.farm.address.gps_coordinates, "")
        self.assertFalse(AuditLog.objects.filter(action_type="MAP_PIN_ADDED").exists())

    def test_staff_without_the_records_permission_cannot_add_a_pin(self):
        self.staff.user_permissions.clear()
        response = self.add_pin(self.farm.address)
        self.assertEqual(response.status_code, 403)

    def test_the_buyer_and_mover_pages_show_the_marker_and_take_the_pin(self):
        for url, address in (
            (
                reverse("businesses:detail", args=[self.business.pk]),
                self.business.address,
            ),
            (reverse("movers:detail", args=[self.mover.pk]), self.mover.address),
        ):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), MARKER)
                self.add_pin(address, next=url)
                self.assertNotContains(self.client.get(url), MARKER)

    def test_the_code_requests_queue_marks_accounts_without_a_needed_pin(self):
        self.staff.user_permissions.add(
            *Permission.objects.filter(
                codename__in=["view_farmer_code_requests", "view_farmer_applications"]
            )
        )
        url = reverse("dashboard_verification_requests")
        page = self.client.get(url, {"type": "all"})
        self.assertContains(page, MARKER, count=2)

        self.add_pin(self.farm.address)

        self.assertContains(self.client.get(url, {"type": "all"}), MARKER, count=1)
