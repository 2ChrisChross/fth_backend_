"""Staff Accounts pages and Reports on the Staff look (UI refresh ticket 15):
Code Requests, Farmers, Buyers, Movers, Reports, Message reports and the
Audit log, in the glossary's words."""

import re

from django.contrib.auth import get_user_model
from django.test import TestCase

from farmers.models import FarmerCodeRequest
from shared.models import AccountCodeRequest, User
from shared.registration import resolve_enum_order_id

CODE_REQUESTS = "/dashboard/verification-requests/"


def account(first, last, role=None, verified=0, username=None):
    return User.objects.create(
        first_name=first,
        last_name=last,
        username=username,
        role=resolve_enum_order_id("role", role) if role else None,
        is_verified=verified,
    )


def text(page):
    """The page's visible words, tags removed, spaces collapsed."""
    html = page.content.decode()
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


class StaffPageTestCase(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_superuser(
            username="accounts_staff", password="LocalStaff!482"
        )
        self.client.force_login(self.staff)


class CodeRequestsQueueTests(StaffPageTestCase):
    def setUp(self):
        super().setUp()
        self.waiting = FarmerCodeRequest.objects.create(
            user=account("Waiting", "Farmer", "Farmer")
        )
        self.approved = AccountCodeRequest.objects.create(
            user=account("Approved", "Buyer", "Bulk_Buyer"),
            kind="businesses",
            status=AccountCodeRequest.Status.APPROVED,
        )

    def test_the_queue_opens_on_the_requests_waiting_for_review(self):
        page = self.client.get(CODE_REQUESTS)
        self.assertContains(page, "<h1>Code Requests</h1>", html=True)
        self.assertContains(page, "Waiting Farmer")
        self.assertNotContains(page, "Approved Buyer")
        everything = self.client.get(CODE_REQUESTS, {"status": "all"})
        self.assertContains(everything, "Approved Buyer")

    def test_a_waiting_request_is_reviewed_from_its_own_page(self):
        page = self.client.get(CODE_REQUESTS)
        self.assertNotContains(page, 'value="approve"')
        self.assertNotContains(page, 'value="reject"')
        self.assertContains(
            page, f'href="/dashboard/farmer-code-requests/{self.waiting.pk}/"'
        )
        self.assertIn("Review", text(page))

    def test_an_approved_request_still_gets_its_code_from_the_queue(self):
        page = self.client.get(CODE_REQUESTS, {"status": "approved"})
        self.assertContains(page, 'value="issue"')

    def test_the_queue_uses_the_glossary_words(self):
        words = text(self.client.get(CODE_REQUESTS, {"status": "all"}))
        for avoided in ("Bulk buyer", "Bulk Buyer", "Verification Requests"):
            self.assertNotIn(avoided, words)
        self.assertIn("Buyer", words)


def form_action(page, action):
    """The URL of the form holding the submit button with this action."""
    html = page.content.decode()
    for form in re.findall(r"<form\b.*?</form>", html, re.S):
        if f'value="{action}"' in form:
            found = re.search(r'action="([^"]*)"', form)
            return (found.group(1) if found else "").replace("&amp;", "&")
    return None


class CodeRequestReviewPageTests(StaffPageTestCase):
    def setUp(self):
        super().setUp()
        self.farmer_request = FarmerCodeRequest.objects.create(
            user=account("Waiting", "Farmer", "Farmer")
        )
        self.buyer_request = AccountCodeRequest.objects.create(
            user=account("Waiting", "Buyer", "Bulk_Buyer"), kind="businesses"
        )
        self.farmer_page = f"/dashboard/farmer-code-requests/{self.farmer_request.pk}/"
        self.buyer_page = (
            f"/dashboard/account-code-requests/businesses/{self.buyer_request.pk}/"
        )

    def test_staff_approve_a_farmer_after_seeing_the_request(self):
        page = self.client.get(self.farmer_page)
        action = form_action(page, "approve")
        self.assertIsNotNone(action)
        response = self.client.post(
            action, {"request_id": self.farmer_request.pk, "action": "approve"}
        )
        self.assertRedirects(response, self.farmer_page, fetch_redirect_response=False)
        self.farmer_request.refresh_from_db()
        self.assertEqual(self.farmer_request.status, "approved")
        self.assertIsNone(form_action(self.client.get(self.farmer_page), "approve"))

    def test_rejecting_a_buyer_is_red_confirmed_and_needs_a_reason(self):
        page = self.client.get(self.buyer_page)
        html = page.content.decode()
        reject = re.search(r'<button[^>]*value="reject"[^>]*>', html).group(0)
        self.assertIn("is-danger", reject)
        self.assertIn("data-confirm=", reject)
        self.assertRegex(html, r'<textarea[^>]*name="reason"[^>]*required')
        response = self.client.post(
            form_action(page, "reject"),
            {
                "request_id": self.buyer_request.pk,
                "action": "reject",
                "reason": "Blurry ID",
            },
        )
        self.assertRedirects(response, self.buyer_page, fetch_redirect_response=False)
        self.buyer_request.refresh_from_db()
        self.assertEqual(self.buyer_request.status, "rejected")
        self.assertContains(self.client.get(self.buyer_page), "Blurry ID")

    def test_the_request_page_names_the_account_kind_in_glossary_words(self):
        words = text(self.client.get(self.buyer_page))
        self.assertIn("Buyer Code Request", words)
        self.assertNotIn("Bulk Buyer", words)
        self.assertNotIn("Application", words)

    def test_the_old_per_kind_lists_open_the_one_queue(self):
        for url, expected in (
            (
                "/dashboard/farmer-code-requests/?status=approved",
                CODE_REQUESTS + "?status=approved&type=farmers",
            ),
            (
                "/dashboard/account-code-requests/movers/",
                CODE_REQUESTS + "?type=movers",
            ),
        ):
            with self.subTest(url=url):
                self.assertRedirects(
                    self.client.get(url), expected, fetch_redirect_response=False
                )
