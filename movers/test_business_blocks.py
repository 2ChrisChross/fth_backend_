"""A Block stops new business between a Mover and a Farmer or a Buyer
(business blocks ticket 02; GLOSSARY: Block).

While a Mover's Manager and an Order's Farmer or Buyer block each other,
either way, the Mover doesn't see that Open Delivery, isn't told of a
Ready Load that needs it and can't choose it, each answered as if it
weren't open; their Consolidation Groups are formed from only what they may
choose. In the older v1/v2 flow the Buyer can't name a Mover blocked with
them or with the Listing's Farmer. Deliveries already chosen carry on.
Over HTTP and ``announce_ready_loads``, through chat's block and unblock.
"""

import os
import uuid
from decimal import Decimal
from unittest import skipUnless

from django.db import connection
from django.test.utils import CaptureQueriesContext

from businesses.models import BulkBuyer
from businesses.test_business_blocks import BlockingMixin
from movers.models import Delivery, ReadyLoadNotice, WeightThreshold
from movers.ready_loads import announce_ready_loads
from movers.test_consolidation_groups import ConsolidationTestBase
from movers.test_trips_v3 import TripsV3TestBase
from shared.models import Address, Notification

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
OPEN = "/api/movers/open-deliveries/"
GROUPS = "/api/movers/open-deliveries/groups/"
COMPANIES = "/api/businesses/delivery-companies/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class MoverBlockTests(BlockingMixin, ConsolidationTestBase):
    """One Farmer, two Buyers whose Businesses are both in San Fernando, two
    Movers (Haul and Rival)."""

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

    def setUp(self):
        super().setUp()
        self.other_buyer_api = self.login("businesses", self.other_buyer)
        self.apis = {
            self.farmer.pk: (self.farmer_api, "farmers"),
            self.buyer.pk: (self.buyer_api, "businesses"),
            self.other_buyer.pk: (self.other_buyer_api, "businesses"),
            self.haul.user_id: (self.haul_api, "movers"),
            self.rival.user_id: (self.rival_api, "movers"),
        }

    def blocks(self, blocker, blocked):
        api, section = self.apis[blocker.pk]
        self.block(api, section, blocked)

    def unblocks(self, blocker, blocked):
        api, section = self.apis[blocker.pk]
        self.unblock(api, section, blocked)

    def directions(self, party):
        """(name, blocker, blocked) for the Mover Haul and ``party``."""
        haul = self.haul.user
        return (("party blocks Haul", party, haul), ("Haul blocks party", haul, party))

    def listed(self, api=None):
        response = (api or self.haul_api).get(OPEN)
        self.assertEqual(response.status_code, 200, response.data)
        return [item["order_id"] for item in response.data]

    def group_ids(self, api=None):
        return [group["order_ids"] for group in self.groups(api)]

    def choose(self, order_id, api=None):
        response = (api or self.haul_api).post(f"{OPEN}{order_id}/choose/")
        return response.status_code, response.json()

    # ---- Open Deliveries and choosing ----

    def test_a_blocked_open_delivery_is_left_out_and_cannot_be_chosen(self):
        mine = self.order(days=1)
        theirs = self.order(days=1, client=self.other_buyer_api)
        not_open = self.propose().data["order_id"]
        gone = self.choose(not_open)
        self.assertEqual(gone, (404, {"detail": "This is not an Open Delivery."}))
        for party, hidden in (
            (self.farmer, [mine, theirs]),
            (self.buyer, [mine]),
        ):
            for name, blocker, blocked in self.directions(party):
                with self.subTest(name, party=party.username):
                    self.blocks(blocker, blocked)
                    shown = [item for item in (mine, theirs) if item not in hidden]
                    self.assertEqual(self.listed(), shown)
                    # Another Mover is unaffected.
                    self.assertEqual(self.listed(self.rival_api), [mine, theirs])
                    for order_id in hidden:
                        self.assertEqual(self.choose(order_id), gone)
                    self.assertFalse(Delivery.objects.exists())
                    self.unblocks(blocker, blocked)
                    self.assertEqual(self.listed(), [mine, theirs])
        self.assertEqual(self.choose(mine)[0], 201)

    def test_when_both_blocked_both_must_unblock(self):
        order_id = self.order(days=1)
        self.blocks(self.farmer, self.haul.user)
        self.blocks(self.haul.user, self.farmer)
        self.unblocks(self.farmer, self.haul.user)
        self.assertEqual(self.listed(), [])
        self.unblocks(self.haul.user, self.farmer)
        self.assertEqual(self.listed(), [order_id])

    def test_a_block_with_someone_else_changes_nothing(self):
        order_id = self.order(days=1)
        # The other Buyer has no Order here; the Rival is not this Mover.
        self.blocks(self.other_buyer, self.haul.user)
        self.blocks(self.farmer, self.rival.user)
        self.assertEqual(self.listed(), [order_id])
        self.assertEqual(self.choose(order_id)[0], 201)

    # ---- Consolidation Groups ----

    def test_groups_reform_from_what_the_mover_may_choose(self):
        first = self.order(days=1)
        second = self.order(days=2)
        theirs = self.order(days=2, client=self.other_buyer_api)
        everything = [[first, second, theirs]]
        self.assertEqual(self.group_ids(), everything)
        for name, blocker, blocked in self.directions(self.other_buyer):
            with self.subTest(name):
                self.blocks(blocker, blocked)
                self.assertEqual(self.group_ids(), [[first, second]])
                [group] = self.groups()
                self.assertEqual(group["total_kg"], Decimal("20.00"))
                self.assertEqual(self.group_ids(self.rival_api), everything)
                self.unblocks(blocker, blocked)
                self.assertEqual(self.group_ids(), everything)
        self.blocks(self.farmer, self.haul.user)
        self.assertEqual(self.group_ids(), [])

    def test_choosing_a_group_with_a_hidden_order_names_it(self):
        first = self.order(days=1)
        second = self.order(days=2)
        theirs = self.order(days=2, client=self.other_buyer_api)
        self.blocks(self.haul.user, self.other_buyer)
        response = self.choose_group([first, second, theirs])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["unavailable_order_ids"], [theirs])
        self.assertIn(f"#{theirs}", response.data["detail"])
        self.assertFalse(Delivery.objects.exists())
        chosen = self.choose_group([first, second])
        self.assertEqual(chosen.status_code, 201, chosen.data)
        self.assertEqual(self.listed(self.rival_api), [theirs])

    def test_the_groups_queries_do_not_grow_with_deliveries(self):
        def count():
            self.groups()  # warm
            with CaptureQueriesContext(connection) as captured:
                self.groups()
            return len(captured.captured_queries)

        self.blocks(self.other_buyer, self.haul.user)
        self.order(days=1)
        self.order(days=2, client=self.other_buyer_api)
        few = count()
        for days in (1, 2, 3):
            self.order(days=days)
            self.order(days=days, client=self.other_buyer_api)
        self.assertEqual(count(), few)

    # ---- Ready Loads ----

    def accepted(self, **order):
        with self.captureOnCommitCallbacks(execute=True):
            return self.order(**order)

    def ready_notes(self, mover):
        notes = Notification.objects.filter(user=mover.user, kind="load.ready")
        return [note.data["order_ids"] for note in notes.order_by("pk")]

    def test_a_ready_load_is_announced_from_the_movers_own_groups(self):
        WeightThreshold.objects.create(province="Pampanga", threshold_kg="30.00")
        self.blocks(self.haul.user, self.other_buyer)
        first = self.accepted(kg="20.00", days=1)
        theirs = self.accepted(kg="20.00", days=2, client=self.other_buyer_api)
        # Rival hears of the two; Haul's group would need the hidden Order.
        self.assertEqual(self.ready_notes(self.rival), [[first, theirs]])
        self.assertEqual(self.ready_notes(self.haul), [])
        second = self.accepted(kg="20.00", days=2)
        self.assertEqual(self.ready_notes(self.haul), [[first, second]])
        self.assertEqual(
            # A group is in Pickup Date order, then Order number.
            self.ready_notes(self.rival),
            [[first, theirs], [first, theirs, second]],
        )
        self.assertEqual(
            sorted(
                ReadyLoadNotice.objects.filter(mover=self.haul).values_list(
                    "order_ids", flat=True
                )
            ),
            [f"{first},{second}"],
        )
        # Asked again, nobody hears of the same groups twice.
        self.assertEqual(announce_ready_loads(), 0)

    def test_a_load_that_is_ready_only_with_a_hidden_order_is_not_announced(self):
        WeightThreshold.objects.create(province="Pampanga", threshold_kg="50.00")
        self.blocks(self.farmer, self.haul.user)
        self.accepted(kg="20.00", days=1)
        self.accepted(kg="20.00", days=2)
        self.accepted(kg="20.00", days=2, client=self.other_buyer_api)
        self.assertEqual(self.ready_notes(self.haul), [])
        self.assertEqual(len(self.ready_notes(self.rival)), 1)
        # Unblocked, the next announcement tells Haul too.
        self.unblocks(self.farmer, self.haul.user)
        self.assertEqual(announce_ready_loads(), 1)
        self.assertEqual(len(self.ready_notes(self.haul)), 1)

    def test_announcing_costs_the_same_queries_however_many_deliveries(self):
        WeightThreshold.objects.create(province="Pampanga", threshold_kg="1.00")
        self.blocks(self.other_buyer, self.haul.user)

        def count():
            ReadyLoadNotice.objects.all().delete()
            with CaptureQueriesContext(connection) as captured:
                announce_ready_loads()
            return len(captured.captured_queries)

        self.order(days=1)
        self.order(days=2)
        self.order(days=2, client=self.other_buyer_api)
        few = count()
        for days in (1, 2, 3):
            self.order(days=days)
            self.order(days=days, client=self.other_buyer_api)
        self.assertEqual(count(), few)

    # ---- v1/v2: naming a delivery company ----

    def companies(self, api=None):
        response = (api or self.buyer_api).get(COMPANIES)
        self.assertEqual(response.status_code, 200, response.data)
        return [item["company_id"] for item in response.data]

    def name_company(self, company, version="v2/orders/"):
        body = {
            "listing_id": self.listing.pk,
            "quantity_kg": "1.00",
            "delivery_company_id": company.pk,
            "idempotency_key": str(uuid.uuid4()),
            "confirm_repeat": True,
        }
        response = self.buyer_api.post(
            f"/api/businesses/{version}", body, format="json"
        )
        return response.status_code, response.json()

    def test_a_buyer_cannot_name_a_mover_blocked_with_them_or_the_farmer(self):
        both = [self.haul.pk, self.rival.pk]
        self.assertEqual(self.companies(), both)
        refused = (400, {"delivery_company_id": ["Company is not available."]})
        for name, blocker, blocked in self.directions(self.buyer):
            with self.subTest(name):
                self.blocks(blocker, blocked)
                self.assertEqual(self.companies(), [self.rival.pk])
                self.assertEqual(self.companies(self.other_buyer_api), both)
                for version in ("orders/", "v2/orders/"):
                    self.assertEqual(self.name_company(self.haul, version), refused)
                self.unblocks(blocker, blocked)
        for name, blocker, blocked in self.directions(self.farmer):
            with self.subTest(name):
                self.blocks(blocker, blocked)
                # The list is the Buyer's: the Farmer's block shows when
                # naming the Mover for this Listing.
                self.assertEqual(self.companies(), both)
                self.assertEqual(self.name_company(self.haul), refused)
                self.unblocks(blocker, blocked)
        self.assertEqual(self.name_company(self.rival)[0], 201)
        self.assertEqual(self.name_company(self.haul)[0], 201)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ChosenBeforeTheBlockTests(BlockingMixin, TripsV3TestBase):
    def test_a_delivery_chosen_before_the_block_carries_on(self):
        order_id = self.chosen_order()
        self.block(self.farmer_api, "farmers", self.haul.user)
        self.block(self.buyer_api, "businesses", self.haul.user)
        chosen = self.haul_api.get("/api/movers/v3/deliveries/").data
        self.assertEqual([item["order_id"] for item in chosen], [order_id])
        self.assertEqual(self.plan([order_id]).status_code, 201)
        self.assertEqual(self.mover_step(order_id, "picked-up").status_code, 200)
        self.assertEqual(self.arrive(order_id).status_code, 200)
        self.assertEqual(self.status(order_id), "arrived")

    def test_a_released_delivery_is_hidden_again(self):
        order_id = self.chosen_order()
        self.block(self.farmer_api, "farmers", self.haul.user)
        released = self.haul_api.post(f"/api/movers/v3/deliveries/{order_id}/release/")
        self.assertEqual(released.status_code, 200, released.data)
        listed = self.haul_api.get(OPEN).data
        self.assertEqual(listed, [])
        rival = self.rival_api.get(OPEN).data
        self.assertEqual([item["order_id"] for item in rival], [order_id])
        again = self.haul_api.post(f"{OPEN}{order_id}/choose/")
        self.assertEqual(again.status_code, 404)
