"""Capstone ticket 12: a Farmer's accepted Order that a Mover carries shows
how many other Farms in the same town ship to the same drop-off area in one
window, and their total kg (counts only, never which Farms), and the Farmer
can say they are open to a shared pickup."""

import os
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.utils import timezone

from farmers.models import Crop, CropCalendar, Farm, MarketplaceListing
from movers.test_consolidation_groups import ConsolidationTestBase
from shared.models import Address, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


class PoolingTestBase(ConsolidationTestBase):
    """The Farm is in Capas, Tarlac; a neighbour's Farm is in Capas too.
    Shared by the Shared pickup tests (capstone tickets 12 and 28)."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        User.objects.filter(pk=cls.other_farmer.pk).update(
            first_name="Hidden", last_name="Neighbour"
        )
        address = Address.objects.create(
            street_address="Secret Lane 9",
            barangay="Aranguren",
            municipality_city="Capas",
            province="Tarlac",
            gps_coordinates="15.3300, 120.5900",
        )
        farm = Farm.objects.create(
            user=cls.other_farmer, address=address, farm_name="Hidden Acres"
        )
        crop = Crop.objects.create(
            farm=farm, crop_type=cls.crop.crop_type, available_stock_kg=Decimal("100")
        )
        cls.neighbour_listing = MarketplaceListing.objects.create(
            crop=crop,
            calendar=CropCalendar.objects.create(crop=crop, pickup_address=address),
            listing_title="Neighbour tomatoes",
            listing_price_per_kg=Decimal("40.00"),
            is_active=1,
        )

    def setUp(self):
        super().setUp()
        self.neighbour_api = self.login("farmers", self.other_farmer)

    def neighbour_order(self, kg="15.00", days=2):
        order_id = self.propose(quantity=kg, listing_id=self.neighbour_listing.pk).data[
            "order_id"
        ]
        accepted = self.accept(order_id, days=days, client=self.neighbour_api)
        self.assertEqual(accepted.status_code, 200, accepted.data)
        return order_id

    def farmer_order(self, order_id):
        response = self.farmer_api.get(f"/api/farmers/v3/orders/{order_id}/")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def terms_of(self, order_id):
        from businesses.models import OrderTerms

        return OrderTerms.objects.filter(order_id=order_id)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class GroupPoolingTests(PoolingTestBase):
    def test_a_farmer_sees_how_many_nearby_farms_ship_to_the_same_town(self):
        mine = self.order(days=1)
        self.neighbour_order(kg="15.00", days=2)
        self.neighbour_order(kg="5.00", days=3)
        data = self.farmer_order(mine)
        today = timezone.localdate()
        self.assertEqual(
            data["pooling"],
            {
                "nearby_farms": 1,
                "total_kg": Decimal("20.00"),
                "window_start": today + timedelta(days=1),
                "window_end": today + timedelta(days=3),
                "dropoff_area": {
                    "municipality_city": "San Fernando",
                    "province": "Pampanga",
                },
            },
        )

    def test_no_other_farmers_name_farm_or_place_is_shown(self):
        mine = self.order(days=1)
        self.neighbour_order()
        shown = str(self.farmer_api.get("/api/farmers/v3/orders/").data)
        shown += str(self.farmer_order(mine))
        for private in (
            "Hidden",
            "Neighbour",
            "Hidden Acres",
            "Secret Lane",
            "Aranguren",
            "15.3300",
            self.other_farmer.username,
        ):
            with self.subTest(private):
                self.assertNotIn(private, shown)

    def test_pooling_is_null_unless_other_farms_ship_with_a_mover_carried_order(self):
        alone = self.order(days=1)
        self.assertIsNone(self.farmer_order(alone)["pooling"])
        # The Farmer's own other Orders are not nearby Farms.
        self.order(days=1)
        self.assertIsNone(self.farmer_order(alone)["pooling"])
        self.neighbour_order(days=6)  # outside the window
        self.assertIsNone(self.farmer_order(alone)["pooling"])
        self.neighbour_order(days=2)
        proposed = self.propose().data["order_id"]
        pickup = self.order(days=1)
        self.terms_of(pickup).update(fulfilment="buyer_pickup")
        for order_id in (proposed, pickup):
            with self.subTest(order_id=order_id):
                self.assertIsNone(self.farmer_order(order_id)["pooling"])

    def test_open_to_a_shared_pickup_is_kept_and_puts_its_group_first(self):
        later = self.order(days=4)
        self.order(days=5)
        self.order(days=1)
        self.order(days=2)
        url = f"/api/farmers/v3/orders/{later}/shared-pickup/"
        self.assertFalse(self.farmer_order(later)["open_to_shared_pickup"])
        response = self.farmer_api.put(
            url, {"open_to_shared_pickup": True}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["open_to_shared_pickup"])
        groups = self.groups()
        self.assertIn(later, groups[0]["order_ids"])
        self.assertTrue(groups[0]["open_to_shared_pickup"])
        self.assertFalse(groups[1]["open_to_shared_pickup"])
        self.farmer_api.put(url, {"open_to_shared_pickup": False}, format="json")
        self.assertFalse(self.farmer_order(later)["open_to_shared_pickup"])

    def test_only_the_farmer_of_an_accepted_mover_order_sets_it(self):
        proposed = self.propose().data["order_id"]
        body = {"open_to_shared_pickup": True}
        url = f"/api/farmers/v3/orders/{proposed}/shared-pickup/"
        self.assertEqual(self.farmer_api.put(url, body, format="json").status_code, 409)
        accepted = self.order(days=1)
        url = f"/api/farmers/v3/orders/{accepted}/shared-pickup/"
        self.assertEqual(
            self.neighbour_api.put(url, body, format="json").status_code, 404
        )
        self.assertEqual(self.farmer_api.put(url, {}, format="json").status_code, 400)
