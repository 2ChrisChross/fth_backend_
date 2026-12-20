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


def rows(page):
    """The body rows of the page's first table, as lists of cell texts."""
    html = page.content.decode()
    body = re.search(r"<tbody>(.*?)</tbody>", html, re.S).group(1)
    return [
        [
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", cell)).strip()
            for cell in re.findall(r"<td\b.*?</td>", row, re.S)
        ]
        for row in re.findall(r"<tr\b.*?</tr>", body, re.S)
    ]


class MoversListTests(StaffPageTestCase):
    def setUp(self):
        super().setUp()
        from datetime import datetime, timezone

        from movers.models import Driver, Mover, Vehicle

        manager = account("Juan", "Bautista", "Mover_Manager", verified=1)
        self.mover = Mover.objects.create(
            user=manager,
            mover_name="Bautista Hauling",
            contact_phone="+639170000101",
            contact_email="hauling@example.com",
            date_time_created=datetime(2026, 3, 2, 4, tzinfo=timezone.utc),
        )
        for plate, condition in (("NBC 1234", 1), ("TRK 2468", 2)):
            Vehicle.objects.create(
                user=manager,
                mover=self.mover,
                plate_number=plate,
                max_weight_capacity_kg=1000,
                max_volume_capacity_m3=12,
                current_health_status=condition,
            )
        Driver.objects.create(
            mover=self.mover,
            full_name="Pedro Garcia",
            phone_number="+639170000102",
            licence_number="N01-1",
        )
        waiting = account("Ramon", "Flores", "Mover_Manager")
        Mover.objects.create(
            user=waiting,
            mover_name="Flores Trucking",
            contact_phone="+639175556667",
            contact_email="flores@example.com",
        )
        AccountCodeRequest.objects.create(user=waiting, kind="movers")

    def test_each_mover_is_one_row_with_its_vehicles(self):
        page = self.client.get("/dashboard/movers/")
        listed = rows(page)
        self.assertEqual(len(listed), 2)
        hauling = next(row for row in listed if "Bautista Hauling" in row[0])
        self.assertIn("Juan Bautista", " ".join(hauling))
        self.assertIn("NBC 1234 Healthy", " ".join(hauling))
        self.assertIn("TRK 2468 Maintenance", " ".join(hauling))
        self.assertIn("Mar 2, 2026", " ".join(hauling))
        self.assertContains(page, f'href="/dashboard/movers/{self.mover.pk}/"')

    def test_movers_are_filtered_by_verified_and_vehicle_condition(self):
        listed = rows(
            self.client.get("/dashboard/movers/", {"status_filter": "verified"})
        )
        self.assertEqual([row[0].split(" ")[0] for row in listed], ["Bautista"])
        listed = rows(
            self.client.get("/dashboard/movers/", {"condition": "maintenance"})
        )
        self.assertEqual(len(listed), 1)
        self.assertIn("Bautista Hauling", listed[0][0])
        listed = rows(self.client.get("/dashboard/movers/", {"q": "Flores"}))
        self.assertEqual(len(listed), 1)

    def test_a_mover_waiting_for_its_code_request_shows_when_it_registered(self):
        listed = rows(
            self.client.get("/dashboard/movers/", {"status_filter": "pending"})
        )
        self.assertEqual(len(listed), 1)
        self.assertIn("Today", " ".join(listed[0]))

    def test_the_movers_list_speaks_of_vehicle_condition(self):
        words = text(self.client.get("/dashboard/movers/"))
        self.assertNotIn("Stage", words)
        self.assertNotIn("Driver ", words.replace("Drivers", ""))
        self.assertIn("Verified", words)

    def test_a_movers_page_lists_its_vehicles_and_drivers(self):
        page = self.client.get(f"/dashboard/movers/{self.mover.pk}/")
        self.assertContains(page, "<h1>Bautista Hauling</h1>", html=True)
        words = text(page)
        for value in ("Juan Bautista", "NBC 1234", "TRK 2468", "Pedro Garcia"):
            self.assertIn(value, words)
        self.assertIn("Vehicle condition", words)

    def test_phone_numbers_read_as_people_say_them_and_still_call(self):
        page = self.client.get(f"/dashboard/movers/{self.mover.pk}/")
        self.assertContains(page, '<a href="tel:+639170000101">0917 000 0101</a>')
        self.assertContains(page, '<a href="tel:+639170000102">0917 000 0102</a>')
        self.assertNotIn("+639170000101", text(page))
        listed = text(self.client.get("/dashboard/movers/"))
        self.assertNotIn("+639170000101", listed)
        self.assertNotIn("+639175556667", listed)

    def test_staff_change_a_vehicle_condition_on_the_movers_page(self):
        from movers.models import Vehicle

        url = f"/dashboard/movers/{self.mover.pk}/"
        vehicle = Vehicle.objects.get(plate_number="TRK 2468")
        response = self.client.post(
            "/dashboard/movers/",
            {
                "section": "movers",
                "target_id": vehicle.pk,
                "stage": "1",
                "next": url,
            },
        )
        self.assertRedirects(response, url, fetch_redirect_response=False)
        vehicle.refresh_from_db()
        self.assertEqual(vehicle.current_health_status, 1)
        self.assertContains(self.client.get(url), "Vehicle condition saved.", count=1)

    def test_a_vehicle_change_never_sends_staff_off_the_dashboard(self):
        from movers.models import Vehicle

        vehicle = Vehicle.objects.get(plate_number="TRK 2468")
        response = self.client.post(
            "/dashboard/movers/",
            {
                "section": "movers",
                "target_id": vehicle.pk,
                "stage": "1",
                "next": "https://example.com/dashboard/",
            },
        )
        self.assertRedirects(
            response, "/dashboard/movers/", fetch_redirect_response=False
        )


class BuyersListTests(StaffPageTestCase):
    def setUp(self):
        super().setUp()
        from datetime import datetime, timezone

        from businesses.models import BulkBuyer

        self.ben = account("Ben", "Santos", "Bulk_Buyer", verified=1)
        self.market = BulkBuyer.objects.create(
            user=self.ben,
            business_name="Santos Fresh Market",
            date_time_created=datetime(2026, 1, 5, 4, tzinfo=timezone.utc),
        )
        liza = account("Liza", "Cruz", "Bulk_Buyer")
        BulkBuyer.objects.create(user=liza, business_name="Cruz Fruit Stand")
        AccountCodeRequest.objects.create(user=liza, kind="businesses")

    def test_buyers_are_listed_by_business_with_their_buyer(self):
        page = self.client.get("/dashboard/businesses/")
        self.assertContains(page, "<h1>Buyers</h1>", html=True)
        listed = rows(page)
        market = next(row for row in listed if "Santos Fresh Market" in row[0])
        self.assertIn("Ben Santos", market)
        self.assertIn("Verified", market)
        self.assertIn("Jan 5, 2026", market)
        stand = next(row for row in listed if "Cruz Fruit Stand" in row[0])
        self.assertIn("Today", stand)
        self.assertContains(page, f'href="/dashboard/businesses/{self.market.pk}/"')
        self.assertNotIn("Bulk", text(page))

    def test_the_verified_chip_lists_verified_buyers(self):
        listed = rows(
            self.client.get("/dashboard/businesses/", {"status_filter": "verified"})
        )
        self.assertEqual([row[0] for row in listed], ["Santos Fresh Market"])

    def test_a_buyers_page_shows_strikes_and_an_unpaid_block(self):
        page = self.client.get(f"/dashboard/businesses/{self.market.pk}/")
        self.assertContains(page, "<h1>Santos Fresh Market</h1>", html=True)
        words = text(page)
        self.assertIn("Ben Santos", words)
        self.assertIn("No Strikes.", words)
        self.assertNotIn("Blocked from proposing", words)


class FarmersListTests(StaffPageTestCase):
    def setUp(self):
        super().setUp()
        self.ana = account("Ana", "Dela Cruz", "Farmer", verified=1)
        self.mario = account("Mario", "Lopez", "Farmer")
        FarmerCodeRequest.objects.create(user=self.mario)

    def test_farmers_show_verified_and_when_they_registered(self):
        page = self.client.get("/dashboard/farmers/")
        listed = rows(page)
        ana = next(row for row in listed if row[0] == "Ana Dela Cruz")
        self.assertIn("Verified", ana)
        mario = next(row for row in listed if row[0] == "Mario Lopez")
        self.assertIn("Pending", mario)
        self.assertIn("Today", mario)
        self.assertContains(page, f'href="/dashboard/farmers/{self.ana.pk}/"')
        words = text(page)
        self.assertNotIn("Registered", words)
        # Delete is on the Farmer's own page, not on every row.
        self.assertNotIn("Delete", words)

    def test_status_chips_and_one_sort_filter_the_list(self):
        page = self.client.get("/dashboard/farmers/", {"status_filter": "verified"})
        self.assertEqual([row[0] for row in rows(page)], ["Ana Dela Cruz"])
        self.assertContains(page, 'aria-current="true">Verified</a>')
        page = self.client.get("/dashboard/farmers/", {"sort": "newest"})
        self.assertEqual(rows(page)[0][0], "Mario Lopez")
        self.assertNotContains(page, 'name="sort_dir"')


class AuditLogTests(StaffPageTestCase):
    def setUp(self):
        super().setUp()
        from django.utils import timezone

        from movers.models import Mover, Vehicle
        from shared.models import AuditLog

        manager = account("Juan", "Bautista", "Mover_Manager", verified=1)
        self.mover = Mover.objects.create(
            user=manager, mover_name="Bautista Hauling", contact_phone="1"
        )
        vehicle = Vehicle.objects.create(
            user=manager, mover=self.mover, plate_number="NBC 1234"
        )
        self.code_request = FarmerCodeRequest.objects.create(
            user=account("Mario", "Lopez", "Farmer")
        )
        now = timezone.now()
        for action, table, target, user in (
            ("ORDER_CANCELLED_BY_STAFF", "ORDER_TERMS", 41, None),
            ("UPDATE_STATUS", "VEHICLES", vehicle.pk, manager),
            (
                "CODE_REQUEST_APPROVED",
                "FARMER_CODE_REQUESTS",
                self.code_request.pk,
                self.code_request.user,
            ),
        ):
            AuditLog.objects.create(
                staff_user=self.staff,
                user=user,
                action_type=action,
                target_table=table,
                target_id=target,
                created_at=now,
            )

    def test_entries_read_as_plain_words_and_link_to_their_target(self):
        page = self.client.get("/dashboard/audit-logs/")
        words = text(page)
        for raw in ("ORDER_TERMS", "ORDER_CANCELLED_BY_STAFF", "VEHICLES"):
            self.assertNotIn(raw, words)
        for plain in (
            "Order cancelled by Staff",
            "Vehicle condition changed",
            "Code Request approved",
            "Vehicle NBC 1234",
        ):
            self.assertIn(plain, words)
        self.assertContains(
            page, 'href="/dashboard/marketplace-orders/41/">Order #41</a>'
        )
        self.assertContains(page, f'href="/dashboard/movers/{self.mover.pk}/"')
        self.assertContains(
            page, f'href="/dashboard/farmer-code-requests/{self.code_request.pk}/"'
        )

    def test_entries_are_filtered_by_action_and_target_from_lists(self):
        page = self.client.get(
            "/dashboard/audit-logs/", {"action_type": "UPDATE_STATUS"}
        )
        self.assertEqual(len(rows(page)), 1)
        self.assertContains(page, '<option value="UPDATE_STATUS" selected>')
        page = self.client.get("/dashboard/audit-logs/", {"target_type": "ORDER_TERMS"})
        self.assertEqual(len(rows(page)), 1)
        self.assertIn("Order #41", " ".join(rows(page)[0]))


class ReportsTests(StaffPageTestCase):
    def test_reports_count_accounts_by_verified_and_link_to_their_lists(self):
        from businesses.models import BulkBuyer
        from movers.models import Mover

        BulkBuyer.objects.create(
            user=account("Ben", "Santos", "Bulk_Buyer", verified=1),
            business_name="Market",
        )
        Mover.objects.create(
            user=account("Juan", "Bautista", "Mover_Manager"),
            mover_name="Hauling",
            contact_phone="1",
        )
        AccountCodeRequest.objects.create(user=account("New", "One"), kind="movers")
        page = self.client.get("/dashboard/reports/")
        html = page.content.decode().replace("&amp;", "&")
        for href, words in (
            ('href="/dashboard/businesses/"', "Buyers"),
            ('href="/dashboard/businesses/?status_filter=verified"', "1 Verified"),
            ('href="/dashboard/movers/"', "Movers"),
            ('href="/dashboard/movers/?status_filter=pending"', "1 Pending"),
            (
                'href="/dashboard/verification-requests/?status=pending_review"',
                "Code Requests",
            ),
        ):
            self.assertIn(href, html)
            self.assertIn(words, text(page))
        words = text(page)
        for avoided in ("Bulk", "registered", "Back to dashboard", "Combined"):
            self.assertNotIn(avoided, words)


class MessageReportTests(StaffPageTestCase):
    def setUp(self):
        super().setUp()
        from shared.models import Conversation, ConversationMessage, MessageReport

        self.ana = account("Ana", "Dela Cruz", "Farmer", username="demo_farmer")
        self.ben = account("Ben", "Santos", "Bulk_Buyer", username="demo_buyer")
        first, second = sorted((self.ana, self.ben), key=lambda user: user.pk)
        conversation = Conversation.objects.create(first=first, second=second)
        ConversationMessage.objects.create(
            conversation=conversation, sender=self.ben, body="Are they ready?"
        )
        ConversationMessage.objects.create(
            conversation=conversation, sender=self.ana, body="Rude words"
        )
        self.report = MessageReport.objects.create(
            conversation=conversation, reporter=self.ben, reason="Rude reply"
        )

    def test_reports_are_listed_with_who_reported_and_why(self):
        page = self.client.get("/dashboard/message-reports/")
        listed = rows(page)
        self.assertEqual(len(listed), 1)
        self.assertIn("Ben Santos", " ".join(listed[0]))
        self.assertIn("Rude reply", " ".join(listed[0]))
        self.assertContains(
            page, f'href="/dashboard/message-reports/{self.report.pk}/"'
        )

    def test_a_report_shows_the_conversation_and_staff_messages_once(self):
        from dashboard.test_reports_and_messages import with_flash_message

        with_flash_message(self.client, "Saved the change.")
        page = self.client.get(f"/dashboard/message-reports/{self.report.pk}/")
        self.assertContains(page, "Saved the change.", count=1)
        words = text(page)
        for value in ("Are they ready?", "Rude words", "Ana Dela Cruz", "Rude reply"):
            self.assertIn(value, words)


class FarmerPageTests(StaffPageTestCase):
    def setUp(self):
        super().setUp()
        self.ana = account("Ana", "Dela Cruz", "Farmer", verified=1)
        self.url = f"/dashboard/farmers/{self.ana.pk}/"

    def test_the_farmers_page_says_verified(self):
        page = self.client.get(self.url)
        self.assertContains(page, "<h1>Ana Dela Cruz</h1>", html=True)
        words = text(page)
        self.assertIn("Verified", words)
        self.assertNotIn("Registered", words)

    def test_delete_is_red_set_apart_and_confirmed_by_typing_the_name(self):
        html = self.client.get(self.url).content.decode()
        zone = html.split('class="staff-danger-zone"')[1].split("</section>")[0]
        button = re.search(r"<button[^>]*>", zone).group(0)
        self.assertIn("is-danger", button)
        # Capstone ticket 47: Staff type the name instead of a dialog.
        self.assertIn('name="confirm_name"', zone)
        words = " ".join(re.sub(r"<[^>]+>", " ", zone).split())
        self.assertIn("To delete Ana Dela Cruz, type the name Ana Dela Cruz", words)
        self.assertIn(f'action="/dashboard/farmers/delete/{self.ana.pk}/"', zone)
        self.assertNotIn("window.confirm", html)
        self.assertNotIn('id="delete-dialog"', html)

    def test_the_farms_tab_scrolls_with_the_page(self):
        page = self.client.get(self.url, {"view": "farms"})
        self.assertNotContains(page, "farm-scroll")
        self.assertContains(page, 'aria-current="page"')
