"""Ticket 20: Movers see v3 Orders that need a Mover and choose them. Since
ticket 40 an Order is open as soon as it is Accepted; the Buyer pays on
arrival."""

import os
from unittest import skipUnless

from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.utils import timezone

from businesses.test_orders_v3 import PASSWORD, OrderFlowTestBase
from farmers.models import MarketplaceListing
from movers.models import Delivery, Mover
from shared.models import Notification, Order, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class OpenDeliveryTests(OrderFlowTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        role = resolve_enum_order_id("role", "Mover_Manager")

        def mover(username, name):
            user = User.objects.create(
                username=username,
                password_hash=make_password(PASSWORD),
                role=role,
                is_verified=1,
            )
            return Mover.objects.create(user=user, mover_name=name)

        cls.haul = mover("open_haul", "Haul Co")
        cls.rival = mover("open_rival", "Rival Co")

    def setUp(self):
        super().setUp()
        self.haul_api = self.login("movers", self.haul.user)
        self.rival_api = self.login("movers", self.rival.user)

    def order(self, accepted=True, **propose):
        order_id = self.propose(**propose).data["order_id"]
        if accepted:
            self.assertEqual(self.accept(order_id).status_code, 200)
        return order_id

    def listed(self, api):
        return [
            item["order_id"] for item in api.get("/api/movers/open-deliveries/").data
        ]

    def choose(self, api, order_id):
        return api.post(f"/api/movers/open-deliveries/{order_id}/choose/")

    def test_only_accepted_orders_needing_a_mover_are_open(self):
        open_one = self.order()
        proposed = self.order(accepted=False)
        pickup = self.order(delivery_choice="buyer_pickup")
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(
            farmer_delivers=True
        )
        farmer_carries = self.order()
        listed = self.listed(self.haul_api)
        self.assertIn(open_one, listed)
        for order_id in (proposed, pickup, farmer_carries):
            self.assertNotIn(order_id, listed)
        item = self.haul_api.get("/api/movers/open-deliveries/").data[0]
        self.assertEqual(item["weight_kg"], self.propose_quantity())
        self.assertEqual(item["delivery_fee"], self.terms(open_one).delivery_fee)
        self.assertIsNotNone(item["pickup_date"])
        # Only the area is shown before choosing.
        self.assertEqual(
            set(item["pickup_area"]), {"barangay", "municipality_city", "province"}
        )
        self.assertNotIn("pickup_address", item)

    def test_open_and_chosen_deliveries_credit_openstreetmap(self):
        order_id = self.order()
        item = self.haul_api.get("/api/movers/open-deliveries/").data[0]
        self.assertIsNotNone(item["distance_km"])
        self.assertEqual(item["route_attribution"], "© OpenStreetMap contributors")
        self.choose(self.haul_api, order_id)
        chosen = self.haul_api.get("/api/movers/v3/deliveries/").data[0]
        self.assertEqual(chosen["route_attribution"], "© OpenStreetMap contributors")

    def propose_quantity(self):
        from decimal import Decimal

        return Decimal("10.00")

    def terms(self, order_id):
        from businesses.models import OrderTerms

        return OrderTerms.objects.get(order_id=order_id)

    def test_one_mover_wins_and_the_delivery_leaves_other_lists(self):
        order_id = self.order()
        won = self.choose(self.haul_api, order_id)
        self.assertEqual(won.status_code, 201, won.data)
        self.assertEqual(won.data["status"], "accepted")
        self.assertIsNotNone(won.data["chosen_at"])
        self.assertNotIn("claimed_at", won.data)
        self.assertEqual(won.data["pickup_address"]["street_address"], "Farm road")
        self.assertEqual(won.data["dropoff_address"]["street_address"], "Market")
        lost = self.choose(self.rival_api, order_id)
        self.assertEqual(lost.status_code, 409)
        self.assertEqual(
            lost.data["detail"], "Another Mover has already chosen this Delivery."
        )
        self.assertNotIn(order_id, self.listed(self.rival_api))
        self.assertNotIn(order_id, self.listed(self.haul_api))
        chosen = self.haul_api.get("/api/movers/v3/deliveries/").data
        self.assertEqual([item["order_id"] for item in chosen], [order_id])
        self.assertEqual(self.rival_api.get("/api/movers/v3/deliveries/").data, [])

    def test_buyer_and_farmer_are_told_who_carries_the_order(self):
        order_id = self.order()
        self.choose(self.haul_api, order_id)
        for user in (self.buyer, self.farmer):
            note = Notification.objects.get(user=user, kind="delivery.chosen")
            self.assertIn("Haul Co", note.title)
            self.assertEqual(note.data["order_id"], order_id)

    def test_only_open_deliveries_can_be_chosen(self):
        proposed = self.order(accepted=False)
        self.assertEqual(self.choose(self.haul_api, proposed).status_code, 404)
        pickup = self.order(delivery_choice="buyer_pickup")
        self.assertEqual(self.choose(self.haul_api, pickup).status_code, 404)
        self.assertEqual(self.choose(self.haul_api, 999999).status_code, 404)
        # Buyers and Farmers can't use the Mover routes.
        self.assertEqual(
            self.buyer_api.get("/api/movers/open-deliveries/").status_code, 401
        )

    def test_a_deleted_order_cant_be_chosen(self):
        """Staff deleting an Order takes it off the Open Delivery list; choosing
        it by its id (an old screen, a direct call) is refused the same way."""
        order_id = self.order()
        Order.objects.filter(pk=order_id).update(deleted_at=timezone.now())
        self.assertNotIn(order_id, self.listed(self.haul_api))
        self.assertEqual(self.choose(self.haul_api, order_id).status_code, 404)
        self.assertFalse(Delivery.objects.filter(order_id=order_id).exists())

    def test_the_database_allows_one_active_delivery_per_order(self):
        order_id = self.order()
        Delivery.objects.create(order_id=order_id, mover=self.haul)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Delivery.objects.create(order_id=order_id, mover=self.rival)
