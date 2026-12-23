"""Proposing to several Farms at once (capstone ticket 07):
POST /api/businesses/v3/orders/batch/ creates one v3 Order per item, all or
nothing, with errors reported per item."""

import uuid
from decimal import Decimal
from unittest import skipUnless

from django.utils import timezone

from businesses.models import OrderTerms
from businesses.test_orders_v3 import RUN_DATABASE_TESTS, OrderFlowTestBase
from farmers.models import Crop, CropCalendar, CropType, Farm, MarketplaceListing
from shared.models import Address, Notification, Order

URL = "/api/businesses/v3/orders/batch/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ProposeToSeveralFarmsTests(OrderFlowTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # A second Farm, of another Farmer: 50 kg of squash at ₱30/kg.
        address = Address.objects.create(
            street_address="Second farm road", gps_coordinates="15.0300, 120.6900"
        )
        farm = Farm.objects.create(user=cls.other_farmer, address=address)
        cls.other_crop = Crop.objects.create(
            farm=farm,
            crop_type=CropType.objects.create(crop_name="V3 squash"),
            available_stock_kg=Decimal("50"),
        )
        cls.other_listing = MarketplaceListing.objects.create(
            crop=cls.other_crop,
            calendar=CropCalendar.objects.create(
                crop=cls.other_crop, pickup_address=address
            ),
            listing_title="Squash",
            listing_price_per_kg=Decimal("30.00"),
            is_active=1,
        )

    def item(self, listing=None, quantity="10.00", price="35.00", **extra):
        return {
            "listing_id": (listing or self.listing).pk,
            "quantity_kg": quantity,
            "agreed_price_per_kg": price,
            "idempotency_key": str(uuid.uuid4()),
            **extra,
        }

    def batch(self, items):
        return self.buyer_api.post(URL, {"items": items}, format="json")

    def test_one_order_per_item_each_with_its_own_farmer(self):
        items = [self.item(), self.item(self.other_listing, "20.00", "30.00")]
        response = self.batch(items)

        self.assertEqual(response.status_code, 201, response.data)
        orders = response.data["orders"]
        self.assertEqual([order["status"] for order in orders], ["proposed"] * 2)
        self.assertEqual(
            [order["farmer_id"] for order in orders],
            [self.farmer.pk, self.other_farmer.pk],
        )
        self.assertEqual(
            [order["listing_id"] for order in orders],
            [self.listing.pk, self.other_listing.pk],
        )
        # ₱350 + ₱600 of produce, each with the 30 km Delivery Fee.
        fees = sum(order["delivery_fee"] for order in orders)
        self.assertEqual(response.data["total"], Decimal("950.00") + fees)
        for farmer in (self.farmer, self.other_farmer):
            self.assertTrue(
                Notification.objects.filter(user=farmer, kind="order.proposed").exists()
            )

    def test_one_refused_item_keeps_nothing_and_says_which(self):
        orders_before = OrderTerms.objects.count()
        good, too_much = self.item(), self.item(self.other_listing, "60.00", "30.00")
        response = self.batch([good, too_much])

        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(
            response.data["items"],
            [{}, {"quantity_kg": ["The Listing does not have that much stock."]}],
        )
        self.assertIn("No Order was proposed", response.data["detail"])
        self.assertEqual(OrderTerms.objects.count(), orders_before)
        self.assertFalse(
            Notification.objects.filter(
                user=self.farmer, kind="order.proposed"
            ).exists(),
            "the Farmer of the good item is not told about an Order that isn't",
        )
        # Its key was not used up: the good item alone goes through.
        response = self.batch([good])
        self.assertEqual(response.status_code, 201, response.data)

    def test_sending_the_same_items_again_returns_the_same_orders(self):
        items = [self.item(), self.item(self.other_listing, "20.00", "30.00")]
        first = self.batch(items)
        self.assertEqual(first.status_code, 201, first.data)
        orders_before = OrderTerms.objects.count()

        again = self.batch(items)

        self.assertEqual(again.status_code, 200, again.data)
        ids = [order["order_id"] for order in again.data["orders"]]
        self.assertEqual(ids, [order["order_id"] for order in first.data["orders"]])
        self.assertEqual(OrderTerms.objects.count(), orders_before)

    def test_a_reused_key_with_other_terms_is_refused(self):
        item = self.item()
        self.assertEqual(self.batch([item]).status_code, 201)
        response = self.batch([{**item, "quantity_kg": "11.00"}])

        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(
            response.data["items"],
            [
                {
                    "detail": "This request key was already used for a "
                    "different order.",
                    # Beside the words since mobile-app-asks ticket 04.
                    "code": "request_key_reused",
                }
            ],
        )

    def test_each_item_needs_its_own_key(self):
        item = self.item()
        response = self.batch([item, {**item, "listing_id": self.other_listing.pk}])

        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(
            response.data["items"], ["Give each item its own idempotency_key."]
        )

    def test_item_fields_are_checked_in_place(self):
        response = self.batch([self.item(), self.item(quantity="0")])

        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data["items"][0], {})
        self.assertIn("quantity_kg", response.data["items"][1])

    def test_a_batch_has_one_to_twenty_items(self):
        self.assertEqual(self.batch([]).status_code, 400)
        response = self.batch([self.item(quantity="1.00") for _ in range(21)])
        self.assertEqual(response.status_code, 400)
        self.assertIn("items", response.data)

    def unpaid_earlier_order(self, **fields):
        now = timezone.now()
        order = Order.objects.create(
            buyer=self.buyer, total_payment=0, created_at=now, updated_at=now
        )
        OrderTerms.objects.create(
            order=order,
            listing=self.listing,
            crop=self.crop,
            farmer=self.farmer,
            quantity_kg=Decimal("1"),
            agreed_price_per_kg=Decimal("40"),
            **fields,
        )

    def test_an_overdue_payment_blocks_the_whole_batch(self):
        now = timezone.now()
        self.unpaid_earlier_order(
            status=OrderTerms.Status.ARRIVED,
            payment_requested_at=now,
            payment_overdue_at=now,
        )
        orders_before = OrderTerms.objects.count()
        response = self.batch([self.item(), self.item(self.other_listing)])

        self.assertEqual(response.status_code, 409, response.data)
        self.assertIn("overdue", response.data["detail"])
        self.assertEqual(len(response.data["items"]), 2)
        self.assertEqual(OrderTerms.objects.count(), orders_before)

    def test_an_unpaid_block_stops_the_whole_batch(self):
        self.unpaid_earlier_order(status=OrderTerms.Status.UNPAID)
        response = self.batch([self.item(), self.item(self.other_listing)])

        self.assertEqual(response.status_code, 409, response.data)
        self.assertIn("closed as Unpaid", response.data["detail"])

    def test_road_distance_down_stays_503_and_a_pickup_item_still_waits(self):
        from shared.routing import RoutingUnavailable

        self.road_distance.side_effect = RoutingUnavailable(
            "Road distance is unavailable right now."
        )
        pickup = self.item(delivery_choice="buyer_pickup")
        response = self.batch([self.item(self.other_listing), pickup])

        self.assertEqual(response.status_code, 503, response.data)
        delivered, collected = response.data["items"]
        self.assertIn("Road distance is unavailable", delivered["delivery_choice"][0])
        self.assertEqual(collected, {})

    def test_only_buyers_propose(self):
        response = self.farmer_api.post(URL, {"items": [self.item()]}, format="json")
        self.assertIn(response.status_code, (401, 403))
