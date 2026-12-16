"""Ticket 26: accepted Preorders take their stock when the harvest is entered,
so ordinary Orders can only buy what is left."""

import threading
import time
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.core import mail
from django.db import connection, transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from businesses.cancellation import Requester, cancel
from businesses.models import OrderTerms
from businesses.order_flow import enter_stock, mark_paid
from businesses.test_orders_v3 import RUN_DATABASE_TESTS, OrderFlowTestBase
from farmers.models import Crop, CropCalendar, CropType, Farm, MarketplaceListing
from shared.models import Address, Notification, Order, User
from shared.registration import resolve_enum_order_id


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class PreorderStockTests(OrderFlowTestBase):
    """A Crop expecting 100 kg, harvested within the next 30-40 days."""

    def setUp(self):
        super().setUp()
        today = timezone.localdate()
        self.harvest_day = today + timedelta(days=30)
        self.future_crop = Crop.objects.create(
            farm=self.crop.farm, crop_type=self.crop.crop_type
        )
        calendar = CropCalendar.objects.create(
            crop=self.future_crop,
            pickup_address=self.farm_address,
            expected_quantity_kg=Decimal("100"),
            harvesting_start=self.harvest_day,
            harvesting_end=today + timedelta(days=40),
        )
        self.preorder_listing = MarketplaceListing.objects.create(
            crop=self.future_crop,
            calendar=calendar,
            listing_title="Next month's tomatoes",
            listing_price_per_kg=Decimal("30.00"),
            is_active=1,
        )

    def order(self, quantity):
        """The Buyer proposes on the future Crop's Listing."""
        return self.buyer_api.post(
            "/api/businesses/v3/orders/",
            {
                "listing_id": self.preorder_listing.pk,
                "quantity_kg": quantity,
                "agreed_price_per_kg": "30.00",
                "idempotency_key": str(uuid.uuid4()),
            },
            format="json",
        )

    def accepted_preorder(self, quantity):
        response = self.order(quantity)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["is_preorder"])
        order_id = response.data["order_id"]
        accepted = self.farmer_api.post(
            f"/api/farmers/v3/orders/{order_id}/accept/",
            {"pickup_date": self.harvest_day.isoformat()},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200, accepted.data)
        return order_id

    def enter_stock(self, quantity):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.farmer_api.patch(
                f"/api/farmers/listings/{self.preorder_listing.pk}/",
                {"available_stock_kg": quantity},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        return response

    def harvested_stock(self):
        self.future_crop.refresh_from_db()
        return self.future_crop.available_stock_kg

    def test_entering_the_harvest_takes_the_preorders_first(self):
        # 100 kg expected, 80 kg preordered, then the Farmer enters 100 kg.
        self.accepted_preorder("50.00")
        self.accepted_preorder("30.00")
        response = self.enter_stock("100.00")
        self.assertEqual(response.data["available_stock_kg"], Decimal("20.00"))
        self.assertEqual(self.harvested_stock(), Decimal("20.00"))
        # Ordinary Orders can only buy the 20 kg left, never 100 kg.
        self.assertEqual(self.order("21.00").status_code, 400)
        ordinary = self.order("20.00")
        self.assertEqual(ordinary.status_code, 201, ordinary.data)
        self.assertFalse(ordinary.data["is_preorder"])

    def test_editing_the_stock_again_does_not_take_the_preorders_twice(self):
        self.accepted_preorder("80.00")
        self.enter_stock("100.00")
        self.assertEqual(self.harvested_stock(), Decimal("20.00"))
        # The Farmer corrects what is left for ordinary Orders.
        self.enter_stock("50.00")
        self.assertEqual(self.harvested_stock(), Decimal("50.00"))
        self.enter_stock("50.00")
        self.assertEqual(self.harvested_stock(), Decimal("50.00"))

    def test_editing_other_fields_takes_nothing(self):
        self.accepted_preorder("80.00")
        response = self.farmer_api.patch(
            f"/api/farmers/listings/{self.preorder_listing.pk}/",
            {"title": "Renamed"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(self.harvested_stock())

    def test_a_withdrawn_preorder_returns_its_stock_to_the_crop(self):
        order_id = self.accepted_preorder("50.00")
        self.accepted_preorder("30.00")
        self.enter_stock("100.00")
        response = self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/withdraw/"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.harvested_stock(), Decimal("70.00"))
        # Withdrawn Orders are never taken again.
        self.enter_stock("70.00")
        self.assertEqual(self.harvested_stock(), Decimal("70.00"))

    def test_a_cancelled_preorder_returns_its_stock_to_the_crop(self):
        order_id = self.accepted_preorder("50.00")
        self.enter_stock("100.00")
        mark_paid(order_id, "test-payment")
        cancel(order_id, Requester.FARMER, "Hail damage")
        self.assertEqual(self.harvested_stock(), Decimal("100.00"))

    def test_a_preorder_declined_before_the_harvest_takes_nothing(self):
        self.accepted_preorder("50.00")
        proposed = self.order("20.00").data["order_id"]
        declined = self.farmer_api.post(
            f"/api/farmers/v3/orders/{proposed}/decline/", {}, format="json"
        )
        self.assertEqual(declined.status_code, 200, declined.data)
        self.enter_stock("100.00")
        self.assertEqual(self.harvested_stock(), Decimal("50.00"))

    @override_settings(STAFF_ALERT_EMAILS=["ops@example.com"])
    def test_a_short_harvest_goes_to_zero_and_alerts_the_farmer_and_staff(self):
        first = self.accepted_preorder("50.00")
        second = self.accepted_preorder("30.00")
        self.enter_stock("60.00")
        self.assertEqual(self.harvested_stock(), Decimal("0.00"))
        self.assertEqual(
            OrderTerms.objects.get(order_id=first).preorder_taken_kg, Decimal("50.00")
        )
        self.assertEqual(
            OrderTerms.objects.get(order_id=second).preorder_taken_kg, Decimal("10.00")
        )
        alert = Notification.objects.get(user=self.farmer, kind="preorder.short")
        self.assertIn(f"Order #{second}: 20.00 kg short", alert.body)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["ops@example.com"])
        self.assertIn(f"Order #{second}: 20.00 kg short", mail.outbox[0].body)
        self.assertNotIn(f"Order #{first}:", mail.outbox[0].body)
        # Nothing is left for ordinary Orders.
        self.assertEqual(self.order("1.00").status_code, 400)

    def test_a_short_preorder_returns_only_what_it_took(self):
        self.accepted_preorder("50.00")
        second = self.accepted_preorder("30.00")
        self.enter_stock("60.00")
        self.buyer_api.post(f"/api/businesses/v3/orders/{second}/withdraw/")
        self.assertEqual(self.harvested_stock(), Decimal("10.00"))

    def test_more_stock_later_covers_the_shortfall_once(self):
        self.accepted_preorder("50.00")
        second = self.accepted_preorder("30.00")
        self.enter_stock("60.00")
        # The Farmer finds 25 kg more: 20 kg finish the short Preorder.
        self.enter_stock("25.00")
        self.assertEqual(self.harvested_stock(), Decimal("5.00"))
        self.assertEqual(
            OrderTerms.objects.get(order_id=second).preorder_taken_kg, Decimal("30.00")
        )
        self.assertEqual(
            Notification.objects.filter(
                user=self.farmer, kind="preorder.short"
            ).count(),
            1,
        )

    def test_a_preorder_accepted_after_the_harvest_takes_its_stock(self):
        proposed = self.order("30.00").data["order_id"]
        self.enter_stock("100.00")
        self.assertEqual(self.harvested_stock(), Decimal("100.00"))
        accepted = self.farmer_api.post(
            f"/api/farmers/v3/orders/{proposed}/accept/",
            {"pickup_date": self.harvest_day.isoformat()},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200, accepted.data)
        self.assertEqual(self.harvested_stock(), Decimal("70.00"))

    def test_a_preorder_accepted_after_a_smaller_harvest_is_refused(self):
        proposed = self.order("30.00").data["order_id"]
        self.enter_stock("20.00")
        accepted = self.farmer_api.post(
            f"/api/farmers/v3/orders/{proposed}/accept/",
            {"pickup_date": self.harvest_day.isoformat()},
            format="json",
        )
        self.assertEqual(accepted.status_code, 409)
        self.assertEqual(self.harvested_stock(), Decimal("20.00"))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ConcurrentStockEntryTests(TransactionTestCase):
    """Two stock entries committed from two connections at once."""

    databases = {"default"}

    def _fixture_teardown(self):
        # Keep the prepared test database (its seeded rows) instead of
        # flushing it; remove_rows deletes only what this test created.
        pass

    def setUp(self):
        self.addCleanup(self.remove_rows)
        self.remove_rows()  # Anything a crashed run left behind.
        role = resolve_enum_order_id("role", "Farmer")
        self.farmer = User.objects.create(username="t26_farmer", role=role)
        self.buyer = User.objects.create(
            username="t26_buyer", role=resolve_enum_order_id("role", "Bulk_Buyer")
        )
        self.address = Address.objects.create(street_address="T26 farm road")
        self.farm = Farm.objects.create(user=self.farmer, address=self.address)
        self.crop_type = CropType.objects.create(crop_name="T26 squash")
        self.crop = Crop.objects.create(farm=self.farm, crop_type=self.crop_type)
        self.calendar = CropCalendar.objects.create(
            crop=self.crop, expected_quantity_kg=Decimal("100")
        )
        self.listing = MarketplaceListing.objects.create(
            crop=self.crop,
            calendar=self.calendar,
            listing_title="Squash",
            listing_price_per_kg=Decimal("30.00"),
            is_active=1,
        )
        self.terms = [self.accepted_preorder(kg) for kg in ("50.00", "30.00")]

    def accepted_preorder(self, quantity):
        now = timezone.now()
        order = Order.objects.create(
            buyer=self.buyer, total_payment=0, created_at=now, updated_at=now
        )
        return OrderTerms.objects.create(
            order=order,
            listing=self.listing,
            crop=self.crop,
            farmer=self.farmer,
            quantity_kg=Decimal(quantity),
            agreed_price_per_kg=Decimal("30.00"),
            status=OrderTerms.Status.ACCEPTED,
            is_preorder=True,
            accepted_at=now,
            pickup_date=timezone.localdate() + timedelta(days=30),
        )

    def remove_rows(self):
        crops = Crop.objects.filter(crop_type__crop_name="T26 squash")
        terms = OrderTerms.objects.filter(crop__in=crops)
        orders = list(terms.values_list("order_id", flat=True))
        terms.delete()
        Order.objects.filter(pk__in=orders).delete()
        MarketplaceListing.objects.filter(crop__in=crops).delete()
        CropCalendar.objects.filter(crop__in=crops).delete()
        farms = list(crops.values_list("farm_id", flat=True))
        crops.delete()
        Farm.objects.filter(pk__in=farms).delete()
        CropType.objects.filter(crop_name="T26 squash").delete()
        Address.objects.filter(street_address="T26 farm road").delete()
        User.objects.filter(username__in=["t26_farmer", "t26_buyer"]).delete()

    def test_two_stock_entries_at_once_take_each_preorder_once(self):
        first_entered = threading.Event()
        errors = []

        def first():
            try:
                with transaction.atomic():
                    enter_stock(self.crop.pk, Decimal("100.00"))
                    first_entered.set()
                    # Hold the locks while the second entry starts.
                    time.sleep(0.5)
            except Exception as error:
                errors.append(error)
            finally:
                first_entered.set()
                connection.close()

        def second():
            try:
                first_entered.wait(5)
                with transaction.atomic():
                    enter_stock(self.crop.pk, Decimal("90.00"))
            except Exception as error:
                errors.append(error)
            finally:
                connection.close()

        threads = [threading.Thread(target=first), threading.Thread(target=second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(errors, [])
        for terms in self.terms:
            terms.refresh_from_db()
            self.assertEqual(terms.preorder_taken_kg, terms.quantity_kg)
        self.crop.refresh_from_db()
        # The second entry came after the Preorders were taken, so it is
        # simply what is left for ordinary Orders.
        self.assertEqual(self.crop.available_stock_kg, Decimal("90.00"))
