"""Ticket 18: one GCash Payout number per Farmer or Mover Manager; changes wait
for Staff approval."""

import os
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.test import Client, SimpleTestCase, TestCase
from rest_framework.test import APIClient

from movers.models import Mover
from shared.models import (
    AuditLog,
    Notification,
    PayoutAccount,
    PayoutNumberChange,
    User,
)
from shared.payout_numbers import gcash_number
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "TestPassword!482"
URL = "/dashboard/payout-numbers/"


class GcashNumberTests(SimpleTestCase):
    def test_only_ph_mobile_numbers_are_accepted(self):
        for raw in ("0917 123 4567", "+63 917-123-4567", "639171234567", "9171234567"):
            with self.subTest(raw=raw):
                self.assertEqual(gcash_number(raw), "+639171234567")
        for raw in ("", "12345", "02 8123 4567", "+1 415 555 0100", None):
            with self.subTest(raw=raw):
                self.assertIsNone(gcash_number(raw))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class PayoutNumberTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        def account(username, role):
            return User.objects.create(
                username=username,
                password_hash=make_password(PASSWORD),
                role=resolve_enum_order_id("role", role),
                is_verified=1,
            )

        cls.farmer = account("payout_farmer", "Farmer")
        cls.manager = account("payout_manager", "Mover_Manager")
        cls.buyer = account("payout_buyer", "Bulk_Buyer")
        Mover.objects.create(user=cls.manager, mover_name="Haul")

    def login(self, section, user):
        client = APIClient()
        response = client.post(
            f"/api/{section}/login/",
            {"username": user.username, "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return client

    def setUp(self):
        self.farmer_api = self.login("farmers", self.farmer)
        self.staff = get_user_model().objects.create_superuser(
            username="payout_staff", password="LocalStaff!482"
        )
        self.dashboard = Client()
        self.dashboard.force_login(self.staff)

    def put(self, number, api=None, section="farmers"):
        return (api or self.farmer_api).put(
            f"/api/{section}/payout-number/", {"gcash_number": number}, format="json"
        )

    def kinds(self, user):
        return list(
            Notification.objects.filter(user=user)
            .order_by("notification_id")
            .values_list("kind", flat=True)
        )

    def test_first_number_is_set_at_once(self):
        empty = self.farmer_api.get("/api/farmers/payout-number/").data
        self.assertEqual(empty, {"gcash_number": None, "pending_change": None})
        response = self.put("0917 123 4567")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["outcome"], "set")
        self.assertEqual(response.data["gcash_number"], "+639171234567")
        self.assertEqual(self.put("not a number").status_code, 400)

    def test_a_change_waits_for_staff_and_payouts_keep_the_old_number(self):
        self.put("09171234567")
        response = self.put("09181234567")
        self.assertEqual(response.status_code, 202, response.data)
        self.assertEqual(response.data["gcash_number"], "+639171234567")
        self.assertEqual(
            response.data["pending_change"]["gcash_number"], "+639181234567"
        )
        self.assertEqual(
            PayoutAccount.objects.get(user=self.farmer).gcash_number, "+639171234567"
        )
        self.assertEqual(self.kinds(self.farmer), ["payout_number.requested"])
        # Asking again for a different number replaces the waiting request.
        self.put("09191234567")
        self.assertEqual(
            list(
                PayoutNumberChange.objects.filter(user=self.farmer)
                .order_by("change_id")
                .values_list("status", flat=True)
            ),
            ["cancelled", "pending"],
        )
        # Asking for the current number withdraws it.
        self.assertEqual(self.put("09171234567").data["outcome"], "unchanged")
        self.assertFalse(
            PayoutNumberChange.objects.filter(
                user=self.farmer, status="pending"
            ).exists()
        )

    def test_staff_approve_a_change_with_an_audit_trail(self):
        self.put("09171234567")
        self.put("09181234567")
        change = PayoutNumberChange.objects.get(user=self.farmer, status="pending")
        self.assertContains(self.dashboard.get(URL), "+639181234567")
        self.dashboard.post(URL, {"change_id": change.pk, "action": "approve"})
        self.assertEqual(
            PayoutAccount.objects.get(user=self.farmer).gcash_number, "+639181234567"
        )
        change.refresh_from_db()
        self.assertEqual(change.status, "approved")
        self.assertEqual(change.reviewed_by, self.staff)
        audit = AuditLog.objects.get(target_table="PAYOUT_NUMBER_CHANGES")
        self.assertEqual(audit.action_type, "PAYOUT_NUMBER_APPROVED")
        self.assertEqual(audit.user_id, self.farmer.pk)
        self.assertEqual(self.kinds(self.farmer)[-1], "payout_number.approved")
        # A handled change can't be reviewed again.
        self.dashboard.post(
            URL, {"change_id": change.pk, "action": "reject", "reason": "x"}
        )
        change.refresh_from_db()
        self.assertEqual(change.status, "approved")

    def test_rejecting_needs_a_reason_and_keeps_the_old_number(self):
        self.put("09171234567")
        self.put("09181234567")
        change = PayoutNumberChange.objects.get(user=self.farmer, status="pending")
        self.dashboard.post(URL, {"change_id": change.pk, "action": "reject"})
        change.refresh_from_db()
        self.assertEqual(change.status, "pending")
        self.dashboard.post(
            URL,
            {"change_id": change.pk, "action": "reject", "reason": "Caller unverified"},
        )
        change.refresh_from_db()
        self.assertEqual(change.status, "rejected")
        self.assertEqual(
            PayoutAccount.objects.get(user=self.farmer).gcash_number, "+639171234567"
        )
        self.assertEqual(
            AuditLog.objects.get(target_table="PAYOUT_NUMBER_CHANGES").action_type,
            "PAYOUT_NUMBER_REJECTED",
        )
        self.assertEqual(self.kinds(self.farmer)[-1], "payout_number.rejected")

    def test_mover_managers_have_one_and_buyers_do_not(self):
        manager_api = self.login("movers", self.manager)
        response = self.put("09171234567", api=manager_api, section="movers")
        self.assertEqual(response.status_code, 200, response.data)
        buyer_api = self.login("businesses", self.buyer)
        self.assertEqual(
            buyer_api.get("/api/businesses/payout-number/").status_code, 404
        )
        # A Farmer token can't use the Mover route, and vice versa.
        self.assertEqual(
            self.farmer_api.get("/api/movers/payout-number/").status_code, 401
        )

    def test_staff_without_the_permission_cannot_review(self):
        clerk = get_user_model().objects.create_user(
            username="payout_clerk", password="LocalStaff!482", is_staff=True
        )
        clerk.groups.add(Group.objects.create(name="No payouts"))
        client = Client()
        client.force_login(clerk)
        self.assertIn(client.get(URL).status_code, (302, 403))
