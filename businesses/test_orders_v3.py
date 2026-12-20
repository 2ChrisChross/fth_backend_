"""v3 Order flow (ticket 09): propose at an Agreed Price; the Farmer accepts or
declines; the Buyer can withdraw before paying."""

import json
import os
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from businesses.delivery_fees import RoadRoute
from businesses.models import BulkBuyer, OrderStatusChange, OrderTerms, RateCardBand
from farmers.models import Crop, CropCalendar, CropType, Farm, MarketplaceListing
from shared.models import Address, Notification, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "TestPassword!482"


def give_business(user, name="Second Buyer", gps="14.6042, 120.9822"):
    """A Business with a map pin, which a Delivery Fee needs (capstone
    ticket 48), for a Buyer account a test proposes Deliveries with."""
    return BulkBuyer.objects.create(
        user=user,
        business_name=name,
        address=Address.objects.create(street_address="Market", gps_coordinates=gps),
    )


class OrderFlowTestBase(TestCase):
    """A verified Farmer with one active Listing (100 kg at ₱40/kg) and a
    verified Buyer. Shared by the v3 Order tests."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        role = {
            name: resolve_enum_order_id("role", name)
            for name in ("Farmer", "Bulk_Buyer")
        }

        def account(username, role_name):
            return User.objects.create(
                username=username,
                password_hash=make_password(PASSWORD),
                role=role[role_name],
                is_verified=1,
            )

        cls.farmer = account("v3_farmer", "Farmer")
        cls.other_farmer = account("v3_other_farmer", "Farmer")
        cls.buyer = account("v3_buyer", "Bulk_Buyer")
        cls.other_buyer = account("v3_other_buyer", "Bulk_Buyer")
        cls.farm_address = Address.objects.create(
            street_address="Farm road", gps_coordinates="15.1450, 120.5887"
        )
        BulkBuyer.objects.create(
            user=cls.buyer,
            business_name="V3 Buyer",
            address=Address.objects.create(
                street_address="Market", gps_coordinates="14.5995, 120.9842"
            ),
        )
        farm = Farm.objects.create(user=cls.farmer, address=cls.farm_address)
        crop_type = CropType.objects.create(crop_name="V3 tomato")
        cls.crop = Crop.objects.create(
            farm=farm, crop_type=crop_type, available_stock_kg=Decimal("100")
        )
        cls.calendar = CropCalendar.objects.create(
            crop=cls.crop, pickup_address=cls.farm_address
        )
        cls.listing = MarketplaceListing.objects.create(
            crop=cls.crop,
            calendar=cls.calendar,
            listing_title="Tomatoes",
            listing_price_per_kg=Decimal("40.00"),
            is_active=1,
        )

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
        self.buyer_api = self.login("businesses", self.buyer)
        self.farmer_api = self.login("farmers", self.farmer)
        # Road distance comes from OpenRouteService; tests use a fixed 30 km
        # and 45 minutes (businesses/test_eta.py fakes the router itself).
        router = patch(
            "businesses.delivery_fees.road_route",
            return_value=RoadRoute(Decimal("30.00"), 45),
        )
        self.road_distance = router.start()
        self.addCleanup(router.stop)

    def propose(self, quantity="10.00", price="35.00", client=None, key=None, **extra):
        payload = {
            "listing_id": self.listing.pk,
            "quantity_kg": quantity,
            "agreed_price_per_kg": price,
            "idempotency_key": str(key or uuid.uuid4()),
            **extra,
        }
        return (client or self.buyer_api).post(
            "/api/businesses/v3/orders/", payload, format="json"
        )

    def accept(self, order_id, days=3, client=None):
        pickup = (timezone.localdate() + timedelta(days=days)).isoformat()
        return (client or self.farmer_api).post(
            f"/api/farmers/v3/orders/{order_id}/accept/",
            {"pickup_date": pickup},
            format="json",
        )

    def stock(self):
        self.crop.refresh_from_db()
        return self.crop.available_stock_kg


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ProposedOrderTests(OrderFlowTestBase):
    def test_proposal_holds_no_stock_and_tells_the_farmer(self):
        response = self.propose(quantity="10.00", price="35.00")
        self.assertEqual(response.status_code, 201, response.data)
        data = response.data
        self.assertEqual(data["status"], "proposed")
        self.assertEqual(data["agreed_price_per_kg"], Decimal("35.00"))
        self.assertEqual(data["listing_price_per_kg"], Decimal("40.00"))
        self.assertEqual(data["produce_total"], Decimal("350.00"))
        self.assertEqual(self.stock(), Decimal("100"))
        self.assertEqual([h["status"] for h in data["history"]], ["proposed"])
        self.assertTrue(
            Notification.objects.filter(
                user=self.farmer, kind="order.proposed"
            ).exists()
        )

    def test_retry_with_the_same_key_returns_the_same_order(self):
        key = uuid.uuid4()
        first = self.propose(key=key)
        again = self.propose(key=key)
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.data["order_id"], first.data["order_id"])
        # A retry still gets the Order after the Listing has closed.
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(is_active=0)
        self.assertEqual(self.propose(key=key).status_code, 200)
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(is_active=1)
        changed = self.propose(key=key, quantity="11.00")
        self.assertEqual(changed.status_code, 409)

    def test_proposal_is_validated(self):
        self.assertEqual(self.propose(quantity="500.00").status_code, 400)
        self.assertEqual(self.propose(price="-1").status_code, 400)
        self.listing.is_active = 0
        self.listing.save(update_fields=["is_active"])
        self.assertEqual(self.propose().status_code, 400)

    def test_farmer_accepts_with_a_pickup_date_and_stock_is_held(self):
        order_id = self.propose(quantity="10.00").data["order_id"]
        other = self.login("farmers", self.other_farmer)
        self.assertEqual(self.accept(order_id, client=other).status_code, 404)
        past = self.farmer_api.post(
            f"/api/farmers/v3/orders/{order_id}/accept/",
            {"pickup_date": "2020-01-01"},
            format="json",
        )
        self.assertEqual(past.status_code, 400)
        response = self.accept(order_id, days=3)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "accepted")
        self.assertEqual(
            response.data["pickup_date"], timezone.localdate() + timedelta(days=3)
        )
        self.assertEqual(self.stock(), Decimal("90"))
        self.assertEqual(self.accept(order_id).status_code, 409)
        self.assertTrue(
            Notification.objects.filter(user=self.buyer, kind="order.accepted").exists()
        )
        history = list(
            OrderStatusChange.objects.filter(order_id=order_id).values_list(
                "status", "changed_by_role"
            )
        )
        self.assertEqual(history, [("proposed", "buyer"), ("accepted", "farmer")])

    def test_accepting_fails_when_the_stock_is_gone(self):
        first = self.propose(quantity="80.00").data["order_id"]
        second = self.propose(quantity="30.00").data["order_id"]
        self.assertEqual(self.accept(first).status_code, 200)
        response = self.accept(second)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.stock(), Decimal("20"))
        self.assertEqual(
            OrderTerms.objects.get(order_id=second).status, OrderTerms.Status.PROPOSED
        )

    def test_farmer_declines_with_a_reason(self):
        order_id = self.propose().data["order_id"]
        response = self.farmer_api.post(
            f"/api/farmers/v3/orders/{order_id}/decline/",
            {"reason": "Price too low"},
            format="json",
        )
        self.assertEqual(response.data["status"], "declined")
        self.assertEqual(response.data["decline_reason"], "Price too low")
        self.assertEqual(self.accept(order_id).status_code, 409)
        notice = Notification.objects.get(user=self.buyer, kind="order.declined")
        self.assertIn("Price too low", notice.body)

    def test_declining_someone_elses_or_an_accepted_order_is_refused(self):
        order_id = self.propose().data["order_id"]
        other_farmer = self.login("farmers", self.other_farmer)
        url = f"/api/farmers/v3/orders/{order_id}/decline/"
        self.assertEqual(other_farmer.post(url, {}, format="json").status_code, 404)
        self.assertEqual(self.accept(order_id).status_code, 200)
        response = self.farmer_api.post(url, {"reason": "Late"}, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data["detail"], "Only a proposed Order can be declined."
        )
        self.assertEqual(
            OrderTerms.objects.get(order_id=order_id).status, OrderTerms.Status.ACCEPTED
        )

    def test_nobody_else_can_open_an_order(self):
        order_id = self.propose().data["order_id"]
        other_buyer = self.login("businesses", self.other_buyer)
        other_farmer = self.login("farmers", self.other_farmer)
        buyer_url = f"/api/businesses/v3/orders/{order_id}/"
        farmer_url = f"/api/farmers/v3/orders/{order_id}/"
        self.assertEqual(self.buyer_api.get(buyer_url).status_code, 200)
        self.assertEqual(self.farmer_api.get(farmer_url).status_code, 200)
        self.assertEqual(other_buyer.get(buyer_url).status_code, 404)
        self.assertEqual(other_farmer.get(farmer_url).status_code, 404)

    def test_withdrawing_an_accepted_order_releases_its_stock(self):
        order_id = self.propose(quantity="25.00").data["order_id"]
        self.accept(order_id)
        self.assertEqual(self.stock(), Decimal("75"))
        other = self.login("businesses", self.other_buyer)
        url = f"/api/businesses/v3/orders/{order_id}/withdraw/"
        self.assertEqual(other.post(url).status_code, 404)
        response = self.buyer_api.post(url)
        self.assertEqual(response.data["status"], "withdrawn")
        self.assertEqual(self.stock(), Decimal("100"))
        self.assertEqual(self.buyer_api.post(url).status_code, 409)
        self.assertTrue(
            Notification.objects.filter(
                user=self.farmer, kind="order.withdrawn"
            ).exists()
        )

    def test_lists_are_scoped_to_each_party(self):
        order_id = self.propose().data["order_id"]
        other_buyer = self.login("businesses", self.other_buyer)
        other_farmer = self.login("farmers", self.other_farmer)
        self.assertEqual(
            [
                o["order_id"]
                for o in self.buyer_api.get("/api/businesses/v3/orders/").data
            ],
            [order_id],
        )
        self.assertEqual(other_buyer.get("/api/businesses/v3/orders/").data, [])
        self.assertEqual(
            [
                o["order_id"]
                for o in self.farmer_api.get("/api/farmers/v3/orders/").data
            ],
            [order_id],
        )
        self.assertEqual(other_farmer.get("/api/farmers/v3/orders/").data, [])
        self.assertEqual(
            self.farmer_api.get("/api/farmers/v3/orders/?status=accepted").data, []
        )

    def test_v3_orders_stay_out_of_the_v1_and_v2_lists(self):
        self.propose()
        self.assertEqual(self.buyer_api.get("/api/businesses/orders/").data, [])
        self.assertEqual(self.farmer_api.get("/api/farmers/orders/").data, [])


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class LapseTests(OrderFlowTestBase):
    """Ticket 10's lapse of Orders unpaid 24 hours after acceptance is gone:
    the Buyer pays on receipt (tickets 39-41, ADR 0005)."""

    def run_command(self):
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("process_order_deadlines", stdout=out)
        return out.getvalue()

    def test_an_accepted_order_owes_nothing_so_it_never_lapses_unpaid(self):
        order_id = self.propose(quantity="30.00").data["order_id"]
        self.assertEqual(self.accept(order_id).status_code, 200)
        OrderTerms.objects.filter(order_id=order_id).update(
            accepted_at=timezone.now() - timedelta(hours=30)
        )
        output = self.run_command()
        # The deadlines command has no unpaid lapse step any more (ticket 41).
        self.assertNotIn("unpaid", output)
        self.assertEqual(OrderTerms.objects.get(order_id=order_id).status, "accepted")
        self.assertEqual(self.stock(), Decimal("70"))
        self.assertFalse(Notification.objects.filter(kind="order.lapsed").exists())

    def test_order_statuses_are_the_glossarys(self):
        # Proposed, Accepted, Picked Up, Arrived, Completed, or ending
        # Declined, Withdrawn, Lapsed, Cancelled or Unpaid (ticket 43); there
        # is no Paid step.
        self.assertEqual(
            [label for _, label in OrderTerms.Status.choices],
            [
                "Proposed",
                "Accepted",
                "Picked Up",
                "Arrived",
                "Completed",
                "Declined",
                "Withdrawn",
                "Lapsed",
                "Cancelled",
                "Unpaid",
            ],
        )
        order_id = self.propose().data["order_id"]
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError), transaction.atomic():
            OrderTerms.objects.filter(order_id=order_id).update(status="paid")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class PreorderTests(OrderFlowTestBase):
    """Ticket 11: Preorders on an unharvested Crop, capped at 80% of the
    expected harvest, picked up within the harvesting window."""

    def setUp(self):
        super().setUp()
        today = timezone.localdate()
        self.harvest_start = today + timedelta(days=30)
        self.harvest_end = today + timedelta(days=40)
        self.future_crop = Crop.objects.create(
            farm=self.crop.farm, crop_type=self.crop.crop_type
        )
        calendar = CropCalendar.objects.create(
            crop=self.future_crop,
            pickup_address=self.farm_address,
            expected_quantity_kg=Decimal("100"),
            harvesting_start=self.harvest_start,
            harvesting_end=self.harvest_end,
        )
        self.preorder_listing = MarketplaceListing.objects.create(
            crop=self.future_crop,
            calendar=calendar,
            listing_title="Next month's tomatoes",
            listing_price_per_kg=Decimal("30.00"),
            is_active=1,
        )

    def propose_preorder(self, quantity):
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

    def accept_on(self, order_id, day):
        return self.farmer_api.post(
            f"/api/farmers/v3/orders/{order_id}/accept/",
            {"pickup_date": day.isoformat()},
            format="json",
        )

    def test_preorder_listings_are_only_in_the_v3_feed(self):
        v3 = {
            item["listing_id"]: item
            for item in self.buyer_api.get("/api/businesses/v3/listings/").data
        }
        self.assertTrue(v3[self.preorder_listing.pk]["is_preorder"])
        self.assertEqual(
            v3[self.preorder_listing.pk]["preorder_available_kg"], Decimal("80.00")
        )
        self.assertFalse(v3[self.listing.pk]["is_preorder"])
        v1 = [
            item["listing_id"]
            for item in self.buyer_api.get("/api/businesses/listings/").data
        ]
        self.assertNotIn(self.preorder_listing.pk, v1)

    def test_preorders_are_capped_at_80_percent_of_the_expected_harvest(self):
        self.assertEqual(self.propose_preorder("90.00").status_code, 400)
        first = self.propose_preorder("60.00")
        self.assertEqual(first.status_code, 201, first.data)
        self.assertTrue(first.data["is_preorder"])
        second = self.propose_preorder("15.00").data["order_id"]
        third = self.propose_preorder("15.00").data["order_id"]
        self.assertEqual(
            self.accept_on(first.data["order_id"], self.harvest_start).status_code,
            200,
        )
        self.assertEqual(self.accept_on(second, self.harvest_end).status_code, 200)
        # 60 + 15 accepted; another 15 would pass 80 kg.
        self.assertEqual(self.accept_on(third, self.harvest_end).status_code, 409)
        self.future_crop.refresh_from_db()
        self.assertIsNone(self.future_crop.available_stock_kg)
        self.assertFalse(OrderTerms.objects.get(order_id=second).stock_held)

    def test_preorder_pickup_must_fall_within_the_harvesting_window(self):
        order_id = self.propose_preorder("10.00").data["order_id"]
        too_early = self.accept_on(order_id, self.harvest_start - timedelta(days=1))
        self.assertEqual(too_early.status_code, 400)
        too_late = self.accept_on(order_id, self.harvest_end + timedelta(days=1))
        self.assertEqual(too_late.status_code, 400)
        self.assertEqual(self.accept_on(order_id, self.harvest_start).status_code, 200)

    def test_listing_without_stock_or_expected_harvest_is_not_orderable(self):
        calendar = self.preorder_listing.calendar
        calendar.expected_quantity_kg = None
        calendar.save(update_fields=["expected_quantity_kg"])
        self.assertEqual(self.propose_preorder("10.00").status_code, 400)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class WhoCarriesTheOrderTests(OrderFlowTestBase):
    """Ticket 12: Buyer Pickup, the Farmer delivers, or a Mover."""

    def set_farmer_delivers(self, value):
        response = self.farmer_api.patch(
            f"/api/farmers/listings/{self.listing.pk}/",
            {"farmer_delivers": value},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["farmer_delivers"], value)

    def feed_entry(self):
        feed = self.buyer_api.get("/api/businesses/v3/listings/").data
        return next(item for item in feed if item["listing_id"] == self.listing.pk)

    def test_the_three_cases(self):
        self.assertFalse(self.feed_entry()["farmer_delivers"])
        mover = self.propose(delivery_choice="delivery")
        self.assertEqual(mover.data["fulfilment"], "mover")
        pickup = self.propose(delivery_choice="buyer_pickup")
        self.assertEqual(pickup.data["fulfilment"], "buyer_pickup")
        self.set_farmer_delivers(True)
        self.assertTrue(self.feed_entry()["farmer_delivers"])
        farmer = self.propose()  # Delivery is the default choice
        self.assertEqual(farmer.data["fulfilment"], "farmer_delivers")
        still_pickup = self.propose(delivery_choice="buyer_pickup")
        self.assertEqual(still_pickup.data["fulfilment"], "buyer_pickup")
        self.assertEqual(self.propose(delivery_choice="drone").status_code, 400)

    def test_the_choice_is_fixed_when_proposed(self):
        order_id = self.propose().data["order_id"]
        self.set_farmer_delivers(True)
        self.assertEqual(self.accept(order_id).data["fulfilment"], "mover")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FarmNameOnOrdersTests(OrderFlowTestBase):
    """UI refresh ticket 04: the Buyer and the Farmer see which Farm each v3
    Order comes from."""

    def setUp(self):
        super().setUp()
        Farm.objects.filter(pk=self.crop.farm_id).update(farm_name="Dela Cruz Farm")

    def farm_names_seen(self, order_id):
        """The Farm name in the Buyer's and Farmer's list and detail."""
        seen = []
        for client, section in (
            (self.buyer_api, "businesses"),
            (self.farmer_api, "farmers"),
        ):
            listed = client.get(f"/api/{section}/v3/orders/").data
            seen += [o["farm_name"] for o in listed if o["order_id"] == order_id]
            detail = client.get(f"/api/{section}/v3/orders/{order_id}/")
            self.assertEqual(detail.status_code, 200, detail.data)
            seen.append(detail.data["farm_name"])
        return seen

    def test_a_delivered_order_names_its_farm(self):
        order_id = self.propose().data["order_id"]
        self.assertEqual(self.accept(order_id).status_code, 200)
        self.assertEqual(self.farm_names_seen(order_id), ["Dela Cruz Farm"] * 4)

    def test_a_buyer_pickup_names_its_farm(self):
        order_id = self.propose(delivery_choice="buyer_pickup").data["order_id"]
        self.assertEqual(self.farm_names_seen(order_id), ["Dela Cruz Farm"] * 4)

    def test_the_lists_load_farm_names_without_a_query_per_order(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def queries(client, url):
            """Queries reading Farms. (The Buyer's list still asks for each
            Order's Payment separately; that predates the Farm name.)"""
            with CaptureQueriesContext(connection) as captured:
                self.assertEqual(client.get(url).status_code, 200)
            return sum('"FARMS"' in q["sql"] for q in captured.captured_queries)

        lists = (
            (self.buyer_api, "/api/businesses/v3/orders/"),
            (self.farmer_api, "/api/farmers/v3/orders/"),
        )
        self.propose(delivery_choice="buyer_pickup")
        with_one = [queries(client, url) for client, url in lists]
        self.propose(delivery_choice="buyer_pickup")
        self.propose(delivery_choice="buyer_pickup")
        self.assertEqual([queries(client, url) for client, url in lists], with_one)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RateCardAndDeliveryFeeTests(OrderFlowTestBase):
    """Ticket 15: Delivery Fee = band base fee + per-km rate x road distance,
    quoted before proposing and fixed when the Farmer accepts."""

    def quote(self, **params):
        return self.buyer_api.get(
            f"/api/businesses/v3/listings/{self.listing.pk}/quote/", params
        )

    def test_the_rate_card_starts_with_the_adr_0004_rates(self):
        self.assertEqual(
            list(
                RateCardBand.objects.values_list(
                    "max_weight_kg", "base_fee", "per_km_rate"
                )
            ),
            [
                (Decimal("20.00"), Decimal("49.00"), Decimal("6.00")),
                (Decimal("300.00"), Decimal("115.00"), Decimal("20.00")),
                (Decimal("600.00"), Decimal("200.00"), Decimal("20.00")),
                (Decimal("1000.00"), Decimal("280.00"), Decimal("20.00")),
                (Decimal("5000.00"), Decimal("1600.00"), Decimal("36.00")),
            ],
        )

    def test_quote_shows_the_full_total_before_proposing(self):
        response = self.quote(quantity_kg="10")
        self.assertEqual(response.status_code, 200, response.data)
        # 10 kg -> the "up to 20 kg" band: 49 + 6 x 30 km = 229.
        self.assertEqual(response.data["delivery_fee"], Decimal("229.00"))
        self.assertEqual(response.data["produce_total"], Decimal("400.00"))
        self.assertEqual(response.data["total"], Decimal("629.00"))
        self.assertEqual(response.data["distance_km"], Decimal("30.00"))
        self.assertIn("OpenStreetMap", response.data["route_attribution"])
        heavier = self.quote(quantity_kg="50", agreed_price_per_kg="35")
        # 50 kg -> "up to 300 kg": 115 + 20 x 30 = 715.
        self.assertEqual(heavier.data["delivery_fee"], Decimal("715.00"))
        self.assertEqual(heavier.data["total"], Decimal("2465.00"))

    def test_buyer_pickup_has_no_delivery_fee(self):
        response = self.quote(quantity_kg="10", delivery_choice="buyer_pickup")
        self.assertEqual(response.data["delivery_fee"], Decimal("0.00"))
        self.assertIsNone(response.data["distance_km"])
        self.assertIsNone(response.data["route_attribution"])
        order = self.propose(delivery_choice="buyer_pickup").data
        self.assertEqual(order["delivery_fee"], Decimal("0.00"))
        self.road_distance.assert_not_called()

    def test_orders_above_the_largest_band_must_be_collected(self):
        response = self.quote(quantity_kg="6000")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["detail"],
            "Orders over 5,000 kg cannot be delivered; choose Buyer Pickup instead.",
        )

    def test_routing_failures_are_reported_not_guessed(self):
        from shared.routing import RoutingError, RoutingUnavailable

        self.road_distance.side_effect = RoutingUnavailable(
            "Road distance is unavailable right now."
        )
        self.assertEqual(self.quote(quantity_kg="10").status_code, 503)
        self.road_distance.side_effect = RoutingError("The address has no map pin.")
        self.assertEqual(self.quote(quantity_kg="10").status_code, 400)
        self.assertEqual(self.propose().status_code, 400)

    def test_fee_is_fixed_when_the_farmer_accepts(self):
        order = self.propose(quantity="10.00", price="35.00").data
        self.assertEqual(order["delivery_fee"], Decimal("229.00"))
        self.assertEqual(order["total"], Decimal("579.00"))
        band = RateCardBand.objects.get(max_weight_kg=20)
        band.base_fee = Decimal("60.00")
        band.save()
        accepted = self.accept(order["order_id"]).data
        # Re-priced from the Rate Card at acceptance, then fixed.
        self.assertEqual(accepted["delivery_fee"], Decimal("240.00"))
        band.base_fee = Decimal("999.00")
        band.save()
        detail = self.buyer_api.get(
            f"/api/businesses/v3/orders/{order['order_id']}/"
        ).data
        self.assertEqual(detail["delivery_fee"], Decimal("240.00"))
        self.assertEqual(detail["total"], Decimal("590.00"))
        from shared.models import Order

        self.assertEqual(
            Order.objects.get(pk=order["order_id"]).total_payment, Decimal("590.00")
        )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RateCardDashboardTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        from django.contrib.auth import get_user_model
        from django.test import Client

        self.staff = get_user_model().objects.create_superuser(
            username="rate_card_staff", password="LocalStaff!482"
        )
        self.client = Client()
        self.client.force_login(self.staff)
        self.url = "/dashboard/rate-card/"

    def form(self, **changes):
        data = {}
        for band in RateCardBand.objects.all():
            for field in ("max_weight_kg", "base_fee", "per_km_rate"):
                data[f"band_{band.pk}_{field}"] = str(getattr(band, field))
        data.update(changes)
        return data

    def test_staff_edit_add_and_delete_bands_with_an_audit_trail(self):
        from shared.models import AuditLog

        self.assertContains(self.client.get(self.url), "<h1>Rate Card</h1>")
        small = RateCardBand.objects.get(max_weight_kg=20)
        largest = RateCardBand.objects.get(max_weight_kg=5000)
        response = self.client.post(
            self.url,
            self.form(
                **{
                    f"band_{small.pk}_base_fee": "55",
                    f"delete_{largest.pk}": "on",
                    "new_max_weight_kg": "8000",
                    "new_base_fee": "2500",
                    "new_per_km_rate": "45",
                }
            ),
        )
        self.assertEqual(response.status_code, 302)
        small.refresh_from_db()
        self.assertEqual(small.base_fee, Decimal("55.00"))
        self.assertFalse(RateCardBand.objects.filter(pk=largest.pk).exists())
        self.assertTrue(RateCardBand.objects.filter(max_weight_kg=8000).exists())
        actions = set(
            AuditLog.objects.filter(target_table="RATE_CARD_BANDS").values_list(
                "action_type", flat=True
            )
        )
        self.assertEqual(
            actions,
            {
                "RATE_CARD_BAND_UPDATED",
                "RATE_CARD_BAND_DELETED",
                "RATE_CARD_BAND_CREATED",
            },
        )

    def test_staff_can_swap_two_band_weights(self):
        small = RateCardBand.objects.get(max_weight_kg=20)
        medium = RateCardBand.objects.get(max_weight_kg=300)
        self.client.post(
            self.url,
            self.form(
                **{
                    f"band_{small.pk}_max_weight_kg": "300",
                    f"band_{medium.pk}_max_weight_kg": "20",
                }
            ),
        )
        small.refresh_from_db()
        medium.refresh_from_db()
        self.assertEqual(small.max_weight_kg, Decimal("300.00"))
        self.assertEqual(medium.max_weight_kg, Decimal("20.00"))

    def test_values_round_half_up_to_the_centavo(self):
        small = RateCardBand.objects.get(max_weight_kg=20)
        self.client.post(
            self.url,
            self.form(
                **{
                    f"band_{small.pk}_base_fee": "49.125",
                    f"band_{small.pk}_per_km_rate": "7.005",
                }
            ),
        )
        small.refresh_from_db()
        self.assertEqual(small.base_fee, Decimal("49.13"))
        self.assertEqual(small.per_km_rate, Decimal("7.01"))

    def test_a_save_locks_the_bands_and_audits_what_it_replaced(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from shared.models import AuditLog

        small = RateCardBand.objects.get(max_weight_kg=20)
        stale_page = self.form()
        # Another Staff saves a new base fee after this page was opened.
        RateCardBand.objects.filter(pk=small.pk).update(base_fee=Decimal("60.00"))
        stale_page[f"band_{small.pk}_per_km_rate"] = "9"
        with CaptureQueriesContext(connection) as queries:
            self.client.post(self.url, stale_page)

        sql = [query["sql"] for query in queries.captured_queries]
        begin = next(i for i, q in enumerate(sql) if q.startswith("SAVEPOINT"))
        locked = [
            i
            for i, q in enumerate(sql)
            if 'FROM "RATE_CARD_BANDS"' in q and "FOR UPDATE" in q
        ]
        self.assertTrue(locked, "the bands are read with a row lock")
        self.assertGreater(locked[0], begin, "the lock is taken inside the save")
        unlocked = [
            q for q in sql if 'FROM "RATE_CARD_BANDS"' in q and "FOR UPDATE" not in q
        ]
        self.assertEqual(unlocked, [], "every read the save relies on is locked")

        entry = AuditLog.objects.get(
            action_type="RATE_CARD_BAND_UPDATED", target_id=small.pk
        )
        before, after = json.loads(entry.old_values), json.loads(entry.new_values)
        self.assertEqual(before["base_fee"], "60.00")
        self.assertEqual(before["per_km_rate"], "6.00")
        self.assertEqual(after["per_km_rate"], "9.00")

    def test_invalid_rate_cards_are_refused(self):
        small = RateCardBand.objects.get(max_weight_kg=20)
        for changes in (
            {f"band_{small.pk}_base_fee": "-5"},
            {f"band_{small.pk}_max_weight_kg": "300"},  # duplicate weight
            {f"band_{small.pk}_per_km_rate": "abc"},
            {f"band_{small.pk}_max_weight_kg": "2000000"},
        ):
            with self.subTest(changes=changes):
                self.client.post(self.url, self.form(**changes))
                small.refresh_from_db()
                self.assertEqual(small.base_fee, Decimal("49.00"))
                self.assertEqual(small.max_weight_kg, Decimal("20.00"))

    def test_staff_without_the_permission_cannot_open_it(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        from django.test import Client

        clerk = get_user_model().objects.create_user(
            username="rate_card_clerk", password="LocalStaff!482", is_staff=True
        )
        clerk.groups.add(Group.objects.create(name="No pricing"))
        client = Client()
        client.force_login(clerk)
        self.assertIn(client.get(self.url).status_code, (302, 403))
