"""What the Buyer portal needs from the server for UI refresh ticket 08: the
Buyer's own Strikes and Unpaid block (Profile), and each Listing's Farm area
(Marketplace cards)."""

import os
from unittest import skipUnless

from django.test import override_settings
from django.utils import timezone

from businesses.models import BuyerStrike, OrderTerms
from businesses.strikes import strike_buyer
from businesses.test_orders_v3 import OrderFlowTestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
STANDING = "/api/businesses/strikes/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class BuyerStandingTests(OrderFlowTestBase):
    def order(self):
        response = self.propose()
        self.assertEqual(response.status_code, 201, response.data)
        return OrderTerms.objects.get(order_id=response.data["order_id"])

    def close_as_unpaid(self, terms, lifted=False):
        terms.status = OrderTerms.Status.UNPAID
        terms.unpaid_block_lifted_at = timezone.now() if lifted else None
        terms.save(update_fields=["status", "unpaid_block_lifted_at"])

    def test_a_buyer_with_a_clean_record_has_no_strikes_and_no_block(self):
        response = self.buyer_api.get(STANDING)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            response.data, {"count": 0, "strikes": [], "unpaid_blocks": []}
        )

    def test_the_buyer_sees_their_own_strikes_newest_first(self):
        first, second = self.order(), self.order()
        strike_buyer(first, BuyerStrike.Reason.LATE_WITHDRAWAL)
        strike_buyer(second, BuyerStrike.Reason.LATE_PAYMENT, note="Paid late")
        other = self.order()
        other.order.buyer = self.other_buyer
        other.order.save(update_fields=["buyer"])
        strike_buyer(other, BuyerStrike.Reason.UNCOLLECTED_PICKUP)

        data = self.buyer_api.get(STANDING).data

        self.assertEqual(data["count"], 2)
        self.assertEqual(
            [(s["order_id"], s["reason"]) for s in data["strikes"]],
            [(second.order_id, "late_payment"), (first.order_id, "late_withdrawal")],
        )
        self.assertEqual(
            data["strikes"][0]["reason_label"],
            "Did not pay within 24 hours of the Payment request",
        )
        self.assertEqual(data["strikes"][0]["note"], "Paid late")
        self.assertIn("created_at", data["strikes"][0])

    @override_settings(CONTACT_PHONE="", CONTACT_EMAIL="")
    def test_an_order_closed_as_unpaid_blocks_the_buyer_until_staff_lift_it(self):
        blocked, lifted = self.order(), self.order()
        self.close_as_unpaid(blocked)
        self.close_as_unpaid(lifted, lifted=True)

        data = self.buyer_api.get(STANDING).data

        self.assertEqual(
            data["unpaid_blocks"],
            [
                {
                    "order_id": blocked.order_id,
                    "crop_name": "V3 tomato",
                    "next_step": "Contact Farm to Home to settle it.",
                }
            ],
        )

    def test_only_a_signed_in_buyer_may_ask(self):
        self.assertEqual(self.farmer_api.get(STANDING).status_code, 401)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ListingFarmAreaTests(OrderFlowTestBase):
    def listed(self):
        response = self.buyer_api.get("/api/businesses/v3/listings/")
        self.assertEqual(response.status_code, 200, response.data)
        return next(
            item for item in response.data if item["listing_id"] == self.listing.pk
        )

    def test_each_listing_names_the_town_and_province_of_its_farm(self):
        self.farm_address.barangay = "San Jose"
        self.farm_address.municipality_city = "Angeles City"
        self.farm_address.province = "Pampanga"
        self.farm_address.save()

        self.assertEqual(
            self.listed()["farm_area"],
            {
                "barangay": "San Jose",
                "municipality_city": "Angeles City",
                "province": "Pampanga",
            },
        )

    def test_a_listing_whose_farm_has_no_address_has_no_area(self):
        self.calendar.pickup_address = None
        self.calendar.save(update_fields=["pickup_address"])
        farm = self.crop.farm
        farm.address = None
        farm.save(update_fields=["address"])

        self.assertIsNone(self.listed()["farm_area"])
