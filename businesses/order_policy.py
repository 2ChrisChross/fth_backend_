"""The Order policy: every rule about who may do what with a v3 Order, written
once (architecture ticket 01; see GLOSSARY.md: Available Action).

Given an Order's terms, the viewer (Buyer, Farmer, Mover or Staff), what else
is known about the Order (``Facts``: a Payment in progress, the Mover holding
its Delivery) and ``now``, ``available_actions`` lists the **Available
Actions**: what that party may do with the Order right now. Each carries the
deadline the server works to, if any (pay by, free withdraw until, collect
by, give back without a Strike until, choice open until), and its
consequence ("gives you a Strike from …"). An action only briefly out of
reach (a Payment in progress, Ratings Due) is listed as unavailable with a
reason, a code plus English text; a permanent "no" is left out. Whether the
viewer may make a New Commitment now (a Mover's ``choose`` and
``add_to_trip``) is the New Commitment gate's answer (``new_commitments``,
architecture ticket 02), which ``mover_viewer`` asks.

Every transition asks the same rule through ``require``, which raises the
``OrderFlowError`` the transition has always raised, with the same message
and status. So the portals, the mobile app and the Staff page show exactly
what the server will let through.

This module reads the Order and its ``Facts`` and nothing else: no clock, no
queries (``facts_for`` and ``facts_by_order`` load the Facts). It imports
none of the Order flow's modules, so all of them import it at the top.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from django.utils import timezone

from movers.models import Delivery
from payments.models import Payment

from .models import OrderTerms
from .new_commitments import CHOOSE_DELIVERY, refusal
from .order_core import OrderFlowError
from .strikes import strike_free_until

Status = OrderTerms.Status
Fulfilment = OrderTerms.Fulfilment

# The viewers.
BUYER = "buyer"
FARMER = "farmer"
MOVER = "mover"
STAFF = "staff"

# The Buyer has this long from the Payment request to pay (ticket 43), and
# to report a Problem instead (ticket 44).
PAYMENT_WINDOW = timedelta(hours=24)
# A Payment the Buyer started this recently may still clear; an older pending
# one was abandoned (``payment_window.payment_in_progress``).
PAYMENT_IN_PROGRESS = timedelta(hours=1)
# The Buyer answers the offer made when no Mover chose the Delivery by its
# Pickup Date within this long; then the Order is cancelled for them, free
# (decision of 2026-12-17, ``movers.releases``).
ANSWER_WITHIN = timedelta(days=2)
# Days after the Pickup Date (or a later switch to Buyer Pickup) the Buyer
# still has to collect a Buyer Pickup (ticket 45, ``lapses``).
COLLECT_WITHIN = timedelta(days=3)
# Staff may cancel an Order until it is Completed (ticket 46).
CANCELLABLE = (Status.PROPOSED, Status.ACCEPTED, Status.PICKED_UP, Status.ARRIVED)

# Each party's actions, in the order screens list them.
ACTIONS = {
    BUYER: ("withdraw", "unchosen_choice", "collect", "pay", "report_problem", "photo"),
    FARMER: ("accept", "decline", "picked_up", "collected", "arrived", "photo"),
    MOVER: ("choose", "add_to_trip", "picked_up", "arrived", "give_back", "photo"),
    STAFF: ("settle_problem", "lift_block", "close_unpaid", "record_no_show", "cancel"),
}

# Why an action is briefly out of reach (Q2, Q9): the codes. Each action
# gives its own English text, the message its transition refuses with. A New
# Commitment waits with the gate's own reason (``new_commitments``:
# ``ratings_due``, ``payment_overdue``, ``unpaid_block``).
PAYMENT_IN_PROGRESS_REASON = "payment_in_progress"

# Deadline kinds (Q4) and consequence codes (Q8). A consequence takes effect
# at its action's deadline.
PAY_BY = "pay_by"
FREE_UNTIL = "free_until"
COLLECT_BY = "collect_by"
CHOICE_UNTIL = "choice_until"
STRIKE = "strike"  # doing it from the deadline on gives a Strike
LATE_STRIKE = "late_strike"  # not done by the deadline, it gives a Strike
LAPSES = "lapses"  # not done by the deadline, the Order lapses
CANCELLED = "cancelled"  # not answered by the deadline, the Order is cancelled


@dataclass(frozen=True)
class Viewer:
    """Who is looking: their role, the Mover they run (a Mover), why their
    New Commitments wait (``waits``, the New Commitment gate's reason, or
    None), and whether Staff may lift an Unpaid block."""

    role: str
    mover_id: int | None = None
    waits: "Reason | None" = None
    can_lift_block: bool = False


@dataclass(frozen=True)
class Facts:
    """What the policy knows about an Order beyond its terms: when the newest
    Payment still pending at the gateway was started, whether a Payment has
    cleared, and the Mover holding its Delivery and the Trip it is on."""

    payment_started_at: datetime | None = None
    paid: bool = False
    delivery_mover_id: int | None = None
    delivery_trip_id: int | None = None


NO_FACTS = Facts()


@dataclass(frozen=True)
class Deadline:
    kind: str
    at: datetime


@dataclass(frozen=True)
class Consequence:
    code: str
    text: str


@dataclass(frozen=True)
class Reason:
    code: str
    text: str


@dataclass(frozen=True)
class AvailableAction:
    """One Available Action (GLOSSARY): an action the viewer may take now, or
    one briefly out of reach (``available`` False, with its ``reason``)."""

    action: str
    available: bool = True
    reason: Reason | None = None
    deadline: Deadline | None = None
    consequence: Consequence | None = None

    def data(self):
        """As the APIs send it."""
        return {
            "action": self.action,
            "available": self.available,
            "reason": {"code": self.reason.code, "text": self.reason.text}
            if self.reason
            else None,
            "deadline": {"kind": self.deadline.kind, "at": self.deadline.at}
            if self.deadline
            else None,
            "consequence": {
                "code": self.consequence.code,
                "text": self.consequence.text,
            }
            if self.consequence
            else None,
        }


@dataclass(frozen=True)
class Refused:
    """A permanent "no" for now: left out of the list; the transition raises
    this message and status."""

    message: str
    status_code: int = 409
    field: str | None = None


# ---- The facts every rule shares ----


def awaiting_status(terms):
    """The status in which the Buyer pays: Picked Up for a Buyer Pickup,
    Arrived for a delivered Order (ADR 0005)."""
    return terms.fulfilment_rules.paid_at


def problem_open(terms):
    """True while a Problem the Buyer reported waits for Staff to settle it
    (ticket 44); the Payment request is paused until then."""
    return bool(terms.problem_reported_at) and not terms.problem_settled_at


def asked_to_pay(terms):
    """True while the Buyer is asked to pay: in the status they pay in, with
    the Payment requested."""
    return terms.status == awaiting_status(terms) and bool(terms.payment_requested_at)


def pay_by(terms):
    """When the Buyer's 24 hours to pay run out, or None unless they are
    being asked to pay (a reported Problem pauses them)."""
    if not asked_to_pay(terms) or problem_open(terms):
        return None
    return terms.payment_requested_at + PAYMENT_WINDOW


def payment_in_progress(facts, now):
    """True while a Payment the Buyer started in the last hour is pending at
    the gateway and may still clear."""
    started = facts.payment_started_at
    return started is not None and started > now - PAYMENT_IN_PROGRESS


def day_start(day):
    """The start of a Manila day."""
    return timezone.make_aware(datetime.combine(day, time.min))


def collect_from(terms):
    """The day the 3 days to collect a Buyer Pickup count from: its Pickup
    Date, or the day of a later switch to Buyer Pickup."""
    switched = terms.switched_to_pickup_at
    if switched is not None:
        return max(terms.pickup_date, timezone.localdate(switched))
    return terms.pickup_date


def collect_by(terms):
    """When an uncollected Buyer Pickup lapses: the start of the fourth day
    after the day it counts from (the Buyer has that day and 3 more)."""
    if terms.pickup_date is None:
        return None
    return day_start(collect_from(terms) + COLLECT_WITHIN + timedelta(days=1))


def choice_until(terms):
    """When the Buyer's choice to cancel or collect an unchosen Delivery
    closes, or None if it was never offered."""
    if terms.unchosen_offered_at is None:
        return None
    return terms.unchosen_offered_at + ANSWER_WITHIN


def local(at):
    return f"{timezone.localtime(at):%Y-%m-%d %H:%M}"


def last_day(at):
    """The last Manila day before ``at`` (a day's start)."""
    return f"{timezone.localdate(at - timedelta(microseconds=1)):%Y-%m-%d}"


def is_open_delivery(terms):
    return (
        terms.status == Status.ACCEPTED
        and terms.fulfilment == Fulfilment.MOVER
        and terms.unchosen_offered_at is None
        and terms.order.deleted_at is None
    )


def held(action, code, text):
    return AvailableAction(action, available=False, reason=Reason(code, text))


def free_until_parts(terms, verb):
    """The deadline and Strike of pulling out of an Accepted Order: free
    until 24 hours before its Pickup Date (ticket 42)."""
    until = strike_free_until(terms)
    if until is None:
        return {}
    return {
        "deadline": Deadline(FREE_UNTIL, until),
        "consequence": Consequence(
            STRIKE, f"{verb} from {local(until)} gives you a Strike."
        ),
    }


# ---- The Buyer ----


def buyer_withdraw(terms, viewer, facts, now):
    if terms.status not in (Status.PROPOSED, Status.ACCEPTED):
        return Refused("Only a Proposed or Accepted Order can be withdrawn.")
    if terms.status == Status.PROPOSED:
        return AvailableAction("withdraw")
    return AvailableAction("withdraw", **free_until_parts(terms, "Withdrawing"))


def buyer_unchosen_choice(terms, viewer, facts, now):
    if (
        terms.status != Status.ACCEPTED
        or terms.fulfilment != Fulfilment.MOVER
        or terms.unchosen_offered_at is None
    ):
        return Refused("This Order has no cancel or Buyer Pickup choice.")
    if facts.delivery_mover_id is not None:
        return Refused("A Mover has since chosen this Delivery.")
    until = choice_until(terms)
    return AvailableAction(
        "unchosen_choice",
        deadline=Deadline(CHOICE_UNTIL, until),
        consequence=Consequence(
            CANCELLED,
            f"Unanswered by {local(until)}, the Order is cancelled for you, free "
            "and with no Strike.",
        ),
    )


def buyer_collect(terms, viewer, facts, now):
    """Collecting a Buyer Pickup at the Farm. There is no endpoint: the
    Farmer marks it collected. Listed for its deadline."""
    if terms.status != Status.ACCEPTED or terms.fulfilment != Fulfilment.BUYER_PICKUP:
        return Refused("Only an Accepted Buyer Pickup can be collected.")
    until = collect_by(terms)
    return AvailableAction(
        "collect",
        deadline=Deadline(COLLECT_BY, until),
        consequence=Consequence(
            LAPSES,
            f"Not collected by {last_day(until)}, the Order lapses and you get a "
            "Strike.",
        ),
    )


def buyer_pay(terms, viewer, facts, now):
    if facts.paid:
        return Refused("This Order is already paid.")
    if terms.status == Status.UNPAID:
        return Refused("Staff closed this Order as Unpaid; it can no longer be paid.")
    # Paid on receipt: a delivered Order once it has arrived (ticket 40), a
    # Buyer Pickup once the Buyer has collected it (ticket 39).
    if not asked_to_pay(terms):
        if terms.fulfilment_rules.delivered:
            return Refused("A delivered Order is paid once it has arrived.")
        return Refused(
            "A Buyer Pickup is paid once you have collected it and the "
            "Farmer has marked it Picked Up."
        )
    if problem_open(terms):
        return Refused(
            "You reported a problem with this Order; Staff will settle it before "
            "you pay."
        )
    until = pay_by(terms)
    consequence = None
    if terms.payment_overdue_at is None:
        consequence = Consequence(
            LATE_STRIKE, f"Not paid by {local(until)}, it gives you a Strike."
        )
    return AvailableAction(
        "pay", deadline=Deadline(PAY_BY, until), consequence=consequence
    )


def buyer_report_problem(terms, viewer, facts, now):
    if terms.problem_reported_at:
        return Refused("A problem was already reported for this Order.")
    if not asked_to_pay(terms):
        return Refused(
            "You can report a problem once you are asked to pay for the Order."
        )
    # Open even once the 24 hours ran out (decision of 2026-12-17): a late
    # Payment Strike already given stays.
    if payment_in_progress(facts, now):
        return held(
            "report_problem",
            PAYMENT_IN_PROGRESS_REASON,
            "Your Payment for this Order is in progress. Report a problem only "
            "if it fails.",
        )
    return AvailableAction("report_problem")


def photo(terms, viewer, facts, now):
    if not terms.arrival_photo_key:
        return Refused("No arrival photo yet.", 404)
    return AvailableAction("photo")


# ---- The Farmer ----


def farmer_accept(terms, viewer, facts, now):
    if terms.status != Status.PROPOSED:
        return Refused("Only a proposed Order can be accepted.")
    return AvailableAction("accept")


def farmer_decline(terms, viewer, facts, now):
    if terms.status != Status.PROPOSED:
        return Refused("Only a proposed Order can be declined.")
    return AvailableAction("decline")


def farmer_picked_up(terms, viewer, facts, now):
    """The Farmer sets off with an Order they deliver themselves."""
    if terms.fulfilment != Fulfilment.FARMER_DELIVERS:
        return Refused("Order not found.", 404)
    if terms.status != Status.ACCEPTED:
        return Refused("Only an Accepted Order can be marked Picked Up.")
    return AvailableAction("picked_up")


def farmer_collected(terms, viewer, facts, now):
    """The Buyer collected a Buyer Pickup, as the Farmer marks it."""
    if terms.fulfilment != Fulfilment.BUYER_PICKUP or terms.status != Status.ACCEPTED:
        return Refused("Only an Accepted Buyer Pickup can be marked Picked Up.")
    until = collect_by(terms)
    return AvailableAction(
        "collected",
        deadline=Deadline(COLLECT_BY, until),
        consequence=Consequence(
            LAPSES, f"Not collected by {last_day(until)}, the Order lapses."
        ),
    )


def farmer_arrived(terms, viewer, facts, now):
    if terms.fulfilment != Fulfilment.FARMER_DELIVERS:
        return Refused("Order not found.", 404)
    if terms.status != Status.PICKED_UP:
        return Refused("Only a Picked Up Order can be marked Arrived.")
    return AvailableAction("arrived")


# ---- The Mover ----


def carries(viewer, facts):
    """True while the viewing Mover holds the Order's Delivery."""
    return viewer.mover_id is not None and facts.delivery_mover_id == viewer.mover_id


# What choosing an Order that isn't open answers; also a Delivery hidden
# from the Mover by a Block (business blocks ticket 02).
NOT_AN_OPEN_DELIVERY = "This is not an Open Delivery."


def mover_choose(terms, viewer, facts, now):
    if not is_open_delivery(terms):
        return Refused(NOT_AN_OPEN_DELIVERY, 404)
    if facts.delivery_mover_id is not None:
        return Refused("Another Mover has already chosen this Delivery.")
    # Choosing is a New Commitment: it waits with the gate's reason.
    if viewer.waits is not None:
        return held("choose", viewer.waits.code, viewer.waits.text)
    return AvailableAction("choose")


NOT_FOR_A_TRIP = (
    "Each order must be a Delivery you chose that is not picked up or on a Trip yet."
)


def mover_add_to_trip(terms, viewer, facts, now):
    if (
        not carries(viewer, facts)
        or terms.status != Status.ACCEPTED
        or facts.delivery_trip_id is not None
    ):
        return Refused(NOT_FOR_A_TRIP, 400, "order_ids")
    # Planning a Trip is a New Commitment: it waits with the gate's reason.
    if viewer.waits is not None:
        return held("add_to_trip", viewer.waits.code, viewer.waits.text)
    return AvailableAction("add_to_trip")


def mover_picked_up(terms, viewer, facts, now):
    if not carries(viewer, facts):
        return Refused("Not found.", 404)
    if facts.delivery_trip_id is None:
        return Refused("Put this Delivery on a Trip first.")
    if terms.status != Status.ACCEPTED:
        return Refused("Only an Accepted Order can be marked Picked Up.")
    return AvailableAction("picked_up")


def mover_arrived(terms, viewer, facts, now):
    if not carries(viewer, facts):
        return Refused("Not found.", 404)
    if terms.status != Status.PICKED_UP:
        return Refused("Only a Picked Up Order can be marked Arrived.")
    return AvailableAction("arrived")


def mover_give_back(terms, viewer, facts, now):
    if not carries(viewer, facts):
        return Refused("Delivery not found.", 404)
    if terms.status != Status.ACCEPTED:
        return Refused("A Delivery can't be released once it is picked up.")
    return AvailableAction("give_back", **free_until_parts(terms, "Giving it back"))


def mover_photo(terms, viewer, facts, now):
    if not carries(viewer, facts):
        return Refused("Not found.", 404)
    return photo(terms, viewer, facts, now)


# ---- Staff ----


def staff_settle_problem(terms, viewer, facts, now):
    if terms.status != awaiting_status(terms) or not problem_open(terms):
        return Refused(
            "Only an Order with a reported problem waiting for Staff can be settled."
        )
    return AvailableAction("settle_problem")


def staff_lift_block(terms, viewer, facts, now):
    if not viewer.can_lift_block:
        return Refused("You may not lift a Buyer's Unpaid block.")
    if terms.status != Status.UNPAID:
        return Refused("Only an Order closed as Unpaid blocks its Buyer.")
    if terms.unpaid_block_lifted_at is not None:
        return Refused("The block on this Buyer was already lifted.")
    return AvailableAction("lift_block")


def staff_close_unpaid(terms, viewer, facts, now):
    if terms.status != awaiting_status(terms) or terms.payment_overdue_at is None:
        return Refused("Only an Order whose Payment is overdue can be closed.")
    if problem_open(terms):
        return Refused("A reported problem is settled first.")
    if payment_in_progress(facts, now):
        return held(
            "close_unpaid",
            PAYMENT_IN_PROGRESS_REASON,
            "The Buyer started a Payment for this Order; wait for it to clear or "
            "fail before closing the Order.",
        )
    return AvailableAction("close_unpaid")


def staff_record_no_show(terms, viewer, facts, now):
    if facts.delivery_mover_id is None or terms.status != Status.ACCEPTED:
        return Refused(
            "Only a chosen Delivery that is not yet picked up can be a no-show."
        )
    return AvailableAction("record_no_show")


def staff_cancel(terms, viewer, facts, now):
    if terms.status not in CANCELLABLE:
        return Refused("Only an Order not yet Completed can be cancelled.")
    # It may still clear, which completes the Order, and cancelling must move
    # no money. A checkout abandoned for over an hour doesn't stop Staff.
    if payment_in_progress(facts, now):
        return held(
            "cancel",
            PAYMENT_IN_PROGRESS_REASON,
            "The Buyer's Payment is in progress at the gateway. Cancel once it "
            "has failed; if it clears, the Order is Completed.",
        )
    return AvailableAction("cancel")


RULES = {
    BUYER: {
        "withdraw": buyer_withdraw,
        "unchosen_choice": buyer_unchosen_choice,
        "collect": buyer_collect,
        "pay": buyer_pay,
        "report_problem": buyer_report_problem,
        "photo": photo,
    },
    FARMER: {
        "accept": farmer_accept,
        "decline": farmer_decline,
        "picked_up": farmer_picked_up,
        "collected": farmer_collected,
        "arrived": farmer_arrived,
        "photo": photo,
    },
    MOVER: {
        "choose": mover_choose,
        "add_to_trip": mover_add_to_trip,
        "picked_up": mover_picked_up,
        "arrived": mover_arrived,
        "give_back": mover_give_back,
        "photo": mover_photo,
    },
    STAFF: {
        "settle_problem": staff_settle_problem,
        "lift_block": staff_lift_block,
        "close_unpaid": staff_close_unpaid,
        "record_no_show": staff_record_no_show,
        "cancel": staff_cancel,
    },
}


def decide(terms, viewer, action, now, facts=NO_FACTS):
    """The rule for one action: an AvailableAction (``available`` False when
    briefly out of reach), or Refused."""
    return RULES[viewer.role][action](terms, viewer, facts, now)


def available_actions(terms, viewer, now, facts=NO_FACTS):
    """The viewer's Available Actions on the Order, in their screen order."""
    found = []
    for action in ACTIONS[viewer.role]:
        result = decide(terms, viewer, action, now, facts)
        if isinstance(result, AvailableAction):
            found.append(result)
    return found


def actions_data(terms, viewer, now, facts=NO_FACTS):
    """``available_actions`` as the APIs send them."""
    return [item.data() for item in available_actions(terms, viewer, now, facts)]


def require(terms, viewer, action, now, facts=NO_FACTS):
    """Return the AvailableAction if the viewer may take it now, else raise
    the OrderFlowError the transition answers with."""
    result = decide(terms, viewer, action, now, facts)
    if isinstance(result, Refused):
        raise OrderFlowError(result.message, result.status_code, result.field)
    if not result.available:
        raise OrderFlowError(result.reason.text)
    return result


# ---- Loading the Facts ----


def facts_by_order(order_ids):
    """{order_id: Facts} for many Orders in three queries."""

    order_ids = list(order_ids)
    if not order_ids:
        return {}
    started = {}
    for order_id, created_at in Payment.objects.filter(
        order_id__in=order_ids, status=Payment.Status.PENDING
    ).values_list("order_id", "created_at"):
        if order_id not in started or created_at > started[order_id]:
            started[order_id] = created_at
    paid = set(
        Payment.objects.filter(
            order_id__in=order_ids, status=Payment.Status.SUCCEEDED
        ).values_list("order_id", flat=True)
    )
    deliveries = {
        order_id: (mover_id, trip_id)
        for order_id, mover_id, trip_id in Delivery.objects.active()
        .filter(order_id__in=order_ids)
        .values_list("order_id", "mover_id", "trip_id")
    }
    return {
        order_id: Facts(
            payment_started_at=started.get(order_id),
            paid=order_id in paid,
            delivery_mover_id=deliveries.get(order_id, (None, None))[0],
            delivery_trip_id=deliveries.get(order_id, (None, None))[1],
        )
        for order_id in order_ids
    }


def facts_for(terms):
    return facts_by_order([terms.order_id])[terms.order_id]


def buyer_viewer():
    return Viewer(BUYER)


def farmer_viewer():
    return Viewer(FARMER)


def mover_viewer(mover, user=None, now=None):
    """The Mover viewing, with why its Manager's New Commitments wait, as the
    New Commitment gate answers (for a Mover, only Ratings Due holds them:
    choosing and planning a Trip wait for the same thing)."""

    user = user or mover.user
    refused = refusal(user, CHOOSE_DELIVERY, now)
    waits = Reason(refused.code, refused.message) if refused else None
    return Viewer(MOVER, mover_id=mover.pk, waits=waits)


def staff_viewer(can_lift_block=False):
    return Viewer(STAFF, can_lift_block=can_lift_block)
