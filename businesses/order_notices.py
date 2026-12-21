"""Order notices: who is told what of each Order event (architecture ticket
06; see GLOSSARY.md: Text, SMS-only Account, Message Catalogue).

``EVENTS`` is the one table. For each Order event it says which parties are
told (the Buyer, the Farmer, the Mover, meaning whoever carries the Order
for a Mover), under which notification kind, and which Text, if any, each
party is sent. The in-app title and body of a party's notice are the
message catalogue's ``notice.<event>.<party>.title`` and ``.body``
(``shared/sms_catalogue.IN_APP``, English only for now); push shows the
same words (ADR 0010). Whether a Text is on by default is the SMS Setting's
(``shared/sms_notifications.SMS_KINDS``): every kind is on for an SMS-only
Account.

The Order code only names the event and hands over who is told and the
facts of the moment, inside the transaction that makes the change::

    tell(OrderEvent.CLOSED_UNPAID, terms, buyer=..., farmer=..., mover=...)

``tell`` fills the wording from those facts there and then, the Text's
values too: nothing reads the Order again after commit (Q36), and the SMS
channel in ``shared`` sends what it is handed.
"""

import string
from collections.abc import Callable
from dataclasses import dataclass

from django.utils import timezone

from shared.notifications import Kind, notify
from shared.sms_catalogue import CATALOGUE, IN_APP, render_in_app
from shared.sms_notifications import money, weight

from .models import BuyerStrike, OrderTerms, Rating
from .order_core import crop_label, full_total, payment_total, produce_total
from .party_names import OrderNames, cap, possessive
from .strikes import strike_notice

Party = Rating.Party
BUYER, FARMER, MOVER = Party.BUYER.value, Party.FARMER.value, Party.MOVER.value
PARTIES = (BUYER, FARMER, MOVER)


class OrderEvent:
    """The Order events the Order code raises, by name."""

    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    COLLECTED = "collected"
    PICKED_UP = "picked_up"
    ARRIVED = "arrived"
    COMPLETED = "completed"
    WITHDRAWN = "withdrawn"
    CANCELLED = "cancelled"
    CANCELLED_UNCHOSEN = "cancelled_unchosen"
    CANCELLED_UNANSWERED = "cancelled_unanswered"
    CLOSED_UNPAID = "closed_unpaid"
    LAPSED = "lapsed"
    SWITCHED_TO_PICKUP = "switched_to_pickup"
    PREORDER_SHORT = "preorder_short"
    PAYMENT_REMINDER = "payment_reminder"
    PAYMENT_OVERDUE = "payment_overdue"
    PROBLEM_REPORTED = "problem_reported"
    PROBLEM_SETTLED = "problem_settled"
    PROBLEM_SETTLED_AT_NOTHING = "problem_settled_at_nothing"
    DELIVERY_CHOSEN = "delivery_chosen"
    DELIVERY_GIVEN_BACK = "delivery_given_back"
    NO_MOVER_CHOSE = "no_mover_chose"
    NO_SHOW_STRIKE = "no_show_strike"
    SHARED_PICKUP_SUGGESTED = "shared_pickup_suggested"
    RATE_REQUESTED = "rate_requested"
    RATING_DUE = "rating_due"


# ---- Values: what the wording may name ----


def _pickup(terms):
    return f"{terms.pickup_date:%Y-%m-%d}" if terms.pickup_date else ""


# Every in-app value an event may use, from the Order at the moment of the
# event. Names are as each reader sees them: "{Buyer}" starts a sentence,
# "{Buyer_s}" is "Reyes Grocery's" (UI refresh ticket 19).
APP_VALUES = {
    "order": lambda c: c.terms.order_id,
    "kg": lambda c: c.terms.quantity_kg,
    "crop": lambda c: crop_label(c.terms),
    "price": lambda c: c.terms.agreed_price_per_kg,
    "amount": lambda c: payment_total(c.terms),
    "full": lambda c: full_total(c.terms),
    "fee": lambda c: c.terms.delivery_fee,
    "pickup": lambda c: _pickup(c.terms),
    "buyer": lambda c: c.names.buyer,
    "Buyer": lambda c: cap(c.names.buyer),
    "Buyer_s": lambda c: cap(possessive(c.names.buyer)),
    "farmer": lambda c: c.names.farmer,
    "Farmer": lambda c: cap(c.names.farmer),
    "farm": lambda c: c.names.farm_name or "the Farm",
    "mover": lambda c: c.names.mover,
    "Mover": lambda c: cap(c.names.mover),
}

# Every Text value, as the SMS catalogue writes them (ADR 0008).
SMS_VALUES = {
    "order": lambda c: c.terms.order_id,
    "kg": lambda c: weight(c.terms.quantity_kg),
    "crop": lambda c: crop_label(c.terms),
    "price": lambda c: money(c.terms.agreed_price_per_kg),
    "amount": lambda c: money(payment_total(c.terms)),
    "full": lambda c: money(full_total(c.terms)),
    "fee": lambda c: money(c.terms.delivery_fee),
    "date": lambda c: f"{c.terms.pickup_date:%m/%d}" if c.terms.pickup_date else "",
    "reason": lambda c: c.terms.decline_reason or "",
    "buyer": lambda c: c.names.buyer,
    "mover": lambda c: c.names.mover,
}


def placeholders(template):
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


class _Moment:
    """One event's Order, names and facts, with each value worked out once,
    and only if some wording asks for it."""

    def __init__(self, terms, facts):
        self.terms = terms
        self.facts = facts
        self.names = OrderNames(terms, mover=facts.get("mover_company"))
        self._app = {}
        self._sms = {}

    def app(self, name):
        if name not in self._app:
            self._app[name] = APP_VALUES[name](self)
        return self._app[name]

    def sms(self, name):
        if name not in self._sms:
            self._sms[name] = SMS_VALUES[name](self)
        return self._sms[name]

    def part(self, message_id, **values):
        """An in-app part (``notice.part.*``) with ``values``, the rest from
        the Order."""
        names = placeholders(IN_APP["en"][message_id]) - set(values)
        values.update({name: self.app(name) for name in names})
        return render_in_app(message_id, **values)


# ---- What each event adds ----


def _accepted(m):
    delivered = m.terms.fulfilment_rules.delivered
    part = "pay_once_arrived" if delivered else "pay_once_collected"
    return {"to_pay": m.part(f"notice.part.{part}")}, {}


def _declined(m):
    reason = m.terms.decline_reason
    because = m.part("notice.part.reason", reason=reason) if reason else ""
    return {"because": because}, {}


def _carried(m):
    """Whoever carries the Order, by name: the Farmer delivering it, or its
    Mover."""
    name = m.names.farmer_person if m.facts["carrier"] == FARMER else m.names.mover
    return {"Carrier": cap(name)}, {}


def _cancelled(m):
    strike = m.facts.get("strike")
    strike_part = ""
    if strike is not None:
        strike_part = m.part(
            "notice.part.staff_strike", strike_notice=strike_notice(strike.reason)
        )
    no_fee = m.part("notice.part.no_fee") if m.facts.get("was_picked_up") else ""
    return {"strike": strike_part, "no_fee": no_fee}, {}


def _lapsed(m):
    since = "since_switch" if m.terms.switched_to_pickup_at else "since_pickup_date"
    return {
        "since": m.part(f"notice.part.{since}"),
        "strike_notice": strike_notice(BuyerStrike.Reason.UNCOLLECTED_PICKUP),
    }, {}


def _switched(m):
    return {"old_fee": m.facts["old_fee"]}, {}


def _preorder_short(m):
    """The Farmer hears of every Preorder the harvest can't cover at once
    (``short``); each Buyer of their own."""
    short = m.facts.get("short") or []
    lines = "\n".join(
        m.part(
            "notice.part.preorder_short_line",
            order=terms.order_id,
            short=terms.quantity_kg - terms.preorder_taken_kg,
            kg=terms.quantity_kg,
        )
        for terms in short
    )
    taken = m.terms.preorder_taken_kg
    return (
        {"lines": lines, "taken": taken},
        {
            "items": ", ".join(str(terms.order_id) for terms in short),
            "taken": weight(taken),
        },
    )


def _preorder_short_data(m):
    short = m.facts.get("short")
    if not short:
        return None
    return {"crop_id": m.terms.crop_id, "order_ids": [t.order_id for t in short]}


def _payment_reminder(m):
    due = timezone.localtime(m.facts["pay_by"])
    return {"pay_by": f"{due:%Y-%m-%d %H:%M}"}, {}


def _payment_overdue(m):
    return {"strike_notice": strike_notice(BuyerStrike.Reason.LATE_PAYMENT)}, {}


PROBLEM_PARTS = {
    OrderTerms.Problem.SHORT: "notice.part.problem_short",
    OrderTerms.Problem.DAMAGED: "notice.part.problem_damaged",
    OrderTerms.Problem.WRONG: "notice.part.problem_wrong",
}


def _problem_reported(m):
    return {"problem": m.part(PROBLEM_PARTS[m.terms.problem_kind])}, {}


def _problem_settled(m):
    """What the Buyer now pays, by when, and each Payout. ``farmer_carried``:
    the Farmer delivered it, so their notice names both Payouts."""
    terms = m.terms
    produce_payout = produce_total(terms) - terms.farmer_shortfall
    fee_payout = terms.delivery_fee - terms.delivery_fee_shortfall
    produce_line = m.part(
        "notice.part.produce_payout",
        payout=produce_payout,
        less=terms.farmer_shortfall,
    )
    fee = {"payout": fee_payout, "less": terms.delivery_fee_shortfall}
    farmer_total = produce_payout
    farmer_payouts = produce_line
    if m.facts.get("farmer_carried"):
        farmer_total += fee_payout
        farmer_payouts = m.part(
            "notice.part.produce_and_fee_payouts", produce_payout=produce_line, **fee
        )
    deadline = timezone.localtime(m.facts["pay_by"])
    return (
        {
            "pay_by": f"{deadline:%Y-%m-%d %H:%M}",
            "farmer_payouts": farmer_payouts,
            "mover_payouts": m.part("notice.part.fee_payout", **fee),
        },
        {"farmer_payout": money(farmer_total), "fee_payout": money(fee_payout)},
    )


def _given_back(m):
    name = m.facts["released_mover"].mover_name
    return {"released": name}, {"released": name}


def _no_show(m):
    return {"strike_notice": strike_notice(m.facts["strike"].reason)}, {}


def _no_show_data(m):
    return {"strike_id": m.facts["strike"].pk, "order_id": m.terms.order_id}


def _day(day):
    """'Dec 27'."""
    return f"{day:%b} {day.day}"


def _shared_pickup(m):
    """The nudge gives counts only, never which Farms (capstone ticket 28)."""
    pool = m.facts["pool"]
    farms = pool["nearby_farms"]
    if farms == 1:
        nearby = m.part("notice.part.one_nearby_farm")
    else:
        nearby = m.part("notice.part.nearby_farms", farms=farms)
    start, end = pool["window_start"], pool["window_end"]
    if start == end:
        when = m.part("notice.part.on_day", start=_day(start))
    else:
        when = m.part("notice.part.between_days", start=_day(start), end=_day(end))
    area = pool["dropoff_area"] or {}
    parts = area.get("municipality_city"), area.get("province")
    place = ", ".join(part for part in parts if part) or m.part("notice.part.same_town")
    return {
        "nearby": nearby,
        "pool_kg": format(pool["total_kg"].normalize(), "f"),
        "place": place,
        "when": when,
    }, {}


def _rate(m):
    """The last day to rate (capstone tickets 37 and 40), month first in a
    Text."""
    day = m.facts["rate_by"]
    return {"rate_by": _day(day)}, {"date": f"{day:%m/%d}"}


def _rate_data(m):
    return {
        "order_id": m.terms.order_id,
        "version": 3,
        "rate_by": m.facts["rate_by"].isoformat(),
    }


# ---- The table ----


@dataclass(frozen=True)
class Notice:
    """One party's notice of an event: its notification kind, and the Text
    sent (an SMS catalogue id), if any. ``name`` is the Text value its
    ``{name}`` stands for."""

    kind: str
    text: str | None = None
    name: str = ""


@dataclass(frozen=True)
class Event:
    """An Order event: who is told (``notices``, by party), and what its
    facts add to the Order's values: ``extras`` (in-app) and ``sms_extras``,
    worked out by ``values``. ``data`` gives the notifications' data when
    it is not ``{"order_id": ..., "version": 3}``."""

    label: str
    notices: dict
    extras: tuple = ()
    sms_extras: tuple = ()
    values: Callable | None = None
    data: Callable | None = None

    @property
    def provides(self):
        return frozenset(APP_VALUES) | frozenset(self.extras)

    @property
    def provides_sms(self):
        return frozenset(SMS_VALUES) | frozenset(self.sms_extras)


def _each(parties, kind, text=None, name=""):
    return {party: Notice(kind, text, name) for party in parties}


E = OrderEvent
EVENTS = {
    E.PROPOSED: Event(
        "A Buyer proposes an Order",
        _each((FARMER,), Kind.ORDER_PROPOSED, "order.proposed", "buyer"),
    ),
    E.ACCEPTED: Event(
        "The Farmer accepts an Order",
        _each((BUYER,), Kind.ORDER_ACCEPTED, "order.accepted"),
        ("to_pay",),
        values=_accepted,
    ),
    E.DECLINED: Event(
        "The Farmer declines an Order",
        _each((BUYER,), Kind.ORDER_DECLINED, "order.declined"),
        ("because",),
        values=_declined,
    ),
    E.COLLECTED: Event(
        "The Buyer collected a Buyer Pickup: pay for it",
        _each((BUYER,), Kind.ORDER_PAYMENT_REQUESTED, "order.payment_requested"),
    ),
    E.PICKED_UP: Event(
        "Whoever carries the Order picked it up at the Farm",
        _each((BUYER, FARMER), Kind.ORDER_PICKED_UP, "order.picked_up"),
        ("Carrier",),
        values=_carried,
    ),
    E.ARRIVED: Event(
        "A delivered Order arrived: pay for it",
        _each((BUYER,), Kind.ORDER_PAYMENT_REQUESTED, "order.payment_requested"),
        ("Carrier",),
        values=_carried,
    ),
    E.COMPLETED: Event(
        "An Order is Completed",
        _each(PARTIES, Kind.ORDER_COMPLETED, "order.completed"),
    ),
    E.WITHDRAWN: Event(
        "The Buyer withdraws an Order",
        _each((FARMER, MOVER), Kind.ORDER_WITHDRAWN, "order.withdrawn"),
    ),
    E.CANCELLED: Event(
        "Staff cancel an Order",
        _each(PARTIES, Kind.ORDER_CANCELLED, "order.cancelled"),
        ("strike", "no_fee"),
        values=_cancelled,
    ),
    E.CANCELLED_UNCHOSEN: Event(
        "The Buyer cancels a Delivery no Mover chose",
        _each((BUYER, FARMER), Kind.ORDER_CANCELLED, "order.cancelled"),
    ),
    E.CANCELLED_UNANSWERED: Event(
        "No Mover chose the Delivery and the Buyer didn't answer: cancelled",
        _each((BUYER, FARMER), Kind.ORDER_CANCELLED, "order.cancelled"),
    ),
    E.CLOSED_UNPAID: Event(
        "Staff close an overdue Order as Unpaid",
        {
            BUYER: Notice(Kind.ORDER_UNPAID, "order.unpaid"),
            **_each(
                (FARMER, MOVER), Kind.ORDER_UNPAID, "order.unpaid_no_payout", "buyer"
            ),
        },
    ),
    E.LAPSED: Event(
        "A Buyer Pickup was not collected within 3 days: lapsed",
        {
            BUYER: Notice(Kind.ORDER_LAPSED, "order.lapsed"),
            FARMER: Notice(Kind.ORDER_LAPSED, "order.lapsed_farmer", "buyer"),
        },
        ("since", "strike_notice"),
        values=_lapsed,
    ),
    E.SWITCHED_TO_PICKUP: Event(
        "No Mover chose the Delivery: the Buyer collects it instead",
        {
            # The Buyer chose it in the app; the Farmer may answer by text.
            BUYER: Notice(Kind.DELIVERY_UNCHOSEN),
            FARMER: Notice(Kind.DELIVERY_UNCHOSEN, "delivery.unchosen_pickup", "buyer"),
        },
        ("old_fee",),
        values=_switched,
    ),
    E.PREORDER_SHORT: Event(
        "A harvest is short of its accepted Preorders",
        {
            BUYER: Notice(Kind.PREORDER_SHORT, "preorder.short_buyer"),
            FARMER: Notice(Kind.PREORDER_SHORT, "preorder.short"),
        },
        ("lines", "taken"),
        ("items", "taken"),
        values=_preorder_short,
        data=_preorder_short_data,
    ),
    E.PAYMENT_REMINDER: Event(
        "4 hours left to pay",
        _each((BUYER,), Kind.ORDER_PAYMENT_REMINDER),
        ("pay_by",),
        values=_payment_reminder,
    ),
    E.PAYMENT_OVERDUE: Event(
        "The 24 hours to pay ran out",
        _each((BUYER,), Kind.ORDER_PAYMENT_OVERDUE),
        ("strike_notice",),
        values=_payment_overdue,
    ),
    E.PROBLEM_REPORTED: Event(
        "The Buyer reports a Problem",
        _each((FARMER, MOVER), Kind.ORDER_PROBLEM, "order.problem", "buyer"),
        ("problem",),
        values=_problem_reported,
    ),
    E.PROBLEM_SETTLED: Event(
        "Staff settle a Problem: the Buyer pays less",
        {
            BUYER: Notice(Kind.ORDER_PROBLEM_SETTLED, "order.problem_settled"),
            FARMER: Notice(
                Kind.ORDER_PROBLEM_SETTLED, "order.problem_settled_farmer", "buyer"
            ),
            MOVER: Notice(
                Kind.ORDER_PROBLEM_SETTLED, "order.problem_settled_mover", "buyer"
            ),
        },
        ("pay_by", "farmer_payouts", "mover_payouts"),
        ("farmer_payout", "fee_payout"),
        values=_problem_settled,
    ),
    E.PROBLEM_SETTLED_AT_NOTHING: Event(
        "Staff settle a Problem at nothing: the Order is Completed",
        {
            BUYER: Notice(Kind.ORDER_PROBLEM_SETTLED, "order.problem_settled_free"),
            **_each(
                (FARMER, MOVER),
                Kind.ORDER_PROBLEM_SETTLED,
                "order.problem_settled_no_payout",
                "buyer",
            ),
        },
    ),
    E.DELIVERY_CHOSEN: Event(
        "A Mover chooses the Delivery",
        _each((BUYER, FARMER), Kind.DELIVERY_CHOSEN, "delivery.chosen", "mover"),
    ),
    E.DELIVERY_GIVEN_BACK: Event(
        "The Mover gives the Delivery back (or Staff record a no-show)",
        _each((BUYER, FARMER), Kind.DELIVERY_RELEASED, "delivery.released", "released"),
        ("released",),
        ("released",),
        values=_given_back,
    ),
    E.NO_MOVER_CHOSE: Event(
        "No Mover chose the Delivery by its Pickup Date",
        {
            BUYER: Notice(Kind.DELIVERY_UNCHOSEN, "delivery.unchosen"),
            FARMER: Notice(Kind.DELIVERY_UNCHOSEN, "delivery.unchosen_farmer", "buyer"),
        },
    ),
    E.NO_SHOW_STRIKE: Event(
        "Staff record a Mover's no-show Strike",
        _each((MOVER,), Kind.STRIKE_RECORDED),
        ("strike_notice",),
        values=_no_show,
        data=_no_show_data,
    ),
    E.SHARED_PICKUP_SUGGESTED: Event(
        "Nearby Farms ship the same way: share the pickup?",
        _each(
            (FARMER,),
            Kind.ORDER_SHARED_PICKUP_SUGGESTED,
            "order.shared_pickup_suggested",
        ),
        ("nearby", "pool_kg", "place", "when"),
        values=_shared_pickup,
    ),
    E.RATE_REQUESTED: Event(
        "An Order is Completed: rate the others",
        {
            BUYER: Notice(Kind.ORDER_RATE_REQUESTED),
            FARMER: Notice(Kind.ORDER_RATE_REQUESTED, "order.rate_requested"),
            MOVER: Notice(Kind.ORDER_RATE_REQUESTED),
        },
        ("rate_by",),
        ("date",),
        values=_rate,
        data=_rate_data,
    ),
    E.RATING_DUE: Event(
        "Day 3 with a Rating still to give",
        {
            BUYER: Notice(Kind.RATING_DUE),
            FARMER: Notice(Kind.RATING_DUE, "rating.due"),
            MOVER: Notice(Kind.RATING_DUE),
        },
        ("rate_by",),
        ("date",),
        values=_rate,
        data=_rate_data,
    ),
}
del E


def app_message_ids(event, party):
    """The catalogue ids of a party's in-app title and body."""
    return f"notice.{event}.{party}.title", f"notice.{event}.{party}.body"


# ---- Telling ----


def _app_text(moment, message_id, extras):
    names = placeholders(IN_APP["en"][message_id])
    values = {
        name: extras[name] if name in extras else moment.app(name) for name in names
    }
    return render_in_app(message_id, **values)


def _text_values(moment, notice, extras):
    """The values of the party's Text, for its wording in every SMS
    language. ``{name}`` is the value ``notice.name`` says."""
    names = set()
    for messages in CATALOGUE.values():
        if notice.text in messages:
            names |= placeholders(messages[notice.text])

    def value(name):
        return extras[name] if name in extras else moment.sms(name)

    return {
        name: value(notice.name) if name == "name" else value(name) for name in names
    }


def tell(event, terms, *, buyer=None, farmer=None, mover=None, **facts):
    """Tell the parties given (their Accounts; None is skipped) of ``event``
    on the Order ``terms``, from the facts handed over. Call inside the
    event's transaction. ``mover`` is whoever carries it for a Mover (the
    Mover's Manager). Returns the notifications."""
    spec = EVENTS[event]
    moment = _Moment(terms, facts)
    extras, sms_extras = spec.values(moment) if spec.values else ({}, {})
    if set(extras) != set(spec.extras) or set(sms_extras) != set(spec.sms_extras):
        raise ValueError(f"Order event {event} gave other values than its table")
    data = (spec.data(moment) if spec.data else None) or {
        "order_id": terms.order_id,
        "version": 3,
    }
    sent = []
    for party, user in ((BUYER, buyer), (FARMER, farmer), (MOVER, mover)):
        if user is None:
            continue
        notice = spec.notices[party]
        title_id, body_id = app_message_ids(event, party)
        text = None
        if notice.text is not None:
            text = (notice.text, _text_values(moment, notice, sms_extras))
        sent.append(
            notify(
                user,
                notice.kind,
                _app_text(moment, title_id, extras),
                _app_text(moment, body_id, extras),
                dict(data),
                text=text,
            )
        )
    return sent


def order_values(order_id):
    """An Order's Text values as it is now, for SMS Command replies (the
    Order's number, kg, crop, price, amount, Pickup Date, decline reason and
    party names), or None."""
    terms = (
        OrderTerms.objects.select_related(
            "crop__crop_type", "crop__farm", "listing", "order__buyer", "farmer"
        )
        .filter(order_id=order_id)
        .first()
    )
    if terms is None:
        return None
    moment = _Moment(terms, {})
    names = ("order", "kg", "crop", "price", "amount", "date", "reason")
    return {name: moment.sms(name) for name in (*names, "buyer", "mover")}
