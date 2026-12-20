"""Ticket 48: a Buyer's record for Farmers and Movers.

Farmers and Movers carry the risk of a Buyer not paying on receipt, so before
committing they see the Buyer's Strike count and number of Completed Orders:
the Farmer on each Order they're deciding on, the Mover on each Open
Delivery. Nothing else about the Buyer is shown."""

import json
import os
from unittest import skipUnless

from django.utils import timezone

from businesses.models import BuyerStrike, OrderTerms
from businesses.order_core import locked_terms
from businesses.strikes import strike_buyer
from businesses.test_orders_v3 import give_business
from movers.test_trips_v3 import TripsV3TestBase
from shared.models import Order, PhoneNumber

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
COMPLETED = OrderTerms.Status.COMPLETED
# The Farmer, a party of the Order, also sees the Buyer's Business name (the
# owner's decision of 2026-12-18, UI refresh ticket 19); nothing more.
# buyer_rating: the Buyer's average from 3 revealed Ratings (capstone ticket 37).
BUYER_FIELDS = {"buyer_id", "buyer_record", "buyer_name", "buyer_rating"}


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class BuyerRecordTests(TripsV3TestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        give_business(cls.other_buyer)

    def give_history(self, buyer, completed, strikes, deleted=0):
        """Orders this Buyer has finished (some since deleted), and Strikes on
        its record."""
        api = self.login("businesses", buyer)
        for index in range(completed + deleted):
            order_id = self.propose(client=api).data["order_id"]
            OrderTerms.objects.filter(order_id=order_id).update(status=COMPLETED)
            if index < deleted:
                Order.objects.filter(pk=order_id).update(deleted_at=timezone.now())
        for _ in range(strikes):
            order_id = self.propose(client=api).data["order_id"]
            strike_buyer(locked_terms(order_id), BuyerStrike.Reason.LATE_WITHDRAWAL)

    def test_a_farmer_sees_the_buyers_record_on_a_proposal(self):
        self.give_history(self.buyer, completed=3, strikes=2, deleted=1)
        # Another Buyer's history is not this Buyer's.
        self.give_history(self.other_buyer, completed=1, strikes=1)
        order_id = self.propose().data["order_id"]

        listed = self.farmer_api.get("/api/farmers/v3/orders/?status=proposed")
        detail = self.farmer_api.get(f"/api/farmers/v3/orders/{order_id}/")

        self.assertEqual(listed.status_code, 200, listed.data)
        mine = next(item for item in listed.data if item["order_id"] == order_id)
        for data in (mine, detail.data):
            self.assertEqual(
                data["buyer_record"], {"strikes": 2, "completed_orders": 3}
            )

    def test_a_mover_sees_the_buyers_record_on_an_open_delivery(self):
        self.give_history(self.buyer, completed=2, strikes=1)
        order_id = self.accepted_order()

        listed = self.haul_api.get("/api/movers/open-deliveries/")

        self.assertEqual(listed.status_code, 200, listed.data)
        (delivery,) = [item for item in listed.data if item["order_id"] == order_id]
        self.assertEqual(
            delivery["buyer_record"], {"strikes": 1, "completed_orders": 2}
        )

    def test_nothing_else_about_the_buyer_is_shown(self):
        PhoneNumber.objects.create(user=self.buyer, mobile_number="+639171234567")
        order_id = self.accepted_order()
        farmer_view = self.farmer_api.get(f"/api/farmers/v3/orders/{order_id}/").data
        (mover_view,) = self.haul_api.get("/api/movers/open-deliveries/").data

        self.assertEqual({key for key in farmer_view if "buyer" in key}, BUYER_FIELDS)
        self.assertEqual(
            {key for key in mover_view if "buyer" in key},
            {"buyer_record", "buyer_rating"},
        )
        self.assertEqual(farmer_view["buyer_name"], "V3 Buyer")
        for data, private in (
            # The Buyer's username, street and phone number; and to a Mover
            # not yet carrying it, the Business name too.
            (farmer_view, ("v3_buyer", "Market", "9171234567")),
            (mover_view, ("v3_buyer", "V3 Buyer", "Market", "9171234567")),
        ):
            shown = json.dumps(data, default=str)
            for text in private:
                self.assertNotIn(text, shown)
