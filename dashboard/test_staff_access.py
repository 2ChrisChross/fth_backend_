"""Staff access is deny by default (ops-safety ticket 02, owner's decision of
2026-12-18): an active Staff account with no group gets no dashboard
permission; superusers keep everything; a grouped account gets its groups'
permissions."""

import os
from io import StringIO
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase

from dashboard.frame import staff_frame
from dashboard.permissions import has_dashboard_permission
from dashboard.test_needs_attention import staff_user

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "LocalStaff!482"
EVERY_PAGE_PERMISSION = (
    "farmers.view_farmer_code_requests",
    "farmers.manage_dashboard_records",
    "businesses.manage_orders",
    "payments.manage_payouts",
    "api.review_payout_number_changes",
    "businesses.manage_rate_card",
    "farmers.manage_crop_types",
    "farmers.manage_reference_prices",
    "farmers.manage_crop_aliases",
    "farmers.register_farmers",
    "farmers.view_dashboard_reports",
    "logistics.manage_weight_thresholds",
    "farmers.view_marketplace_monitoring",
    "api.test_sms",
)


def ungrouped(username="new_staff"):
    return get_user_model().objects.create_user(
        username=username, password=PASSWORD, is_staff=True
    )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DenyByDefaultTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def test_staff_with_no_group_get_no_dashboard_permission(self):
        user = ungrouped()
        for permission in EVERY_PAGE_PERMISSION:
            with self.subTest(permission=permission):
                self.assertFalse(has_dashboard_permission(user, permission))
        self.assertEqual([item.key for item in staff_frame(user).items], ["home"])

    def test_superusers_keep_every_dashboard_permission(self):
        user = get_user_model().objects.create_superuser("boss", password=PASSWORD)
        for permission in EVERY_PAGE_PERMISSION:
            with self.subTest(permission=permission):
                self.assertTrue(has_dashboard_permission(user, permission))

    def test_grouped_staff_get_exactly_their_groups_permissions(self):
        user = staff_user("clerk", "businesses.manage_orders")
        self.assertTrue(has_dashboard_permission(user, "businesses.manage_orders"))
        self.assertFalse(has_dashboard_permission(user, "payments.manage_payouts"))
        self.assertEqual(
            [item.key for item in staff_frame(user).items],
            ["home", "marketplace_orders"],
        )

    def test_staff_with_no_group_sign_in_to_a_page_that_says_to_ask_an_admin(self):
        ungrouped()
        signed_in = self.client.post(
            "/dashboard/login/", {"username": "new_staff", "password": PASSWORD}
        )
        self.assertRedirects(signed_in, "/dashboard/", fetch_redirect_response=False)
        home = self.client.get("/dashboard/")
        self.assertContains(home, "You have no Staff permissions yet")
        self.assertContains(home, "ask an administrator")
        self.assertNotContains(home, "Use the menu to open your pages")

    def test_staff_with_no_group_get_403_not_500_on_every_menu_page(self):
        self.client.force_login(ungrouped())
        boss = get_user_model().objects.create_superuser("boss", password=PASSWORD)
        for item in staff_frame(boss).items[1:]:
            with self.subTest(page=item.href):
                self.assertEqual(self.client.get(item.href).status_code, 403)

    def test_staff_with_pages_but_no_queues_are_not_told_they_have_nothing(self):
        auditor = staff_user("auditor", "farmers.view_dashboard_reports")
        self.client.force_login(auditor)
        home = self.client.get("/dashboard/")
        self.assertNotContains(home, "You have no Staff permissions yet")
        self.assertContains(home, "Use the menu to open your pages")

    def test_list_ungrouped_staff_names_the_accounts_to_fix_before_deploying(self):
        User = get_user_model()
        ungrouped("lost_one")
        ungrouped("lost_two")
        staff_user("grouped_clerk", "businesses.manage_orders")
        direct = ungrouped("direct_grant")
        direct.user_permissions.add(Permission.objects.get(codename="manage_rate_card"))
        User.objects.create_superuser("boss", password=PASSWORD)
        User.objects.create_user("gone", password=PASSWORD, is_staff=True)
        User.objects.filter(username="gone").update(is_active=False)
        User.objects.create_user("not_staff", password=PASSWORD)

        out = StringIO()
        call_command("list_ungrouped_staff", stdout=out)
        listed = out.getvalue()

        self.assertIn("2 active Staff", listed)
        for name in ("lost_one", "lost_two"):
            self.assertIn(name, listed)
        for name in ("grouped_clerk", "direct_grant", "boss", "gone", "not_staff"):
            self.assertNotIn(name, listed)

    def test_list_ungrouped_staff_says_so_when_there_are_none(self):
        out = StringIO()
        call_command("list_ungrouped_staff", stdout=out)
        self.assertIn("No active Staff account is without a group", out.getvalue())

    def test_a_permission_granted_directly_still_counts_without_a_group(self):
        user = ungrouped()
        user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="businesses", codename="manage_rate_card"
            )
        )
        user = get_user_model().objects.get(pk=user.pk)
        self.assertTrue(has_dashboard_permission(user, "businesses.manage_rate_card"))
        self.assertFalse(has_dashboard_permission(user, "businesses.manage_orders"))
