"""Capstone ticket 10: Movers see Consolidation Groups of Open Deliveries and
choose a whole group at once, all or nothing; the Buyer sees how many other
Orders theirs is consolidated with."""

import os
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.contrib.auth.hashers import make_password
from django.utils import timezone

from businesses.models import BulkBuyer
from businesses.test_orders_v3 import PASSWORD, OrderFlowTestBase
from farmers.models import CropType
from movers.models import Delivery, Mover
from shared.models import Address, Notification, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
GROUPS = "/api/movers/open-deliveries/groups/"
CHOOSE = "/api/movers/open-deliveries/groups/choose/"


class ConsolidationTestBase(OrderFlowTestBase):
    """The Farm is in Capas, Tarlac; the Buyer's Business in San Fernando,
    Pampanga. Two Movers."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Address.objects.filter(pk=cls.farm_address.pk).update(
            barangay="Cristo Rey", municipality_city="Capas", province="Tarlac"
        )
        Address.objects.filter(businesses__user=cls.buyer).update(
            barangay="Dolores", municipality_city="San Fernando", province="Pampanga"
        )
        role = resolve_enum_order_id("role", "Mover_Manager")

        def mover(username, name):
            user = User.objects.create(
                username=username,
                password_hash=make_password(PASSWORD),
                role=role,
                is_verified=1,
            )
            return Mover.objects.create(user=user, mover_name=name)

        cls.haul = mover("group_haul", "Haul Co")
        cls.rival = mover("group_rival", "Rival Co")

    def setUp(self):
        super().setUp()
        self.haul_api = self.login("movers", self.haul.user)
        self.rival_api = self.login("movers", self.rival.user)

    def order(self, kg="10.00", days=1, client=None):
        order_id = self.propose(quantity=kg, client=client).data["order_id"]
        self.assertEqual(self.accept(order_id, days=days).status_code, 200)
        return order_id

    def groups(self, api=None):
        response = (api or self.haul_api).get(GROUPS)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def choose_group(self, order_ids, api=None):
        return (api or self.haul_api).post(
            CHOOSE, {"order_ids": order_ids}, format="json"
        )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ConsolidationGroupListTests(ConsolidationTestBase):
    def test_open_deliveries_to_one_town_within_three_days_are_one_group(self):
        first = self.order(kg="10.00", days=1)
        second = self.order(kg="25.00", days=3)
        [group] = self.groups()
        self.assertEqual(group["order_ids"], [first, second])
        self.assertEqual(
            [item["order_id"] for item in group["deliveries"]], [first, second]
        )
        self.assertEqual(group["total_kg"], Decimal("35.00"))
        fees = sum(item["delivery_fee"] for item in group["deliveries"])
        self.assertEqual(group["total_delivery_fee"], fees)
        today = timezone.localdate()
        self.assertEqual(group["pickup_from"], today + timedelta(days=1))
        self.assertEqual(group["pickup_to"], today + timedelta(days=3))
        self.assertEqual(group["window_days"], 3)
        self.assertEqual(
            group["pickup_areas"],
            [{"municipality_city": "Capas", "province": "Tarlac"}],
        )
        self.assertEqual(
            group["dropoff_area"],
            {"municipality_city": "San Fernando", "province": "Pampanga"},
        )
        # Areas only, as for single Open Deliveries, until a Mover chooses.
        self.assertNotIn("pickup_address", group["deliveries"][0])

    def test_each_delivery_of_a_group_carries_the_movers_available_actions(self):
        # Architecture ticket 01: every Order projection carries them.
        self.order(days=1)
        self.order(days=2)
        [group] = self.groups()
        for item in group["deliveries"]:
            self.assertEqual(
                [(action["action"], action["available"]) for action in item["actions"]],
                [("choose", True)],
            )

    def test_the_crop_types_shelf_life_narrows_the_window(self):
        CropType.objects.filter(pk=self.crop.crop_type_id).update(
            base_shelf_life_days=1
        )
        self.order(days=1)
        self.order(days=2)
        self.assertEqual(self.groups(), [])
        same_day = self.order(days=2)
        [group] = self.groups()
        self.assertEqual(group["window_days"], 1)
        self.assertEqual(len(group["order_ids"]), 2)
        self.assertIn(same_day, group["order_ids"])

    def test_a_chosen_delivery_leaves_its_group(self):
        first = self.order(days=1)
        self.order(days=2)
        chosen = self.haul_api.post(f"/api/movers/open-deliveries/{first}/choose/")
        self.assertEqual(chosen.status_code, 201)
        self.assertEqual(self.groups(), [])

    def test_only_movers_see_groups(self):
        self.assertEqual(self.buyer_api.get(GROUPS).status_code, 401)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ChooseGroupTests(ConsolidationTestBase):
    def test_a_mover_chooses_a_whole_group_in_one_go(self):
        first = self.order(days=1)
        second = self.order(days=2)
        pickup_dates = {
            order_id: self.terms(order_id).pickup_date for order_id in (first, second)
        }
        response = self.choose_group([second, first])
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            [item["order_id"] for item in response.data["deliveries"]], [first, second]
        )
        self.assertEqual(
            response.data["deliveries"][0]["pickup_address"]["street_address"],
            "Farm road",
        )
        mine = Delivery.objects.active().filter(mover=self.haul)
        self.assertEqual(
            sorted(mine.values_list("order_id", flat=True)), [first, second]
        )
        self.assertEqual(self.groups(), [])
        self.assertEqual(self.haul_api.get("/api/movers/open-deliveries/").data, [])
        # Pickup Dates are unchanged, and each Order's parties are told.
        for order_id, pickup_date in pickup_dates.items():
            self.assertEqual(self.terms(order_id).pickup_date, pickup_date)
        told = Notification.objects.filter(kind="delivery.chosen", user=self.buyer)
        self.assertEqual(
            sorted(note.data["order_id"] for note in told), [first, second]
        )

    def test_when_another_mover_chose_one_first_nothing_is_chosen(self):
        first = self.order(days=1)
        second = self.order(days=2)
        third = self.order(days=2)
        self.rival_api.post(f"/api/movers/open-deliveries/{second}/choose/")
        response = self.choose_group([first, second, third])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["unavailable_order_ids"], [second])
        self.assertIn(f"#{second}", response.data["detail"])
        self.assertFalse(Delivery.objects.filter(mover=self.haul).exists())
        [group] = self.groups()
        self.assertEqual(group["order_ids"], [first, third])

    def test_deliveries_that_do_not_make_one_group_are_refused(self):
        first = self.order(days=1)
        far_off = self.order(days=6)
        response = self.choose_group([first, far_off])
        self.assertEqual(response.status_code, 400)
        self.assertIn("order_ids", response.data)
        self.assertFalse(Delivery.objects.exists())

    def test_the_order_ids_are_checked(self):
        first = self.order(days=1)
        for body in (
            {},
            {"order_ids": [first]},
            {"order_ids": [first, first]},
            {"order_ids": "x"},
        ):
            with self.subTest(body):
                response = self.haul_api.post(CHOOSE, body, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("order_ids", response.data)

    def test_an_order_that_is_not_open_is_named(self):
        first = self.order(days=1)
        proposed = self.propose().data["order_id"]
        response = self.choose_group([first, proposed, 999999])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["unavailable_order_ids"], [proposed, 999999])
        self.assertFalse(Delivery.objects.exists())

    def terms(self, order_id):
        from businesses.models import OrderTerms

        return OrderTerms.objects.get(order_id=order_id)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class BuyerSeesConsolidationTests(ConsolidationTestBase):
    """The Buyer sees how many other Orders theirs goes with: a count, never
    whose."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        BulkBuyer.objects.create(
            user=cls.other_buyer,
            business_name="Other Buyer",
            address=Address.objects.create(
                street_address="Plaza",
                municipality_city="San Fernando",
                province="Pampanga",
                gps_coordinates="15.0286, 120.6898",
            ),
        )

    def consolidated_with(self, order_id):
        response = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["consolidated_with"]

    def test_orders_to_one_town_from_two_businesses_are_consolidated(self):
        other_api = self.login("businesses", self.other_buyer)
        mine = self.order(days=1)
        theirs = self.order(days=2, client=other_api)
        [group] = self.groups()
        self.assertEqual(group["order_ids"], [mine, theirs])
        self.assertEqual(self.consolidated_with(mine), 1)
        listed = self.buyer_api.get("/api/businesses/v3/orders/").data
        self.assertEqual([item["consolidated_with"] for item in listed], [1])
        self.assertNotIn("Other Buyer", str(listed))

    def test_an_order_in_no_group_or_not_carried_by_a_mover_shows_none(self):
        alone = self.order(days=1)
        pickup = self.propose(delivery_choice="buyer_pickup").data["order_id"]
        proposed = self.propose().data["order_id"]
        for order_id in (alone, pickup, proposed):
            with self.subTest(order_id=order_id):
                self.assertEqual(self.consolidated_with(order_id), 0)

    def test_a_group_chosen_together_stays_consolidated(self):
        first = self.order(days=1)
        second = self.order(days=2)
        third = self.order(days=3)
        self.assertEqual(self.choose_group([first, second, third]).status_code, 201)
        self.assertEqual(self.consolidated_with(first), 2)
        # A Delivery given back leaves the others consolidated with one less.
        released = self.haul_api.post(f"/api/movers/v3/deliveries/{third}/release/")
        self.assertEqual(released.status_code, 200, released.data)
        self.assertEqual(self.consolidated_with(first), 1)
        # Chosen one by one, Deliveries are not consolidated.
        fourth = self.order(days=1)
        fifth = self.order(days=1)
        for order_id in (fourth, fifth):
            self.rival_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(self.consolidated_with(fourth), 0)
