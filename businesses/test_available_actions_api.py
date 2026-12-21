"""Every Order projection carries its viewer's Available Actions
(architecture ticket 01): the Buyer's, Farmer's and Mover's v3 data, and the
Staff Order page, whose buttons come from them."""

import os
from datetime import datetime, timedelta
from unittest import skipUnless
from zoneinfo import ZoneInfo

from django.utils import timezone

from businesses.payment_window import flag_overdue_payments
from businesses.test_cancellation import MoneyTestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
MANILA = ZoneInfo("Asia/Manila")
BUYER_ORDERS = "/api/businesses/v3/orders/"
FARMER_ORDERS = "/api/farmers/v3/orders/"
PAYING = (
    "Your Payment for this Order is in progress. Report a problem only if it fails."
)


def names(actions):
    return [item["action"] for item in actions]


def by_name(actions):
    return {item["action"]: item for item in actions}


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class AvailableActionsApiTests(MoneyTestBase):
    def pickup_date(self, order_id):
        return self.terms(order_id).pickup_date

    def test_the_buyer_sees_withdraw_with_when_it_stops_being_free(self):
        order_id = self.accepted_order(days=3)
        day = self.pickup_date(order_id)
        # Free until 24 hours before the start of the Pickup Date, in Manila.
        free_until = datetime(day.year, day.month, day.day, tzinfo=MANILA) - timedelta(
            hours=24
        )
        expected = [
            {
                "action": "withdraw",
                "available": True,
                "reason": None,
                "deadline": {"kind": "free_until", "at": free_until},
                "consequence": {
                    "code": "strike",
                    "text": f"Withdrawing from {free_until:%Y-%m-%d %H:%M} gives "
                    "you a Strike.",
                },
            }
        ]
        detail = self.buyer_api.get(f"{BUYER_ORDERS}{order_id}/").data
        self.assertEqual(detail["actions"], expected)
        listed = self.buyer_api.get(BUYER_ORDERS).data
        listed = next(item for item in listed if item["order_id"] == order_id)
        self.assertEqual(listed["actions"], expected)
        # The older hint stays (add-only) and agrees.
        self.assertEqual(detail["withdraw_free_until"], free_until)
        self.assertFalse(detail["unchosen_choice_open"])

    def test_a_payment_in_progress_holds_the_problem_report_on_screen_and_server(self):
        order_id, _payment = self.arrived_and_paying()
        actions = by_name(
            self.buyer_api.get(f"{BUYER_ORDERS}{order_id}/").data["actions"]
        )
        self.assertEqual(names(actions.values()), ["pay", "report_problem", "photo"])
        self.assertTrue(actions["pay"]["available"])
        self.assertEqual(actions["pay"]["deadline"]["kind"], "pay_by")
        self.assertEqual(
            actions["report_problem"],
            {
                "action": "report_problem",
                "available": False,
                "reason": {"code": "payment_in_progress", "text": PAYING},
                "deadline": None,
                "consequence": None,
            },
        )
        # The server keeps its rule (Q3), with the same words.
        refused = self.buyer_api.post(
            f"{BUYER_ORDERS}{order_id}/report-problem/",
            {"kind": "damaged", "note": "Crushed"},
            format="json",
        )
        self.assertEqual(refused.status_code, 409)
        self.assertEqual(refused.data, {"detail": PAYING})

    def test_the_farmer_sees_accept_and_decline_on_a_proposal(self):
        response = self.propose()
        order_id = response.data["order_id"]
        detail = self.farmer_api.get(f"{FARMER_ORDERS}{order_id}/").data
        self.assertEqual(names(detail["actions"]), ["accept", "decline"])
        listed = next(
            item
            for item in self.farmer_api.get(FARMER_ORDERS).data
            if item["order_id"] == order_id
        )
        self.assertEqual(names(listed["actions"]), ["accept", "decline"])
        self.accept(order_id)
        self.assertEqual(
            self.farmer_api.get(f"{FARMER_ORDERS}{order_id}/").data["actions"], []
        )

    def test_the_mover_sees_choose_then_its_own_steps(self):
        order_id = self.accepted_order()
        open_list = self.haul_api.get("/api/movers/open-deliveries/").data
        item = next(row for row in open_list if row["order_id"] == order_id)
        self.assertEqual(names(item["actions"]), ["choose"])
        chosen = self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(names(chosen.data["actions"]), ["add_to_trip", "give_back"])
        give_back = by_name(chosen.data["actions"])["give_back"]
        day = self.pickup_date(order_id)
        self.assertEqual(
            give_back["deadline"],
            {
                "kind": "free_until",
                "at": datetime(day.year, day.month, day.day, tzinfo=MANILA)
                - timedelta(hours=24),
            },
        )
        self.assertEqual(self.plan([order_id]).status_code, 201)
        mine = self.haul_api.get("/api/movers/v3/deliveries/").data
        item = next(row for row in mine if row["order_id"] == order_id)
        self.assertEqual(names(item["actions"]), ["picked_up", "give_back"])
        picked = self.mover_step(order_id, "picked-up")
        self.assertEqual(names(picked.data["actions"]), ["arrived"])

    def test_staff_see_cancel_and_close_wait_while_the_payment_is_in_progress(self):
        other = self.accepted_order()
        order_id, _payment = self.arrived_and_paying()
        flag_overdue_payments(now=timezone.now() + timedelta(hours=25))
        page = self.page.get(f"/dashboard/marketplace-orders/{order_id}/")
        self.assertContains(page, "Close as Unpaid")
        self.assertContains(page, "Cancel Order")
        # Both show why they wait (Q5), and their buttons are off.
        self.assertContains(page, 'data-reason="payment_in_progress"', count=2)
        self.assertContains(
            page,
            "The Buyer started a Payment for this Order; wait for it to clear or "
            "fail before closing the Order.",
        )
        self.assertContains(
            page,
            "The Buyer&#x27;s Payment is in progress at the gateway. Cancel once it "
            "has failed; if it clears, the Order is Completed.",
        )
        self.assertNotContains(page, 'data-confirm="Cancel Order')
        self.assertNotContains(page, 'data-confirm="Close Order')
        # Without a Payment in progress, the buttons work.
        page = self.page.get(f"/dashboard/marketplace-orders/{other}/")
        self.assertContains(page, f'data-confirm="Cancel Order #{other}?"')
        self.assertNotContains(page, "data-reason=")
