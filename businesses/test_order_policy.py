"""The Order policy (architecture ticket 01): an Order, a viewer and ``now``
give the Available Actions. One row per rule, with the times written out;
nothing reads the clock and nothing touches the database."""

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

from businesses.models import OrderTerms
from businesses.new_commitments import RATINGS_DUE, RATINGS_DUE_TEXT
from businesses.order_core import OrderFlowError
from businesses.order_policy import (
    BUYER,
    FARMER,
    MOVER,
    STAFF,
    Facts,
    Reason,
    Viewer,
    available_actions,
    require,
)
from shared.models import Order

MANILA = ZoneInfo("Asia/Manila")
S = OrderTerms.Status
F = OrderTerms.Fulfilment
ME = 7
OTHER = 8


def manila(month, day, hour=0, minute=0):
    return datetime(2026, month, day, hour, minute, tzinfo=MANILA)


# Wednesday 16 December 2026, 6 PM in Manila.
NOW = manila(12, 16, 18)
PICKUP = date(2026, 12, 20)


def terms(deleted=False, **fields):
    order = Order(pk=12, deleted_at=NOW if deleted else None)
    values = {
        "order_id": 12,
        "status": S.PROPOSED,
        "fulfilment": F.MOVER,
        "quantity_kg": Decimal("10.00"),
        "agreed_price_per_kg": Decimal("35.00"),
        "delivery_fee": Decimal("229.00"),
        "pickup_date": None,
        **fields,
    }
    item = OrderTerms(**values)
    item.order = order
    return item


def accepted(**fields):
    return terms(**{"status": S.ACCEPTED, "pickup_date": PICKUP, **fields})


def arrived(**fields):
    return terms(
        **{
            "status": S.ARRIVED,
            "pickup_date": date(2026, 12, 16),
            "payment_requested_at": manila(12, 16, 16),
            "arrival_photo_key": "deliveries/12/a.jpg",
            **fields,
        }
    )


def collected(**fields):
    return terms(
        **{
            "status": S.PICKED_UP,
            "fulfilment": F.BUYER_PICKUP,
            "pickup_date": date(2026, 12, 16),
            "payment_requested_at": manila(12, 16, 16),
            **fields,
        }
    )


def shown(item, viewer, facts=Facts(), now=NOW):
    """Each action as action, availability, reason, deadline and
    consequence, in a form a row can spell out."""
    rows = []
    for action in available_actions(item, viewer, now, facts):
        row = [action.action]
        if not action.available:
            row.append(f"unavailable:{action.reason.code}")
        if action.deadline:
            row.append(
                f"{action.deadline.kind}@"
                f"{action.deadline.at.astimezone(MANILA):%m-%d %H:%M}"
            )
        if action.consequence:
            row.append(f"{action.consequence.code}: {action.consequence.text}")
        rows.append(" | ".join(row))
    return rows


BUYER_VIEW = Viewer(BUYER)
FARMER_VIEW = Viewer(FARMER)
MOVER_VIEW = Viewer(MOVER, mover_id=ME)
# A Mover whose New Commitments wait, as the gate answers while Ratings Due.
MOVER_DUE = Viewer(MOVER, mover_id=ME, waits=Reason(RATINGS_DUE, RATINGS_DUE_TEXT))
STAFF_VIEW = Viewer(STAFF)
STAFF_LIFTS = Viewer(STAFF, can_lift_block=True)
MINE = Facts(delivery_mover_id=ME)
ON_TRIP = Facts(delivery_mover_id=ME, delivery_trip_id=4)
WITHDRAW_FREE = (
    "withdraw | free_until@12-19 00:00 | strike: Withdrawing from 2026-12-19 "
    "00:00 gives you a Strike."
)
PAY = (
    "pay | pay_by@12-17 16:00 | late_strike: Not paid by 2026-12-17 16:00, it "
    "gives you a Strike."
)
GIVE_BACK = (
    "give_back | free_until@12-19 00:00 | strike: Giving it back from "
    "2026-12-19 00:00 gives you a Strike."
)
PAYING = Facts(payment_started_at=manila(12, 16, 17, 30))


def collect(day, last):
    return (
        f"collect | collect_by@12-{day} 00:00 | lapses: Not collected by "
        f"2026-12-{last}, the Order lapses and you get a Strike."
    )


class BuyerActionsTests(SimpleTestCase):
    def test_each_rule(self):
        rows = [
            ("proposed: withdraw, free", terms(), Facts(), ["withdraw"]),
            (
                "accepted: free until 24 hours before the Pickup Date",
                accepted(),
                Facts(),
                [WITHDRAW_FREE],
            ),
            (
                "picked up: nothing yet",
                terms(status=S.PICKED_UP, pickup_date=PICKUP),
                Facts(),
                [],
            ),
            (
                "no Mover chose it: the choice is open for 2 days",
                accepted(unchosen_offered_at=manila(12, 20, 8)),
                Facts(),
                [
                    WITHDRAW_FREE,
                    "unchosen_choice | choice_until@12-22 08:00 | cancelled: "
                    "Unanswered by 2026-12-22 08:00, the Order is cancelled for "
                    "you, free and with no Strike.",
                ],
            ),
            (
                "a Mover chose it since the offer: no choice",
                accepted(unchosen_offered_at=manila(12, 20, 8)),
                Facts(delivery_mover_id=OTHER),
                [WITHDRAW_FREE],
            ),
            (
                "a Buyer Pickup: collect by the third day after the Pickup Date",
                accepted(fulfilment=F.BUYER_PICKUP, delivery_fee=Decimal("0")),
                Facts(),
                [WITHDRAW_FREE, collect(24, 23)],
            ),
            (
                "switched to Buyer Pickup after the Pickup Date: 3 days from it",
                accepted(
                    fulfilment=F.BUYER_PICKUP, switched_to_pickup_at=manila(12, 23, 13)
                ),
                Facts(),
                [WITHDRAW_FREE, collect(27, 26)],
            ),
            (
                "switched before the Pickup Date: from the Pickup Date",
                accepted(
                    fulfilment=F.BUYER_PICKUP, switched_to_pickup_at=manila(12, 19, 13)
                ),
                Facts(),
                [WITHDRAW_FREE, collect(24, 23)],
            ),
            (
                "switched at 1 AM Dec 21 in Manila (Dec 20 in UTC): from Dec 21",
                accepted(
                    fulfilment=F.BUYER_PICKUP, switched_to_pickup_at=manila(12, 21, 1)
                ),
                Facts(),
                [WITHDRAW_FREE, collect(25, 24)],
            ),
            (
                "arrived: pay within 24 hours or report a problem",
                arrived(),
                Facts(),
                [PAY, "report_problem", "photo"],
            ),
            (
                "a Payment started 30 minutes ago: no report while it may clear",
                arrived(),
                PAYING,
                [PAY, "report_problem | unavailable:payment_in_progress", "photo"],
            ),
            (
                "a Payment started 61 minutes ago was abandoned",
                arrived(),
                Facts(payment_started_at=manila(12, 16, 16, 59)),
                [PAY, "report_problem", "photo"],
            ),
            (
                "overdue: still payable and reportable; the Strike is given",
                arrived(
                    payment_requested_at=manila(12, 15, 16),
                    payment_overdue_at=manila(12, 16, 16),
                ),
                Facts(),
                ["pay | pay_by@12-16 16:00", "report_problem", "photo"],
            ),
            (
                "a problem reported: nothing to pay until Staff settle it",
                arrived(problem_reported_at=manila(12, 16, 17), problem_kind="damaged"),
                Facts(),
                ["photo"],
            ),
            (
                "settled: pay the settled amount in a fresh 24 hours, no second report",
                arrived(
                    problem_reported_at=manila(12, 16, 12),
                    problem_settled_at=manila(12, 16, 16),
                    settled_amount=Decimal("300.00"),
                ),
                Facts(),
                [PAY, "photo"],
            ),
            (
                "paid already (it cleared while it couldn't complete the Order)",
                arrived(),
                Facts(paid=True),
                ["report_problem", "photo"],
            ),
            (
                "a collected Buyer Pickup: pay or report",
                collected(),
                Facts(),
                [PAY, "report_problem"],
            ),
            (
                "an Order paid first under the old flow, never asked to pay",
                arrived(payment_requested_at=None),
                Facts(),
                ["photo"],
            ),
            (
                "unpaid: nothing",
                terms(status=S.UNPAID, payment_requested_at=manila(12, 14)),
                Facts(),
                [],
            ),
            (
                "completed: the photo",
                terms(status=S.COMPLETED, arrival_photo_key="k"),
                Facts(),
                ["photo"],
            ),
        ]
        for name, item, facts, expected in rows:
            with self.subTest(name):
                self.assertEqual(shown(item, BUYER_VIEW, facts), expected)


class FarmerActionsTests(SimpleTestCase):
    def test_each_rule(self):
        rows = [
            ("proposed: accept or decline", terms(), ["accept", "decline"]),
            ("accepted, a Mover carries it: nothing", accepted(), []),
            (
                "accepted, the Farmer delivers: picked up",
                accepted(fulfilment=F.FARMER_DELIVERS),
                ["picked_up"],
            ),
            (
                "picked up, the Farmer delivers: arrived",
                terms(
                    status=S.PICKED_UP, fulfilment=F.FARMER_DELIVERS, pickup_date=PICKUP
                ),
                ["arrived"],
            ),
            (
                "a Buyer Pickup: mark it collected, by its last day",
                accepted(fulfilment=F.BUYER_PICKUP),
                [
                    "collected | collect_by@12-24 00:00 | lapses: Not collected by "
                    "2026-12-23, the Order lapses."
                ],
            ),
            ("a collected Buyer Pickup: nothing", collected(), []),
            ("arrived: the photo", arrived(), ["photo"]),
        ]
        for name, item, expected in rows:
            with self.subTest(name):
                self.assertEqual(shown(item, FARMER_VIEW), expected)


class MoverActionsTests(SimpleTestCase):
    def test_each_rule(self):
        rows = [
            (
                "an Open Delivery: choose it",
                accepted(),
                MOVER_VIEW,
                Facts(),
                ["choose"],
            ),
            (
                "Ratings Due: choosing waits",
                accepted(),
                MOVER_DUE,
                Facts(),
                ["choose | unavailable:ratings_due"],
            ),
            (
                "deleted by Staff: not open",
                accepted(deleted=True),
                MOVER_VIEW,
                Facts(),
                [],
            ),
            (
                "offered to the Buyer: not open",
                accepted(unchosen_offered_at=manila(12, 20)),
                MOVER_VIEW,
                Facts(),
                [],
            ),
            (
                "chosen by another Mover",
                accepted(),
                MOVER_VIEW,
                Facts(delivery_mover_id=OTHER),
                [],
            ),
            (
                "chosen, no Trip: add it to one, or give it back",
                accepted(),
                MOVER_VIEW,
                MINE,
                ["add_to_trip", GIVE_BACK],
            ),
            (
                "chosen, Ratings Due: planning a Trip waits, giving back doesn't",
                accepted(),
                MOVER_DUE,
                MINE,
                ["add_to_trip | unavailable:ratings_due", GIVE_BACK],
            ),
            (
                "on a Trip: picked up, or give it back",
                accepted(),
                MOVER_VIEW,
                ON_TRIP,
                ["picked_up", GIVE_BACK],
            ),
            (
                "picked up: arrived",
                terms(status=S.PICKED_UP, pickup_date=PICKUP),
                MOVER_VIEW,
                ON_TRIP,
                ["arrived"],
            ),
            ("arrived: the photo", arrived(), MOVER_VIEW, ON_TRIP, ["photo"]),
            (
                "arrived, carried by another Mover: nothing",
                arrived(),
                MOVER_VIEW,
                Facts(delivery_mover_id=OTHER),
                [],
            ),
        ]
        for name, item, viewer, facts, expected in rows:
            with self.subTest(name):
                self.assertEqual(shown(item, viewer, facts), expected)


class StaffActionsTests(SimpleTestCase):
    def test_each_rule(self):
        overdue = arrived(
            payment_requested_at=manila(12, 15, 16),
            payment_overdue_at=manila(12, 16, 16),
        )
        unpaid = terms(status=S.UNPAID)
        rows = [
            ("proposed: cancel", terms(), STAFF_VIEW, Facts(), ["cancel"]),
            (
                "chosen, not picked up: no-show or cancel",
                accepted(),
                STAFF_VIEW,
                MINE,
                ["record_no_show", "cancel"],
            ),
            (
                "a problem waits: settle or cancel",
                arrived(problem_reported_at=manila(12, 16, 17)),
                STAFF_VIEW,
                Facts(),
                ["settle_problem", "cancel"],
            ),
            (
                "overdue: close as Unpaid or cancel",
                overdue,
                STAFF_VIEW,
                Facts(),
                ["close_unpaid", "cancel"],
            ),
            (
                "a Payment in progress: both wait for it (Q5)",
                overdue,
                STAFF_VIEW,
                PAYING,
                [
                    "close_unpaid | unavailable:payment_in_progress",
                    "cancel | unavailable:payment_in_progress",
                ],
            ),
            (
                "overdue with a problem reported after: settle first",
                arrived(
                    payment_requested_at=manila(12, 15, 16),
                    payment_overdue_at=manila(12, 16, 16),
                    problem_reported_at=manila(12, 16, 17),
                ),
                STAFF_VIEW,
                Facts(),
                ["settle_problem", "cancel"],
            ),
            (
                "unpaid: lift the block, with the permission",
                unpaid,
                STAFF_LIFTS,
                Facts(),
                ["lift_block"],
            ),
            (
                "unpaid, without the permission: nothing",
                unpaid,
                STAFF_VIEW,
                Facts(),
                [],
            ),
            (
                "unpaid, block already lifted: nothing",
                terms(status=S.UNPAID, unpaid_block_lifted_at=manila(12, 16)),
                STAFF_LIFTS,
                Facts(),
                [],
            ),
            ("completed: nothing", terms(status=S.COMPLETED), STAFF_LIFTS, Facts(), []),
        ]
        for name, item, viewer, facts, expected in rows:
            with self.subTest(name):
                self.assertEqual(shown(item, viewer, facts), expected)


class RequireTests(SimpleTestCase):
    """Transitions refuse through the same rules, with their own messages."""

    def refusal(self, item, viewer, action, facts=Facts()):
        with self.assertRaises(OrderFlowError) as caught:
            require(item, viewer, action, NOW, facts)
        return caught.exception.status_code, caught.exception.message

    def test_a_permanent_no_keeps_the_transitions_message_and_status(self):
        self.assertEqual(
            self.refusal(terms(status=S.PICKED_UP), BUYER_VIEW, "withdraw"),
            (409, "Only a Proposed or Accepted Order can be withdrawn."),
        )
        self.assertEqual(
            self.refusal(accepted(deleted=True), MOVER_VIEW, "choose"),
            (404, "This is not an Open Delivery."),
        )
        self.assertEqual(
            self.refusal(accepted(), MOVER_VIEW, "add_to_trip", ON_TRIP),
            (
                400,
                "Each order must be a Delivery you chose that is not picked up or "
                "on a Trip yet.",
            ),
        )

    def test_briefly_out_of_reach_refuses_with_its_reason(self):
        self.assertEqual(
            self.refusal(arrived(), BUYER_VIEW, "report_problem", PAYING),
            (
                409,
                "Your Payment for this Order is in progress. Report a problem only "
                "if it fails.",
            ),
        )
        self.assertEqual(
            self.refusal(terms(), STAFF_VIEW, "cancel", PAYING),
            (
                409,
                "The Buyer's Payment is in progress at the gateway. Cancel once it has "
                "failed; if it clears, the Order is Completed.",
            ),
        )

    def test_an_allowed_action_is_returned_with_its_deadline(self):
        action = require(accepted(), BUYER_VIEW, "withdraw", NOW)
        self.assertEqual(action.deadline.at, manila(12, 19))
