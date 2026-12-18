import os
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core import mail
from django.db import transaction
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from businesses.models import BulkBuyer
from farmers.models import Crop, CropCalendar, Farm, MarketplaceListing
from movers.models import Driver, Mover, Vehicle
from shared.code_workflows import review_account_code_request
from shared.models import (
    AccountCodeRequest,
    Address,
    EmailAddress,
    Notification,
    User,
)
from shared.notifications import Kind, notify
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "TestPassword!482"


class FailingChannel:
    def send(self, notification, email):
        raise RuntimeError("provider down")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class NotificationTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        role = lambda name: resolve_enum_order_id("role", name)  # noqa: E731
        cls.buyer = User.objects.create(
            username="notify_buyer",
            password_hash=make_password(PASSWORD),
            role=role("Bulk_Buyer"),
            is_verified=1,
            first_name="Bea",
            last_name="Buyer",
        )
        cls.farmer = User.objects.create(
            username="notify_farmer",
            password_hash=make_password(PASSWORD),
            role=role("Farmer"),
            is_verified=1,
        )
        cls.manager = User.objects.create(
            username="notify_manager",
            password_hash=make_password(PASSWORD),
            role=role("Mover_Manager"),
            is_verified=1,
        )
        pickup = Address.objects.create(street_address="Pickup")
        destination = Address.objects.create(street_address="Destination")
        BulkBuyer.objects.create(
            user=cls.buyer, address=destination, business_name="Buyer"
        )
        cls.company = Mover.objects.create(
            user=cls.manager,
            mover_name="Haulers",
            contact_phone="123",
            contact_email="haulers@example.com",
        )
        farm = Farm.objects.create(user=cls.farmer, address=pickup)
        cls.crop = Crop.objects.create(farm=farm, available_stock_kg=Decimal("100"))
        calendar = CropCalendar.objects.create(crop=cls.crop, pickup_address=pickup)
        cls.listing = MarketplaceListing.objects.create(
            crop=cls.crop,
            calendar=calendar,
            listing_title="Mango",
            listing_price_per_kg=Decimal("4.25"),
            is_active=1,
        )
        cls.vehicle = Vehicle.objects.create(
            user=cls.manager,
            mover=cls.company,
            plate_number="ABC",
            max_weight_capacity_kg=Decimal("30"),
            max_volume_capacity_m3=Decimal("10"),
            body_type=1,
        )
        cls.driver = Driver.objects.create(
            mover=cls.company,
            full_name="Dan Driver",
            phone_number="+639170000555",
            licence_number="N01-23-456789",
        )

    def client_for(self, role, user):
        client = APIClient()
        response = client.post(
            f"/api/{role}/login/",
            {"username": user.username, "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return client

    def kinds(self, user):
        return list(
            Notification.objects.filter(user=user)
            .order_by("notification_id")
            .values_list("kind", flat=True)
        )

    # Service and channels

    def test_email_is_sent_after_commit_only_when_requested(self):
        EmailAddress.objects.create(user=self.buyer, email_address="bea@example.com")
        with self.captureOnCommitCallbacks(execute=True):
            notify(self.buyer, Kind.ACCOUNT_APPROVED, "Approved", "Body", email=True)
            notify(self.buyer, Kind.ORDER_PLACED, "In-app only")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["bea@example.com"])
        self.assertIn("Approved", mail.outbox[0].subject)
        self.assertEqual(Notification.objects.filter(user=self.buyer).count(), 2)

    def test_rolled_back_event_leaves_no_notification_or_email(self):
        EmailAddress.objects.create(user=self.buyer, email_address="bea@example.com")
        with self.captureOnCommitCallbacks(execute=True):
            try:
                with transaction.atomic():
                    notify(self.buyer, Kind.ACCOUNT_APPROVED, "Approved", email=True)
                    raise RuntimeError("event failed")
            except RuntimeError:
                pass
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(Notification.objects.filter(user=self.buyer).exists())

    @override_settings(
        NOTIFICATION_CHANNELS=[
            "shared.test_notifications.FailingChannel",
            "shared.notifications.EmailChannel",
        ]
    )
    def test_failing_channel_is_logged_and_others_still_run(self):
        with (
            self.assertLogs("shared.notifications", "ERROR"),
            self.captureOnCommitCallbacks(execute=True),
        ):
            notify(self.manager, Kind.ACCOUNT_APPROVED, "Approved", email=True)
        # Mover Managers fall back to the company contact email.
        self.assertEqual(mail.outbox[0].to, ["haulers@example.com"])

    # API

    def test_inbox_lists_marks_read_and_is_scoped_to_the_user(self):
        mine = notify(self.buyer, Kind.ORDER_PLACED, "One")
        notify(self.buyer, Kind.ORDER_PLACED, "Two")
        other = notify(self.farmer, Kind.ORDER_PLACED, "Not yours")
        client = self.client_for("businesses", self.buyer)
        response = client.get("/api/businesses/notifications/")
        self.assertEqual([item["title"] for item in response.data], ["Two", "One"])
        response = client.get("/api/businesses/notifications/unread-count/")
        self.assertEqual(response.data, {"unread": 2})
        response = client.post(f"/api/businesses/notifications/{mine.pk}/read/")
        self.assertIsNotNone(response.data["read_at"])
        response = client.get("/api/businesses/notifications/?unread=1&limit=10")
        self.assertEqual(response.data["count"], 1)
        response = client.post(f"/api/businesses/notifications/{other.pk}/read/")
        self.assertEqual(response.status_code, 404)
        response = client.post("/api/businesses/notifications/read-all/")
        self.assertEqual(response.data, {"marked_read": 1})
        other.refresh_from_db()
        self.assertIsNone(other.read_at)

    def test_inbox_requires_the_role_token(self):
        client = self.client_for("businesses", self.buyer)
        response = client.get("/api/movers/notifications/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            APIClient().get("/api/farmers/notifications/").status_code, 401
        )

    # Events

    def test_order_trip_and_cancel_events(self):
        buyer = self.client_for("businesses", self.buyer)
        response = buyer.post(
            "/api/businesses/orders/",
            {
                "listing_id": self.listing.pk,
                "quantity_kg": "10",
                "delivery_company_id": self.company.pk,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        order_id = response.data["order_id"]
        self.assertEqual(self.kinds(self.farmer), [Kind.ORDER_PLACED])
        self.assertEqual(self.kinds(self.manager), [Kind.DELIVERY_ASSIGNED])

        manager = self.client_for("movers", self.manager)
        response = manager.post(
            "/api/movers/trips/",
            {
                "driver_id": self.driver.pk,
                "vehicle_id": self.vehicle.pk,
                "order_ids": [order_id],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        trip_id = response.data["trip_id"]
        for status in (2, 3):
            response = manager.patch(
                f"/api/movers/trips/{trip_id}/",
                {"trip_status": status},
                format="json",
            )
            self.assertEqual(response.status_code, 200, response.data)
        trip_kinds = [Kind.TRIP_PLANNED, Kind.TRIP_IN_TRANSIT, Kind.TRIP_COMPLETED]
        self.assertEqual(self.kinds(self.buyer), trip_kinds)
        self.assertEqual(self.kinds(self.farmer), [Kind.ORDER_PLACED, *trip_kinds])

        response = buyer.post(
            "/api/businesses/orders/",
            {"listing_id": self.listing.pk, "quantity_kg": "5"},
            format="json",
        )
        response = buyer.post(
            f"/api/businesses/orders/{response.data['order_id']}/cancel/",
            {},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.kinds(self.farmer)[-1], Kind.ORDER_CANCELLED)

    def test_messages_notify_once_per_unread_conversation(self):
        buyer = self.client_for("businesses", self.buyer)
        response = buyer.post(
            "/api/businesses/conversations/",
            {"recipient_id": self.farmer.pk},
            format="json",
        )
        conversation_id = response.data["conversation_id"]
        url = f"/api/businesses/conversations/{conversation_id}/messages/"
        for text in ("Hello", "Are you there?"):
            response = buyer.post(url, {"body": text}, format="json")
            self.assertEqual(response.status_code, 201, response.data)
        notifications = Notification.objects.filter(
            user=self.farmer, kind=Kind.MESSAGE_RECEIVED
        )
        self.assertEqual(notifications.count(), 1)
        # A Buyer is named by their Business ("Buyer" here), not the person
        # (UI refresh ticket 19).
        self.assertEqual(notifications.get().title, "New message from Buyer")
        notifications.update(read_at="2026-12-08T00:00:00Z")
        buyer.post(url, {"body": "Again"}, format="json")
        self.assertEqual(notifications.count(), 2)

    def test_review_decisions_notify_and_email_the_applicant(self):
        staff = get_user_model().objects.create_user("notify_staff", password="x")
        applicant = User.objects.create(
            username="notify_applicant",
            password_hash=make_password(PASSWORD),
            role=resolve_enum_order_id("role", "Bulk_Buyer"),
            is_verified=0,
        )
        EmailAddress.objects.create(user=applicant, email_address="app@example.com")
        code_request = AccountCodeRequest.objects.create(
            user=applicant, kind="businesses"
        )
        with self.captureOnCommitCallbacks(execute=True):
            review_account_code_request(
                code_request.pk, staff, "reject", "Blurry permit"
            )
        notification = Notification.objects.get(user=applicant)
        self.assertEqual(notification.kind, Kind.ACCOUNT_REJECTED)
        self.assertIn("Blurry permit", notification.body)
        self.assertEqual(mail.outbox[0].to, ["app@example.com"])

    def test_stored_delivery_kinds_take_the_glossary_words(self):
        """Ticket 32: notifications stored under the old kinds still show up,
        under the new ones, after the migration (and go back on reversal)."""
        from importlib import import_module

        from django.apps import apps

        migration = import_module("shared.migrations.0024_delivery_chosen_kinds")
        stored = ["delivery.claimed", "delivery.unclaimed", "delivery.released"]
        for kind in stored:
            Notification.objects.create(user=self.buyer, kind=kind, title=kind)

        def kinds():
            return {n.title: n.kind for n in Notification.objects.all()}

        migration.forwards(apps, None)
        self.assertEqual(
            kinds(),
            {
                "delivery.claimed": "delivery.chosen",
                "delivery.unclaimed": "delivery.unchosen",
                "delivery.released": "delivery.released",
            },
        )
        migration.backwards(apps, None)
        self.assertEqual(kinds(), {kind: kind for kind in stored})


class NotificationWidgetTests(SimpleTestCase):
    @patch("movers.web_views.enum_rows", return_value=[(1, "Other")])
    def test_every_dashboard_includes_the_inbox_for_its_role(self, rows):
        pages = {
            "farmer_web_dashboard": "/api/farmers",
            "buyer_web_dashboard": "/api/businesses",
            "mover_web_dashboard": "/api/movers",
        }
        for name, api in pages.items():
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(
                    response, f'data-notifications-root data-api="{api}"'
                )
                # A menu link to Notifications: the old frame's data-view, or
                # the shared frame's data-menu-key (ticket 05).
                self.assertRegex(
                    response.content.decode(), r'data-(view|menu-key)="notifications"'
                )
                self.assertContains(response, "shared/notifications.js")
