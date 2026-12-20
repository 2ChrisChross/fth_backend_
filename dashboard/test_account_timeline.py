"""An Account's timeline (capstone ticket 47, item 9; MoJ Timeline): the
Account and Code Request pages show that Account's audit history, newest
first, with who did it and when, only to Staff who may read the audit log."""

import json
import re
from datetime import datetime, timezone

from django.contrib.auth import get_user_model
from django.test import TestCase

from businesses.models import BulkBuyer
from dashboard.test_accounts_pages import account
from dashboard.test_needs_attention import staff_user
from farmers.models import FarmerCodeRequest
from movers.models import Mover
from shared.models import AccountCodeRequest, AuditLog

TIMELINE = r"<section[^>]*data-account-timeline[^>]*>(.*?)</section>"


def at(day, hour=9):
    return datetime(2026, 12, day, hour, tzinfo=timezone.utc)


def timeline(page):
    found = re.search(TIMELINE, page.content.decode(), re.S)
    return found.group(1) if found else None


def words(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


class AccountTimelineTests(TestCase):
    def setUp(self):
        self.auditor = get_user_model().objects.create_superuser(
            username="timeline_staff", password="LocalStaff!482"
        )
        self.clerk = get_user_model().objects.create_user(
            username="mail_clerk", password="unused", is_staff=True
        )
        self.ana = account("Ana", "Dela Cruz", "Farmer", username="ana_farms")
        self.ben = account("Ben", "Santos", "Farmer", username="ben_farms")
        self.request = FarmerCodeRequest.objects.create(user=self.ana)
        AuditLog.objects.create(
            user=self.ana,
            action_type="CREATE",
            target_table="USERS",
            target_id=self.ana.pk,
            created_at=at(1),
        )
        AuditLog.objects.create(
            user=self.ana,
            staff_user=self.clerk,
            action_type="CODE_ISSUED",
            target_table="FARMER_CODE_REQUESTS",
            target_id=self.request.pk,
            created_at=at(3),
        )
        AuditLog.objects.create(
            user=self.ana,
            staff_user=self.clerk,
            action_type="MANUAL_VERIFY",
            target_table="USERS",
            target_id=self.ana.pk,
            new_values=json.dumps({"reason": "Lives far from the post office"}),
            created_at=at(5),
        )
        AuditLog.objects.create(
            user=self.ben,
            staff_user=self.clerk,
            action_type="CODE_MAILED",
            target_table="FARMER_CODE_REQUESTS",
            created_at=at(6),
        )
        self.farmer_page = f"/dashboard/farmers/{self.ana.pk}/"

    def entries(self, page):
        found = timeline(page)
        self.assertIsNotNone(found, "the page has a timeline")
        return [
            words(item) for item in re.findall(r"<li\b[^>]*>(.*?)</li>", found, re.S)
        ]

    def test_the_farmer_page_shows_the_accounts_history_newest_first(self):
        self.client.force_login(self.auditor)
        entries = self.entries(self.client.get(self.farmer_page))
        self.assertEqual(len(entries), 3)
        self.assertTrue(entries[0].startswith("Manual verify"), entries[0])
        self.assertTrue(entries[1].startswith("Verification Code issued"))
        self.assertTrue(entries[2].startswith("Created"))
        self.assertIn("by mail_clerk", entries[0])
        self.assertIn("Lives far from the post office", entries[0])
        self.assertIn("Dec 5, 2026", entries[0])
        self.assertNotIn("Verification Code mailed", " ".join(entries))
        self.assertIn("About Code Request of Ana Dela Cruz", entries[1])
        self.assertNotIn("About", entries[0], "not about Ana on her own page")

    def test_only_staff_who_may_read_the_audit_log_see_it(self):
        records = staff_user("records_clerk", "farmers.manage_dashboard_records")
        self.client.force_login(records)
        page = self.client.get(self.farmer_page)
        self.assertEqual(page.status_code, 200)
        self.assertIsNone(timeline(page))
        self.assertNotContains(page, "Lives far from the post office")

        readers = staff_user(
            "records_auditor",
            "farmers.manage_dashboard_records",
            "farmers.view_dashboard_audit_logs",
        )
        self.client.force_login(readers)
        self.assertEqual(len(self.entries(self.client.get(self.farmer_page))), 3)

    def test_the_farmer_code_request_page_shows_it_too(self):
        self.client.force_login(self.auditor)
        page = self.client.get(f"/dashboard/farmer-code-requests/{self.request.pk}/")
        self.assertEqual(len(self.entries(page)), 3)

        reviewer = staff_user(
            "reviewer_only",
            "farmers.view_farmer_applications",
            "farmers.view_farmer_code_requests",
        )
        self.client.force_login(reviewer)
        page = self.client.get(f"/dashboard/farmer-code-requests/{self.request.pk}/")
        self.assertEqual(page.status_code, 200)
        self.assertIsNone(timeline(page))

    def test_buyer_and_mover_pages_and_their_code_requests_show_it(self):
        self.client.force_login(self.auditor)
        buyer = account("Carla", "Reyes", "Bulk_Buyer", username="carla")
        business = BulkBuyer.objects.create(user=buyer, business_name="Reyes Eatery")
        manager = account("Juan", "Bautista", "Mover_Manager", username="juan")
        mover = Mover.objects.create(user=manager, mover_name="Bautista Hauling")
        buyer_request = AccountCodeRequest.objects.create(user=buyer, kind="businesses")
        for person in (buyer, manager):
            AuditLog.objects.create(
                user=person,
                staff_user=self.clerk,
                action_type="CODE_MAILED",
                target_table="ACCOUNT_CODE_REQUESTS",
                created_at=at(7),
            )
        for url in (
            f"/dashboard/businesses/{business.pk}/",
            f"/dashboard/movers/{mover.pk}/",
            f"/dashboard/account-code-requests/businesses/{buyer_request.pk}/",
        ):
            with self.subTest(page=url):
                entries = self.entries(self.client.get(url))
                self.assertEqual(len(entries), 1)
                self.assertIn("Verification Code mailed", entries[0])
                self.assertIn("by mail_clerk", entries[0])

    def test_an_account_with_no_history_says_so(self):
        self.client.force_login(self.auditor)
        page = self.client.get(
            f"/dashboard/farmers/{account('Cris', 'Lim', 'Farmer').pk}/"
        )
        self.assertEqual(self.entries(page), [])
        self.assertIn("Nothing recorded yet.", words(timeline(page)))
