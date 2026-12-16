"""Read-only views behind the portal screens: a Farmer's or Mover's own
Payouts and amounts owed, and a Mover's own Strikes."""

import os
from decimal import Decimal
from unittest import skipUnless

from businesses.test_cancellation import MoneyTestBase
from payments.models import OwedAmount, Payout

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class MyPayoutsTests(MoneyTestBase):
    def test_the_farmer_sees_their_payout_and_what_they_owe(self):
        empty = self.farmer_api.get("/api/farmers/payouts/")
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.data["payouts"], [])
        self.assertEqual(empty.data["owed_total"], Decimal("0.00"))
        self.assertIsInstance(empty.data["paid_out_total"], Decimal)

        # Paid first, so it has a Farmer Payout. Cancelling no longer records
        # amounts owed (ticket 46), so one is recorded directly until ticket
        # 47 removes them.
        order_id = self.paid_first_order()
        payout = Payout.objects.get(order_id=order_id, kind="farmer")
        data = self.farmer_api.get("/api/farmers/payouts/").data
        self.assertEqual(len(data["payouts"]), 1)
        row = data["payouts"][0]
        self.assertEqual(row["order_id"], order_id)
        self.assertEqual(row["kind"], "farmer")
        self.assertEqual(row["status"], "sent")
        # Money is Decimal, like every other money field (never float).
        self.assertIsInstance(row["amount"], Decimal)
        self.assertEqual(row["amount"], payout.amount)
        self.assertEqual(row["deducted"], Decimal("0.00"))
        self.assertIsInstance(data["upcoming_total"], Decimal)
        self.assertEqual(data["upcoming_total"], payout.amount)
        self.assertEqual(data["paid_out_total"], Decimal("0.00"))

        Payout.objects.filter(pk=payout.pk).update(status="succeeded")
        OwedAmount.objects.create(
            user=self.farmer, order_id=order_id, amount=payout.amount
        )
        data = self.farmer_api.get("/api/farmers/payouts/").data
        self.assertEqual(data["paid_out_total"], payout.amount)
        self.assertIsInstance(data["owed_total"], Decimal)
        self.assertEqual(data["owed_total"], payout.amount)
        owed = data["owed"][0]
        self.assertEqual(owed["order_id"], order_id)
        for field in ("amount", "settled", "remaining"):
            self.assertIsInstance(owed[field], Decimal)
        self.assertEqual(owed["remaining"], payout.amount)

        # Another role's token, or the Mover's own list, shows none of it.
        self.assertEqual(self.buyer_api.get("/api/farmers/payouts/").status_code, 401)
        mover = self.haul_api.get("/api/movers/payouts/").data
        self.assertEqual(mover["payouts"], [])

    def test_buyer_and_farmer_see_who_carries_the_order(self):
        order_id = self.accepted_order()
        buyer_url = f"/api/businesses/v3/orders/{order_id}/"
        farmer_url = f"/api/farmers/v3/orders/{order_id}/"
        self.assertIsNone(self.buyer_api.get(buyer_url).data["mover"])
        self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        expected = {"name": self.haul.mover_name, "user_id": self.haul.user_id}
        self.assertEqual(self.buyer_api.get(buyer_url).data["mover"], expected)
        self.assertEqual(self.farmer_api.get(farmer_url).data["mover"], expected)

    def test_the_mover_sees_its_own_strikes_only(self):
        order_id = self.chosen_order()
        self.assertEqual(self.haul_api.get("/api/movers/strikes/").data["count"], 0)
        self.staff_post(action="no_show", order_id=order_id, note="Never came")
        data = self.haul_api.get("/api/movers/strikes/").data
        self.assertEqual(data["count"], 1)
        strike = data["strikes"][0]
        self.assertEqual(strike["order_id"], order_id)
        self.assertEqual(strike["reason"], "no_show")
        self.assertEqual(strike["note"], "Never came")
        self.assertNotIn("recorded_by", strike)
        self.assertEqual(self.rival_api.get("/api/movers/strikes/").data["count"], 0)
        self.assertEqual(self.farmer_api.get("/api/movers/strikes/").status_code, 401)
