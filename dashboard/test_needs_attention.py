"""The Staff "Needs attention" home and the Staff frame (UI refresh
ticket 13): each queue shows how many wait in it and links to where it is
handled, and the menu groups the pages by job with the same counts."""

import os
import re
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import TestCase

from businesses.test_cancellation import MoneyTestBase
from farmers.models import FarmerCodeRequest
from payments.models import Payment, Payout
from shared.models import AccountCodeRequest, Order, PayoutNumberChange, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
HOME = "/dashboard/"


def queue(page, key):
    """(count, link) of one queue on the home, or None when it isn't shown."""
    html = page.content.decode()
    found = re.search(
        rf'<a class="staff-queue[^"]*" href="([^"]*)" data-queue="{key}">'
        rf'.*?<strong class="staff-queue-count">(\d+)</strong>',
        html,
        re.S,
    )
    return (
        (int(found.group(2)), found.group(1).replace("&amp;", "&")) if found else None
    )


def menu_badge(page, key):
    """The count in a sidebar menu item's badge ("" when empty)."""
    html = page.content.decode()
    link = re.search(rf'data-menu-key="{key}"[^>]*>(.*?)</a>', html, re.S).group(1)
    count = re.search(r'<span class="fth-count">(\d*)</span>', link)
    return count.group(1) if count else None


def staff_user(username, *permissions):
    """Staff in a group with just these permissions ("app.codename")."""
    user = get_user_model().objects.create_user(
        username=username, password="unused", is_staff=True
    )
    group = Group.objects.create(name=f"{username} group")
    for permission in permissions:
        app_label, codename = permission.split(".")
        group.permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
    user.groups.add(group)
    return user


class NeedsAttentionHomeTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_superuser(
            username="home_staff", password="LocalStaff!482"
        )
        self.client.force_login(self.staff)

    def applicant(self, name):
        return User.objects.create(first_name=name, last_name="Applicant")

    def test_staff_land_on_needs_attention_after_signing_in(self):
        self.client.logout()
        response = self.client.post(
            "/dashboard/login/",
            {"username": "home_staff", "password": "LocalStaff!482"},
        )
        self.assertRedirects(response, HOME, fetch_redirect_response=False)
        page = self.client.get(HOME)
        self.assertContains(page, "<h1>Needs attention</h1>", html=True)

    def test_an_empty_home_says_nothing_is_waiting(self):
        page = self.client.get(HOME)
        for key in (
            "problems",
            "flagged_payments",
            "failed_payouts",
            "code_requests",
            "payout_numbers",
        ):
            with self.subTest(queue=key):
                self.assertEqual(queue(page, key)[0], 0)
        self.assertContains(page, "Nothing needs you right now.")

    def test_waiting_code_requests_count_what_the_pending_queue_lists(self):
        FarmerCodeRequest.objects.create(user=self.applicant("Farmer"))
        AccountCodeRequest.objects.create(
            user=self.applicant("Buyer"), kind="businesses"
        )
        AccountCodeRequest.objects.create(user=self.applicant("Mover"), kind="movers")
        AccountCodeRequest.objects.create(
            user=self.applicant("Done"),
            kind="movers",
            status=AccountCodeRequest.Status.APPROVED,
        )
        page = self.client.get(HOME)
        count, link = queue(page, "code_requests")
        self.assertEqual(count, 3)
        self.assertEqual(
            link, "/dashboard/verification-requests/?status=pending_review"
        )
        listed = self.client.get(link)
        for name in ("Farmer Applicant", "Buyer Applicant", "Mover Applicant"):
            self.assertContains(listed, name)
        self.assertNotContains(listed, "Done Applicant")
        self.assertEqual(menu_badge(page, "code_requests"), "3")
        self.assertNotContains(page, "Nothing needs you right now.")

    def test_waiting_payout_number_changes_are_counted_and_linked(self):
        for name, status in (
            ("One", PayoutNumberChange.Status.PENDING),
            ("Two", PayoutNumberChange.Status.PENDING),
            ("Three", PayoutNumberChange.Status.APPROVED),
        ):
            PayoutNumberChange.objects.create(
                user=self.applicant(name),
                old_number="+639170000001",
                new_number="+639170000009",
                status=status,
            )
        page = self.client.get(HOME)
        self.assertEqual(
            queue(page, "payout_numbers"), (2, "/dashboard/payout-numbers/")
        )
        self.assertEqual(menu_badge(page, "payout_numbers"), "2")

    def test_failed_payouts_and_flagged_payments_are_counted_and_linked(self):
        buyer = self.applicant("Buyer")
        for n, status in enumerate(
            (Payout.Status.FAILED, Payout.Status.NO_NUMBER, Payout.Status.SUCCEEDED)
        ):
            Payout.objects.create(
                order=Order.objects.create(buyer=buyer),
                kind=Payout.Kind.FARMER,
                recipient=buyer,
                amount="100.00",
                status=status,
                reference_id=f"payout-{n}",
            )
        for n, flagged in enumerate((True, False)):
            Payment.objects.create(
                order=Order.objects.create(buyer=buyer),
                payer=buyer,
                amount="100.00",
                gateway="fake",
                reference_id=f"payment-{n}",
                needs_attention=flagged,
            )
        page = self.client.get(HOME)
        self.assertEqual(
            queue(page, "failed_payouts"), (2, "/dashboard/payouts/#needs-attention")
        )
        self.assertEqual(
            queue(page, "flagged_payments"),
            (1, "/dashboard/marketplace-orders/#flagged-payments"),
        )
        self.assertEqual(menu_badge(page, "payouts"), "2")
        self.assertEqual(menu_badge(page, "home"), "3")

    def test_staff_see_only_the_queues_their_permissions_open(self):
        reviewer = staff_user("home_reviewer", "farmers.view_farmer_code_requests")
        self.client.force_login(reviewer)
        page = self.client.get(HOME)
        self.assertIsNotNone(queue(page, "code_requests"))
        for key in ("problems", "flagged_payments", "failed_payouts", "payout_numbers"):
            with self.subTest(queue=key):
                self.assertIsNone(queue(page, key))
        self.assertNotContains(page, 'data-menu-key="payouts"')


class StaffFrameTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_superuser(
            username="frame_staff", password="LocalStaff!482"
        )
        self.client.force_login(self.staff)

    def test_the_menu_is_grouped_by_job_in_the_staff_accent(self):
        page = self.client.get(HOME)
        html = page.content.decode()
        self.assertRegex(html, r'<body class="fth[^"]*" data-portal="staff"')
        sidebar = html.split('<nav class="fth-nav" aria-label="Main">')[1].split(
            "</nav>"
        )[0]
        self.assertEqual(
            re.findall(r'<h2 class="fth-nav-group">(.*?)</h2>', sidebar),
            ["Accounts", "Orders", "Money", "Produce", "Reports"],
        )
        self.assertIn('data-menu-key="home" aria-current="page"', sidebar)
        for label in ("Buyers", "Code Requests", "Payout numbers", "Rate Card"):
            self.assertIn(f'<span class="fth-nav-label">{label}</span>', sidebar)
        self.assertNotIn("Bulk Buyers", sidebar)

    def test_every_staff_page_marks_its_own_menu_item(self):
        for url, key in (
            ("/dashboard/farmers/", "farmers"),
            ("/dashboard/businesses/", "businesses"),
            ("/dashboard/movers/", "movers"),
            ("/dashboard/verification-requests/", "code_requests"),
            ("/dashboard/reports/", "reports"),
            ("/dashboard/message-reports/", "message_reports"),
            ("/dashboard/audit-logs/", "audit_logs"),
            ("/dashboard/rate-card/", "rate_card"),
            ("/dashboard/crop-types/", "crop_types"),
            ("/dashboard/reference-prices/", "reference_prices"),
            ("/dashboard/crop-names/", "crop_names"),
            ("/dashboard/register-farmer/", "register_farmer"),
            ("/dashboard/payout-numbers/", "payout_numbers"),
            ("/dashboard/payouts/", "payouts"),
            ("/dashboard/marketplace-orders/", "marketplace_orders"),
            ("/dashboard/marketplace-orders/all/", "marketplace_orders"),
        ):
            with self.subTest(url=url):
                page = self.client.get(url)
                self.assertEqual(page.status_code, 200)
                self.assertContains(page, f'data-menu-key="{key}" aria-current="page"')
                self.assertContains(page, "dashboard/staff.css")
                self.assertContains(page, 'action="/dashboard/logout/"')

    def test_the_sign_in_page_names_farm_to_home_staff(self):
        self.client.logout()
        page = self.client.get("/dashboard/login/")
        self.assertRegex(
            page.content.decode(), r'<body class="fth[^"]*" data-portal="staff"'
        )
        self.assertContains(page, "shared/look.css")
        self.assertContains(page, "Farm to Home")
        self.assertContains(page, "Staff sign in")
        self.assertContains(page, 'class="fth-field"')

    def test_a_wrong_password_is_shown_next_to_the_form(self):
        self.client.logout()
        page = self.client.post(
            "/dashboard/login/", {"username": "frame_staff", "password": "wrong"}
        )
        self.assertContains(page, 'role="alert"')
        self.assertContains(page, "Please enter a correct username and password")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class OpenProblemsQueueTests(MoneyTestBase):
    def test_an_open_problem_is_counted_until_staff_settle_it(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.arrive(order_id)
        reported = self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/report-problem/",
            {"kind": "damaged", "note": "Crates crushed"},
            format="json",
        )
        self.assertEqual(reported.status_code, 200, reported.data)

        page = self.page.get(HOME)
        self.assertEqual(
            queue(page, "problems"), (1, "/dashboard/marketplace-orders/#problems")
        )
        self.assertEqual(menu_badge(page, "marketplace_orders"), "1")
        self.assertContains(
            self.page.get("/dashboard/marketplace-orders/"), f"#{order_id}"
        )

        total = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data[
            "total"
        ]
        with self.captureOnCommitCallbacks(execute=True):
            self.page.post(
                f"/dashboard/marketplace-orders/{order_id}/",
                {
                    "action": "settle",
                    "order_id": order_id,
                    "amount": str(total),
                    "farmer_shortfall": "0",
                    "note": "Agreed",
                },
            )
        self.assertEqual(queue(self.page.get(HOME), "problems")[0], 0)
