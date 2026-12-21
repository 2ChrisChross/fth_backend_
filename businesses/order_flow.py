"""The Order lifecycle: the one module that moves a v3 Order from step to
step (architecture ticket 03; see GLOSSARY.md: Order, Order Status).

The Buyer pays on receipt (ADR 0005). A delivered Order (a Mover's or the
Farmer's) goes Proposed -> Accepted -> Picked Up -> Arrived (Payment
requested, ticket 40) -> Completed when the Payment clears. A Buyer Pickup
goes Proposed -> Accepted -> Picked Up (Payment requested, ticket 39) ->
Completed. Paying is the Buyer's only confirmation of receipt (ticket 41
removed the Paid step and the separate confirm); Staff settling a Problem at
nothing also completes it (``complete``, from ``problems``). An Order may
instead end Declined (Farmer), Withdrawn (Buyer, before pickup), Cancelled
(Staff; the Buyer of an unchosen Delivery; or the system when that Buyer
never answers), Lapsed (a Buyer Pickup never collected) or Unpaid (Staff,
once the Buyer's 24 hours to pay ran out). An Unpaid Order keeps its Buyer
from proposing until Staff lift the block: proposing is a New Commitment,
which asks ``new_commitments.gate``.

**Every Order Status change is made here, and only this module writes an
Order's history** (``_record``). Callers (the views, the SMS Commands, the
``process_order_deadlines`` sweeps, the Staff pages) only say who, which
Order and what. Each action takes ``now`` once (the clock's, if none is
given) and hands it to everything it asks: the Order policy, the Strike
module, Trip progress, the audit. Nothing inside reads the clock again, so a
test states the time instead of faking the clock.

**Every ending runs one checklist** (``_end``), in this order:

1. give back stock: produce that never left the Farm (the Order ends from
   Proposed or Accepted) goes back to its Crop;
2. free the Delivery: whoever was to carry it no longer does, and its Trip
   moves on without it (an Order closed Unpaid was carried, so its carrier
   stays on record and is told);
3. record the Order Status and its cause;
4. give the Buyer a Strike, if one is due;
5. audit it (``order_audit``);
6. tell the parties.

The six endings, ``withdraw``, ``cancel``, ``lapse_uncollected``,
``close_unpaid``, ``cancel_unanswered_offer`` and the Buyer cancelling an
unchosen Delivery (``choose_after_unchosen``), only state their ``Ending``:
who, why, and whether a Strike applies.

The switch to Buyer Pickup changes no Order Status but is an entry in the
Order's history (``OrderStatusChange.Kind.SWITCHED_TO_BUYER_PICKUP``).
Marking a Delivery on a Trip Picked Up or Arrived advances the Trip in the
same step (``movers.trip_progress.advance_trip_of``), wherever it is marked
from.

Stock is held only from acceptance. A Preorder has no stock to hold until
the Farmer enters the harvest; then it takes its quantity first (ticket 26).
Each transition asks the Order policy (``require``) under the Order's lock.
Rows are locked in one order (docs/ARCHITECTURE.md "Lock order"): the
Order's terms, its Payments, its Crop, its Delivery, then its Trip; the
checklist's order keeps it. What the Order modules share (the error, totals,
locking) is in ``order_core``, so this module imports ``completion`` at the
top (ticket 51).
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from farmers.freshness import crop_freshness, freshness
from farmers.models import Crop, MarketplaceListing
from movers.deliveries import release_delivery
from movers.models import Delivery
from movers.trip_progress import advance_trip_of
from payments.models import Payment
from payments.payouts import schedule_delivery_fee_payout
from shared.audit import log_staff_audit_change
from shared.models import Order, OrderItem
from shared.notifications import Kind, email_staff, notify

from .completion import farmer_and_carrier, who_carried
from .delivery_fees import (
    ATTRIBUTION,
    DeliveryFeeError,
    area,
    fee_for,
    pickup_address,
    quote,
)
from .eta import order_eta
from .models import BuyerStrike, OrderRequest, OrderStatusChange, OrderTerms
from .new_commitments import PROPOSE_ORDER, gate
from .order_audit import CausedBy, audit_order_ended
from .order_core import (
    OrderFlowError,
    crop_label,
    locked_terms,
    money,
    notify_order,
    payment_total,
    produce_total,
)

# Kept importable from here for the modules that read them (the Payment
# window, Buyer standing, Staff pages); they live in ``order_core`` so that
# the New Commitment gate can ask them (architecture ticket 02).
from .order_core import awaiting_payment as awaiting_payment
from .order_core import in_awaiting_status as in_awaiting_status
from .order_core import unpaid_blocks as unpaid_blocks
from .order_policy import (
    BUYER,
    FARMER,
    STAFF,
    Viewer,
    awaiting_status,
    facts_for,
    pay_by,
    problem_open,
    require,
)
from .order_signals import delivery_opened
from .party_names import OrderNames, cap, first_name, person_name, possessive
from .ratings import ask_to_rate, summary_of_user_id
from .strikes import is_late, strike_buyer, strike_notice

Status = OrderTerms.Status
Role = OrderStatusChange.Role
# What an entry in the Order's history records (``Kind`` is the notices').
Entry = OrderStatusChange.Kind
Fulfilment = OrderTerms.Fulfilment
MAX_TOTAL = Decimal("10000000000")
# What the Buyer chooses when proposing (ticket 12).
DELIVERY = "delivery"
BUYER_PICKUP = OrderTerms.Fulfilment.BUYER_PICKUP.value
DELIVERY_CHOICES = (DELIVERY, BUYER_PICKUP)
# The Buyer's answers when no Mover chose the Delivery by its Pickup Date
# (ticket 45): cancel it, or collect it as a Buyer Pickup.
CANCEL = "cancel"
UNCHOSEN_CHOICES = (CANCEL, BUYER_PICKUP)
# The Buyer has ANSWER_WITHIN (2 days, ``order_policy``) after that offer
# to answer; then the Order is cancelled for them, free.
# Accepted Preorders on one Crop may take at most this share of the Farmer's
# expected harvest (ticket 11), to absorb normal estimation error.
PREORDER_CAP = Decimal("0.80")
# The Buyer has PAYMENT_WINDOW (24 hours, ``order_policy``) from the Payment
# request to pay (ticket 43), and to report a problem instead (ticket 44).
# Who may do what with an Order is decided in ``order_policy``; each
# transition here asks it through ``require`` (architecture ticket 01).
# Statuses in which an Order's quantity is committed to the Buyer. An Unpaid
# Order was delivered, so its quantity stays taken.
COMMITTED_STATUSES = (
    Status.ACCEPTED,
    Status.PICKED_UP,
    Status.ARRIVED,
    Status.COMPLETED,
    Status.UNPAID,
)
# An ending from these gives the stock back: the produce never left the Farm.
BEFORE_PICKUP = (Status.PROPOSED, Status.ACCEPTED)
# The causes the endings write in the Order's history (and audit).
NO_MOVER_CHOSE = "No Mover chose the Delivery"
UNCHOSEN_CANCELLED = "No Mover chose the Delivery; the Buyer cancelled it"
UNANSWERED = "The Buyer didn't answer within 2 days after no Mover chose it"
NOT_COLLECTED = "Not collected within 3 days after the Pickup Date"
NOT_COLLECTED_SWITCHED = "Not collected within 3 days after switching to Buyer Pickup"
# In an Ending's audit details: replaced by whether a Strike was given.
STRIKE_GIVEN = object()


@dataclass(frozen=True)
class Ended:
    """What the ending checklist did, for the notices and the caller."""

    before: str  # the Order Status it ended from
    strike: object  # the Buyer's Strike, or None
    mover_user: object  # the Mover's user, freed from its Delivery, or None


@dataclass(frozen=True)
class Ending:
    """How an Order ends: the Order Status it ends in, who or what ended it
    and why, and whether a Strike is due. ``_end`` does the rest."""

    status: str
    role: str  # who made the change, for the history (``Role``)
    caused_by: str  # for the audit (``CausedBy``)
    audit_action: str
    tell: Callable  # tell(terms, ended): the notices
    by: object = None  # the Account that ended it; None for Staff, the system
    note: str = ""  # its cause, in the Order's history
    strike: str | None = None  # the ``BuyerStrike.Reason`` due, if any
    strike_note: str = ""
    staff_user: object = None
    request: object = None
    # Added to the audit's new values; STRIKE_GIVEN says whether one was.
    details: dict = field(default_factory=dict)


def is_preorder_listing(listing):
    """True when the Listing's Crop has no harvested stock yet but the Farmer
    has given an expected quantity and a harvesting window."""
    calendar = listing.calendar
    crop = listing.crop
    return bool(
        calendar is not None
        and calendar.expected_quantity_kg
        and calendar.expected_quantity_kg > 0
        and calendar.harvesting_start
        and calendar.harvesting_end
        and not (crop.available_stock_kg and crop.available_stock_kg > 0)
    )


def orderable_listings(now=None):
    """Active Listings a Buyer can order from in v3: those with stock, plus
    Preorder Listings (no stock yet, an expected quantity and a harvest window).

    The v1/v2 listing feed (available_listings) is unchanged.
    """
    now = now or timezone.now()
    return (
        MarketplaceListing.objects.filter(
            is_active=1,
            crop__deleted_at__isnull=True,
            crop__farm__isnull=False,
            crop__farm__deleted_at__isnull=True,
            listing_price_per_kg__gte=0,
            calendar__isnull=False,
            calendar__crop_id=F("crop_id"),
        )
        .filter(Q(crop__expires_at__isnull=True) | Q(crop__expires_at__gt=now))
        .filter(
            Q(crop__available_stock_kg__gt=0)
            | Q(
                calendar__expected_quantity_kg__gt=0,
                calendar__harvesting_start__isnull=False,
                calendar__harvesting_end__isnull=False,
            )
        )
        .select_related(
            "crop",
            "crop__crop_type",
            "crop__farm__user",
            "crop__farm__address",
            "calendar__pickup_address",
        )
        .prefetch_related("crop__stage_photos")
    )


def preorder_room(listing, exclude_order_id=None):
    """How many kg of Preorders the Listing's Crop can still take."""
    committed = OrderTerms.objects.filter(
        crop_id=listing.crop_id, is_preorder=True, status__in=COMMITTED_STATUSES
    )
    if exclude_order_id is not None:
        committed = committed.exclude(order_id=exclude_order_id)
    taken = committed.aggregate(total=Sum("quantity_kg"))["total"] or Decimal("0")
    cap = money(listing.calendar.expected_quantity_kg * PREORDER_CAP)
    return max(cap - taken, Decimal("0"))


def fingerprint(listing_id, quantity_kg, agreed_price_per_kg, delivery_choice):
    payload = {
        "listing_id": listing_id,
        "quantity_kg": str(quantity_kg),
        "agreed_price_per_kg": str(agreed_price_per_kg),
        "delivery_choice": delivery_choice,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def hold_stock(terms, now=None):
    """Take the Order's quantity from its Crop's stock, unless its harvest is
    past at ``now``. Call inside a transaction."""
    crop = Crop.objects.select_for_update().get(pk=terms.crop_id)
    now = now or timezone.now()
    if (
        crop.deleted_at is not None
        or (crop.expires_at is not None and crop.expires_at <= now)
        or crop.available_stock_kg is None
        or crop.available_stock_kg < terms.quantity_kg
    ):
        raise OrderFlowError(
            "The Crop no longer has enough stock for this Order.", field="quantity_kg"
        )
    crop.available_stock_kg -= terms.quantity_kg
    crop.save(update_fields=["available_stock_kg"])
    terms.stock_held = True
    keep_freshness(terms, crop)
    if terms.is_preorder:
        terms.preorder_taken_kg = terms.quantity_kg


def keep_freshness(terms, crop):
    """The Order keeps the Freshness of the harvest its stock comes from."""
    terms.harvested_at = crop.harvested_at
    terms.expires_at = crop.expires_at


def order_freshness(terms):
    """The Order's Freshness: its held harvest's, or until stock is held, the
    Crop's current harvest's (capstone ticket 01)."""
    if terms.stock_held:
        return freshness(terms.harvested_at, terms.expires_at)
    return crop_freshness(terms.crop)


def is_harvested(crop):
    """True once the Farmer has entered harvested stock for the Crop."""
    return bool(crop.available_stock_kg and crop.available_stock_kg > 0)


def commit_preorder(terms, pickup_date):
    """Check a Preorder against the 80% cap and the harvesting window.

    No stock exists yet, so nothing is taken from the Crop; locking the Crop
    row makes concurrent acceptances on one Crop take turns.
    """
    Crop.objects.select_for_update().get(pk=terms.crop_id)
    listing = MarketplaceListing.objects.select_related("calendar").get(
        pk=terms.listing_id
    )
    calendar = listing.calendar
    if not (
        calendar
        and calendar.harvesting_start
        and calendar.harvesting_end
        and calendar.harvesting_start <= pickup_date <= calendar.harvesting_end
    ):
        raise OrderFlowError(
            "For a Preorder the pickup date must fall within the harvesting window.",
            400,
            "pickup_date",
        )
    if terms.quantity_kg > preorder_room(listing, exclude_order_id=terms.order_id):
        raise OrderFlowError(
            "Accepting this Preorder would take more than 80% of the expected harvest.",
            field="quantity_kg",
        )


def release_stock(terms):
    """Return held stock to the Crop. Safe to call when nothing is held.

    A Preorder returns only what was taken from the harvest for it, which is
    less than its quantity when the harvest fell short (ticket 26).
    """
    if not terms.stock_held:
        return
    held = terms.preorder_taken_kg if terms.is_preorder else terms.quantity_kg
    crop = Crop.objects.select_for_update().get(pk=terms.crop_id)
    if crop.available_stock_kg is not None:
        crop.available_stock_kg += held
        crop.save(update_fields=["available_stock_kg"])
    terms.stock_held = False
    terms.preorder_taken_kg = Decimal("0")
    terms.save(update_fields=["stock_held", "preorder_taken_kg"])


def waiting_preorders(crop_id):
    """Lock the Crop's accepted Preorders whose stock is not fully taken yet,
    oldest acceptance first. Orders are always locked before their Crop."""
    return list(
        OrderTerms.objects.select_for_update(of=("self",))
        .select_related("crop__crop_type", "listing", "farmer")
        .filter(
            crop_id=crop_id,
            is_preorder=True,
            status__in=COMMITTED_STATUSES,
            preorder_taken_kg__lt=F("quantity_kg"),
        )
        .order_by("accepted_at", "order_id")
    )


def enter_stock(crop_id, stock_kg):
    """Set a Crop's stock as the Farmer enters it, then take its accepted
    Preorders from it first (ticket 26). Call inside a transaction.

    Each Preorder takes at most its own quantity, so entering or editing stock
    again never takes it twice. If the harvest is smaller than the Preorders,
    stock goes to zero and the Farmer and Staff are alerted to settle the
    shortfall by hand. Returns the locked Crop.
    """
    waiting = waiting_preorders(crop_id)
    crop = Crop.objects.select_for_update().get(pk=crop_id)
    crop.available_stock_kg = stock_kg
    short = []
    if is_harvested(crop):
        for terms in waiting:
            taken = min(
                terms.quantity_kg - terms.preorder_taken_kg, crop.available_stock_kg
            )
            if taken > 0:
                crop.available_stock_kg -= taken
                terms.preorder_taken_kg += taken
                terms.stock_held = True
                keep_freshness(terms, crop)
                terms.save(
                    update_fields=[
                        "preorder_taken_kg",
                        "stock_held",
                        "harvested_at",
                        "expires_at",
                    ]
                )
            if terms.preorder_taken_kg < terms.quantity_kg:
                short.append(terms)
    crop.save(update_fields=["available_stock_kg"])
    if short:
        alert_preorder_shortfall(short)
    return crop


def alert_preorder_shortfall(short):
    """Tell the Farmer, and email Staff, which Preorders the harvest can't cover."""
    lines = [
        f"- Order #{terms.order_id}: {terms.quantity_kg - terms.preorder_taken_kg} "
        f"kg short of {terms.quantity_kg} kg"
        for terms in short
    ]
    first = short[0]
    title = f"Harvest of {crop_label(first)} is short of its Preorders"
    body = (
        "The stock you entered does not cover your accepted Preorders:\n"
        + "\n".join(lines)
        + "\nFarm to Home Staff will contact you to settle the shortfall."
    )
    notify(
        first.farmer,
        Kind.PREORDER_SHORT,
        title,
        body,
        {"crop_id": first.crop_id, "order_ids": [t.order_id for t in short]},
    )
    staff_body = (
        f"Crop #{first.crop_id} ({crop_label(first)}) was harvested short of its "
        "accepted Preorders. Its stock is now zero.\n\n"
        + "\n".join(lines)
        + "\n\nSettle the shortfall with the Farmer and Buyers by hand."
    )
    transaction.on_commit(
        lambda: email_staff(
            title, staff_body, "Could not email Staff about a Preorder shortfall"
        )
    )


def fulfilment_for(listing, delivery_choice):
    """Buyer Pickup, the Farmer delivering, or an Open Delivery for a Mover."""
    if delivery_choice == BUYER_PICKUP:
        return OrderTerms.Fulfilment.BUYER_PICKUP
    if listing.farmer_delivers:
        return OrderTerms.Fulfilment.FARMER_DELIVERS
    return OrderTerms.Fulfilment.MOVER


# ---- The Order's history ----


def _record(terms, status, by, role, now, note="", entry=Entry.STATUS):
    """Write one entry in the Order's history at ``now``: a change of Order
    Status (also set on ``terms``), or the switch to Buyer Pickup, which keeps
    the Order Status it was made in. The history's only writer."""
    if entry == Entry.STATUS:
        terms.status = status
    OrderStatusChange.objects.create(
        order_id=terms.order_id,
        kind=entry,
        status=status,
        changed_by=by,
        changed_by_role=role,
        note=note[:255],
        changed_at=now,
    )
    Order.objects.filter(pk=terms.order_id).update(updated_at=now)


# ---- Proposed, Accepted, Declined ----


@transaction.atomic
def propose(
    buyer,
    listing_id,
    quantity_kg,
    agreed_price_per_kg,
    idempotency_key,
    delivery_choice=DELIVERY,
    now=None,
):
    """Create a Proposed Order. Returns (terms, created).

    Retrying with the same idempotency key and payload returns the first Order,
    even if the Listing has since closed; the same key with a different payload
    is refused. The whole proposal is one transaction, and the Buyer's row is
    locked first so two retries with one key can't both create an Order.
    """
    now = now or timezone.now()
    type(buyer).objects.select_for_update().filter(pk=buyer.pk).first()
    key_fingerprint = fingerprint(
        listing_id, quantity_kg, agreed_price_per_kg, delivery_choice
    )
    previous = (
        OrderRequest.objects.select_related("order__terms")
        .filter(buyer=buyer, key=idempotency_key)
        .first()
    )
    if previous is not None:
        if previous.fingerprint != key_fingerprint:
            raise OrderFlowError(
                "This request key was already used for a different order."
            )
        return previous.order.terms, False
    # A New Commitment: it waits while Ratings are Due, a Payment is overdue
    # or an Unpaid block stands (architecture ticket 02). A retry of a
    # proposal already made, answered above, commits to nothing new.
    gate(buyer, PROPOSE_ORDER, now)

    listing = (
        orderable_listings(now)
        .select_related("crop__farm__user")
        .filter(pk=listing_id)
        .first()
    )
    if listing is None:
        raise OrderFlowError("Listing is not available.", 400, "listing_id")
    crop = listing.crop
    farmer = crop.farm.user if crop.farm_id else None
    if farmer is None:
        raise OrderFlowError("Listing is not available.", 400, "listing_id")
    if farmer.pk == buyer.pk:
        raise OrderFlowError(
            "You cannot order from your own Listing.", 400, "listing_id"
        )
    is_preorder = is_preorder_listing(listing)
    if is_preorder:
        if quantity_kg > preorder_room(listing):
            raise OrderFlowError(
                "Preorders on this Crop are limited to 80% of the expected harvest; "
                "that much is not available.",
                400,
                "quantity_kg",
            )
    elif crop.available_stock_kg is None or crop.available_stock_kg < quantity_kg:
        raise OrderFlowError(
            "The Listing does not have that much stock.", 400, "quantity_kg"
        )
    fulfilment = fulfilment_for(listing, delivery_choice)
    try:
        fee_quote = quote(
            listing,
            buyer,
            quantity_kg,
            delivered=fulfilment.delivered,
        )
    except DeliveryFeeError as error:
        raise OrderFlowError(error.message, error.status_code, "delivery_choice")
    total = money(quantity_kg * agreed_price_per_kg) + fee_quote["delivery_fee"]
    if total >= MAX_TOTAL:
        raise OrderFlowError("Order total is too large.", 400, "quantity_kg")

    order = Order.objects.create(
        buyer=buyer,
        total_payment=total,
        delivery_date=None,
        created_at=now,
        updated_at=now,
    )
    OrderItem.objects.create(
        order=order,
        calendar=listing.calendar,
        quantity_ordered_kg=quantity_kg,
        price_at_purchase=agreed_price_per_kg,
    )
    terms = OrderTerms.objects.create(
        order=order,
        listing=listing,
        crop=crop,
        farmer=farmer,
        quantity_kg=quantity_kg,
        agreed_price_per_kg=agreed_price_per_kg,
        is_preorder=is_preorder,
        fulfilment=fulfilment,
        distance_km=fee_quote["distance_km"],
        travel_minutes=fee_quote["travel_minutes"],
        delivery_fee=fee_quote["delivery_fee"],
        proposed_at=now,
    )
    OrderRequest.objects.create(
        buyer=buyer, key=idempotency_key, fingerprint=key_fingerprint, order=order
    )
    _record(terms, Status.PROPOSED, buyer, Role.BUYER, now)
    notify_order(
        farmer,
        Kind.ORDER_PROPOSED,
        f"{cap(OrderNames(terms).buyer)} proposed an order of {quantity_kg} kg of "
        f"{crop_label(terms)}",
        f"Order #{order.pk} at ₱{agreed_price_per_kg}/kg. Accept or decline it.",
        terms,
    )
    return terms, True


def check_pickup_date(pickup_date, now=None):
    """A Pickup Date must not be in the past (Philippine time)."""
    if pickup_date < timezone.localdate(now):
        raise OrderFlowError("Pickup date cannot be in the past.", 400, "pickup_date")


def fix_delivery_fee(terms):
    """Fix the Delivery Fee at acceptance from the current Rate Card.

    The distance quoted at proposal is kept, so only a Rate Card change made
    in between can move the fee; after this, nothing changes it.
    """
    if terms.distance_km is None:
        return
    try:
        terms.delivery_fee, _ = fee_for(terms.quantity_kg, terms.distance_km)
    except DeliveryFeeError as error:
        raise OrderFlowError(error.message, error.status_code)
    Order.objects.filter(pk=terms.order_id).update(total_payment=payment_total(terms))


@transaction.atomic
def accept(farmer, order_id, pickup_date, now=None):
    """The Farmer accepts a Proposed Order: stock is held, Pickup Date set."""
    now = now or timezone.now()
    check_pickup_date(pickup_date, now)
    terms = locked_terms(order_id, farmer=farmer)
    require(terms, Viewer(FARMER), "accept", now)
    if terms.is_preorder:
        commit_preorder(terms, pickup_date)
        # Proposed before the harvest but accepted after it: take its stock now.
        if is_harvested(Crop.objects.get(pk=terms.crop_id)):
            hold_stock(terms, now)
    else:
        hold_stock(terms, now)
    fix_delivery_fee(terms)
    terms.pickup_date = pickup_date
    terms.accepted_at = now
    _record(terms, Status.ACCEPTED, farmer, Role.FARMER, now)
    terms.save(
        update_fields=[
            "status",
            "pickup_date",
            "accepted_at",
            "stock_held",
            "preorder_taken_kg",
            "delivery_fee",
            "harvested_at",
            "expires_at",
        ]
    )
    # Paid on receipt (tickets 39-40): nothing is owed until it is collected
    # or has arrived.
    if terms.fulfilment_rules.delivered:
        to_pay = f"You pay ₱{payment_total(terms)} once it has arrived."
    else:
        to_pay = (
            f"Collect it at the Farm; you pay ₱{payment_total(terms)} once you "
            "have collected it."
        )
    notify_order(
        terms.order.buyer,
        Kind.ORDER_ACCEPTED,
        f"{cap(OrderNames(terms).farmer)} accepted your order of "
        f"{terms.quantity_kg} kg of {crop_label(terms)}",
        f"Order #{terms.order_id}: pickup on {pickup_date:%Y-%m-%d}. {to_pay}",
        terms,
    )
    if terms.fulfilment == OrderTerms.Fulfilment.MOVER:
        # A new Open Delivery may complete a Ready Load (capstone ticket 11).
        delivery_opened.send(sender=OrderTerms, terms=terms)
    return terms


@transaction.atomic
def decline(farmer, order_id, reason="", now=None):
    now = now or timezone.now()
    terms = locked_terms(order_id, farmer=farmer)
    require(terms, Viewer(FARMER), "decline", now)
    terms.decline_reason = (reason or "").strip()[:255]
    _record(terms, Status.DECLINED, farmer, Role.FARMER, now, terms.decline_reason)
    terms.save(update_fields=["status", "decline_reason"])
    body = f"Order #{terms.order_id}."
    if terms.decline_reason:
        body += f" Reason: {terms.decline_reason}"
    notify_order(
        terms.order.buyer,
        Kind.ORDER_DECLINED,
        f"{cap(OrderNames(terms).farmer)} declined your order of "
        f"{terms.quantity_kg} kg of {crop_label(terms)}",
        body,
        terms,
    )
    return terms


# ---- Carried, collected and paid for ----


def check_payable(terms, facts=None, now=None):
    """Raise OrderFlowError unless the Buyer can pay this Order now: not paid
    yet, asked to pay on receipt, and no Problem waiting for Staff
    (``order_policy.buyer_pay``)."""
    require(
        terms,
        Viewer(BUYER),
        "pay",
        now or timezone.now(),
        facts if facts is not None else facts_for(terms),
    )


@transaction.atomic
def mark_paid(order_id, payment_reference, now=None):
    """The gateway confirmed the Payment, exactly once per Order.

    Every v3 Order is paid on receipt (tickets 39-40, ADR 0005): a Picked Up
    Buyer Pickup, or an Arrived Delivery, becomes Completed, which pays
    whoever carried it. The caller then schedules the Farmer's Payout.

    Returns True once the Order is Completed. Raises OrderFlowError if the
    Order can't be paid (any more), as when another Payment already completed
    it; the caller flags the money for Staff. A repeat confirmation of the
    same Payment never gets here (apply_charge_event returns "already").
    """
    terms = locked_terms(order_id)
    if terms.status != awaiting_status(terms) or not terms.payment_requested_at:
        raise OrderFlowError(f"Order is {terms.get_status_display()}, not payable.")
    if problem_open(terms):
        raise OrderFlowError("A reported Problem waits for Staff to settle it.")
    complete(terms, None, Role.SYSTEM, f"Paid: Payment {payment_reference}", now=now)
    return True


def complete(terms, by, role, note="", paid=True, now=None):
    """Make a locked Order Completed at ``now`` and pay whoever carried it, if
    the Buyer paid (ADR 0005: Payouts come only from what the Buyer paid).
    Paying (``mark_paid``) and Staff settling a Problem at nothing
    (``problems.settle_problem``, ``paid=False``) complete an Order; there
    is no separate confirm and nothing completes by itself (ticket 41). Each
    party is then asked to rate the others (capstone ticket 37). Call in a
    transaction."""
    now = now or timezone.now()
    _record(terms, Status.COMPLETED, by, role, now, note)
    terms.completed_at = now
    terms.save(update_fields=["status", "completed_at"])
    carried_by = who_carried(terms)
    if paid:
        schedule_delivery_fee_payout(terms, carried_by)
    title = f"Order #{terms.order_id} completed"
    names = OrderNames(terms)
    produce = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    notify_order(
        terms.order.buyer,
        Kind.ORDER_COMPLETED,
        title,
        f"Your order of {produce} from {names.farmer} is complete.",
        terms,
    )
    for user in farmer_and_carrier(terms, carried_by):
        source = "" if user.pk == terms.farmer_id else f" from {names.farmer}"
        body = f"{cap(possessive(names.buyer))} order of {produce}{source} is complete."
        notify_order(user, Kind.ORDER_COMPLETED, title, body, terms)
    # Each party rates the others within 7 days (capstone ticket 37).
    ask_to_rate(terms)
    return terms


@transaction.atomic
def collect_buyer_pickup(farmer, order_id, now=None):
    """The Buyer collected a Buyer Pickup Order, as the Farmer marks it.

    Paid on receipt (ticket 39, ADR 0005): an Accepted Order becomes Picked
    Up and its Payment is requested; it completes when the Payment clears.
    """
    now = now or timezone.now()
    terms = locked_terms(order_id, farmer=farmer, fulfilment=Fulfilment.BUYER_PICKUP)
    require(terms, Viewer(FARMER), "collected", now)
    _record(terms, Status.PICKED_UP, farmer, Role.FARMER, now, "Collected by the Buyer")
    terms.picked_up_at = terms.payment_requested_at = now
    terms.save(update_fields=["status", "picked_up_at", "payment_requested_at"])
    notify_order(
        terms.order.buyer,
        Kind.ORDER_PAYMENT_REQUESTED,
        f"Pay for Order #{terms.order_id}",
        f"You collected {terms.quantity_kg} kg of {crop_label(terms)} from "
        f"{OrderNames(terms).farmer}. "
        f"Pay ₱{payment_total(terms)} with GCash from your Orders.",
        terms,
    )
    return terms


def carrier_name(names, role):
    """Whoever carries the Order, by name: the Farmer delivering it, or its
    Mover."""
    return names.farmer_person if role == Role.FARMER else names.mover


@transaction.atomic
def mark_picked_up(order_id, by, role, viewer=None, now=None, **filters):
    """Whoever carries the Order collected the produce at the Farm:
    Accepted -> Picked Up, with nothing paid yet (ticket 40). A Mover passes
    its ``viewer`` (``order_policy.Viewer``); the Farmer needs none. A
    Delivery on a Trip moves its Trip In transit in the same step."""
    now = now or timezone.now()
    terms = locked_terms(order_id, **filters)
    require(terms, viewer or Viewer(FARMER), "picked_up", now, facts_for(terms))
    _record(terms, Status.PICKED_UP, by, role, now)
    terms.picked_up_at = now
    terms.save(update_fields=["status", "picked_up_at"])
    advance_trip_of(order_id, now)
    names = OrderNames(terms)
    notify_order(
        terms.order.buyer,
        Kind.ORDER_PICKED_UP,
        f"{cap(carrier_name(names, role))} picked up your {terms.quantity_kg} kg "
        f"of {crop_label(terms)}",
        f"Order #{terms.order_id} has left {names.farm_name or 'the Farm'}.",
        terms,
    )
    if role != Role.FARMER:
        # The Farmer did not carry it, so tell them it left (capstone ticket
        # 27: SMS-only Farmers are texted this by default).
        notify_order(
            terms.farmer,
            Kind.ORDER_PICKED_UP,
            f"{cap(carrier_name(names, role))} picked up Order #{terms.order_id}",
            f"{terms.quantity_kg} kg of {crop_label(terms)} has left "
            f"{names.farm_name or 'the Farm'}.",
            terms,
        )
    return terms


@transaction.atomic
def mark_arrived(order_id, by, role, photo_key, viewer=None, now=None, **filters):
    """The produce reached the Business, with a photo: Picked Up -> Arrived.

    This requests the Buyer's Payment, produce plus Delivery Fee (ticket 40,
    ADR 0005); paying is their confirmation of receipt. A Mover passes its
    ``viewer``; the Farmer needs none. A Delivery on a Trip completes its
    Trip in the same step once everything on it has arrived.
    """
    now = now or timezone.now()
    terms = locked_terms(order_id, **filters)
    require(terms, viewer or Viewer(FARMER), "arrived", now, facts_for(terms))
    if not photo_key:
        raise OrderFlowError("A photo of the delivery is required.", 400, "photo")
    _record(terms, Status.ARRIVED, by, role, now)
    terms.arrived_at = terms.payment_requested_at = now
    terms.arrival_photo_key = photo_key
    terms.save(
        update_fields=[
            "status",
            "arrived_at",
            "arrival_photo_key",
            "payment_requested_at",
        ]
    )
    advance_trip_of(order_id, now)
    notify_order(
        terms.order.buyer,
        Kind.ORDER_PAYMENT_REQUESTED,
        f"{cap(carrier_name(OrderNames(terms), role))} delivered your "
        f"{terms.quantity_kg} kg of {crop_label(terms)}: pay for it",
        f"Order #{terms.order_id} arrived. Pay ₱{payment_total(terms)} with GCash "
        "from your Orders, or report a problem.",
        terms,
    )
    return terms


# ---- The endings: one checklist ----


def _end(terms, ending, now):
    """End a locked Order as ``ending`` says, at ``now``: the checklist every
    ending runs, in this order. Returns what it did (``Ended``)."""
    before = terms.status
    # 1. Give back stock: produce that never left the Farm.
    if before in BEFORE_PICKUP:
        release_stock(terms)
    # 2. Free the Delivery; its Trip moves on without it. An Order closed
    #    Unpaid was carried, so its carrier stays on record.
    mover_user = None
    if ending.status != Status.UNPAID:
        mover_user = release_delivery(terms, now)
    # 3. Record the status and its cause.
    _record(terms, ending.status, ending.by, ending.role, now, ending.note)
    terms.save(update_fields=["status", "stock_held"])
    # 4. Strike, if due.
    strike = None
    if ending.strike:
        strike = strike_buyer(
            terms,
            ending.strike,
            ending.strike_note,
            staff_user=ending.staff_user,
            now=now,
        )
    # 5. Audit.
    details = {
        key: (strike is not None) if value is STRIKE_GIVEN else value
        for key, value in ending.details.items()
    }
    audit_order_ended(
        terms,
        ending.audit_action,
        before,
        ending.caused_by,
        staff_user=ending.staff_user,
        request=ending.request,
        now=now,
        **details,
    )
    # 6. Tell the parties.
    ended = Ended(before, strike, mover_user)
    ending.tell(terms, ended)
    return ended


@transaction.atomic
def withdraw(buyer, order_id, request=None, now=None):
    """The Buyer withdraws an Order before pickup; any held stock is
    released, and so is a Delivery a Mover already chose (ticket 40: an
    Accepted Order is open to Movers at once).

    It is free while Proposed, and once Accepted until 24 hours before the
    Pickup Date; later it gives the Buyer a Strike (ticket 42). Audited as
    the Buyer's doing (ticket 37). Returns the Strike, or None."""
    now = now or timezone.now()
    terms = locked_terms(order_id, order__buyer=buyer)
    require(terms, Viewer(BUYER), "withdraw", now)
    late = terms.status == Status.ACCEPTED and is_late(terms, now)
    ending = Ending(
        Status.WITHDRAWN,
        Role.BUYER,
        CausedBy.BUYER,
        "ORDER_WITHDRAWN_BY_BUYER",
        _tell_withdrawn,
        by=buyer,
        strike=BuyerStrike.Reason.LATE_WITHDRAWAL if late else None,
        request=request,
        details={"strike": STRIKE_GIVEN},
    )
    return _end(terms, ending, now).strike


def _tell_withdrawn(terms, ended):
    title = (
        f"{cap(OrderNames(terms).buyer)} withdrew their order of "
        f"{terms.quantity_kg} kg of {crop_label(terms)}"
    )
    body = f"Order #{terms.order_id}."
    notify_order(terms.farmer, Kind.ORDER_WITHDRAWN, title, body, terms)
    if ended.mover_user is not None:
        notify_order(
            ended.mover_user,
            Kind.ORDER_WITHDRAWN,
            title,
            body + " You no longer carry it.",
            terms,
        )


def flag_cleared_payments(order_id):
    """Paying completes the Order, so an Order that can still be cancelled
    should have no cleared Payment; only one paid before ticket 41's migration
    can. Should one turn up, cancelling still moves no money: the Payment is
    flagged for Staff to sort out by hand, like one that clears on a closed
    Order (ADR 0005)."""
    Payment.objects.filter(
        order_id=order_id, status=Payment.Status.SUCCEEDED, needs_attention=False
    ).update(needs_attention=True)


@transaction.atomic
def cancel(
    order_id,
    requested_by,
    note,
    by=None,
    role=Role.STAFF,
    staff_user=None,
    request=None,
    strike=False,
    now=None,
    **filters,
):
    """Staff cancel an Order that is not yet Completed, at the Buyer's or the
    Farmer's request (``cancellation.Requester``; tickets 24, 46, 47). It
    moves no money. With ``strike``, the Buyer gets a Strike recorded by
    ``staff_user``. Refused while the Buyer's Payment is in progress at the
    gateway. Returns (terms, the Buyer's Strike or None)."""
    now = now or timezone.now()
    # Locks in the documented order (docs/ARCHITECTURE.md "Lock order"): the
    # Order's terms, its Payments, then the checklist's Crop, Delivery and
    # Trip.
    terms = locked_terms(order_id, **filters)
    # Not once Completed, and not while the Buyer's Payment is in progress
    # (``order_policy.staff_cancel``).
    require(terms, Viewer(STAFF), "cancel", now, facts_for(terms))
    flag_cleared_payments(order_id)
    ending = Ending(
        Status.CANCELLED,
        role,
        CausedBy.STAFF,
        "ORDER_CANCELLED_BY_STAFF",
        _tell_cancelled,
        by=by,
        note=note,
        strike=BuyerStrike.Reason.STAFF_CANCELLATION if strike else None,
        strike_note=note,
        staff_user=staff_user,
        request=request,
        details={"requested_by": requested_by, "strike": STRIKE_GIVEN, "note": note},
    )
    return terms, _end(terms, ending, now).strike


def _tell_cancelled(terms, ended):
    title = f"Order #{terms.order_id} cancelled"
    names = OrderNames(terms)
    produce = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    body = f"{cap(possessive(names.buyer))} order of {produce} was cancelled."
    buyer_body = (
        f"Your order of {produce} from {names.farmer} was cancelled. Nothing was "
        "paid, so nothing is owed."
    )
    if ended.strike is not None:
        buyer_body += " Staff recorded a Strike against you for this cancellation."
        buyer_body += strike_notice(ended.strike.reason)
    notify_order(terms.order.buyer, Kind.ORDER_CANCELLED, title, buyer_body, terms)
    notify_order(terms.farmer, Kind.ORDER_CANCELLED, title, body, terms)
    if ended.mover_user is not None:
        mover_body = body + " You no longer carry it."
        if ended.before not in BEFORE_PICKUP:
            mover_body = body + " You no longer carry it, and no Delivery Fee is paid."
        notify_order(ended.mover_user, Kind.ORDER_CANCELLED, title, mover_body, terms)


@transaction.atomic
def close_unpaid(order_id, staff_user, note="", request=None, now=None):
    """Staff give up on an overdue Order (ticket 43): it ends Unpaid, can't
    be paid any more, and nobody is paid (ADR 0005). The Buyer already has
    their Strike, and stays unable to propose new Orders until Staff lift the
    block (``payment_window.lift_unpaid_block``). Refused while a Payment the
    Buyer started recently may still clear."""
    now = now or timezone.now()
    terms = locked_terms(order_id)
    require(terms, Viewer(STAFF), "close_unpaid", now, facts_for(terms))
    note = (note or "").strip()[:255]
    ending = Ending(
        Status.UNPAID,
        Role.STAFF,
        CausedBy.STAFF,
        "ORDER_CLOSED_UNPAID_BY_STAFF",
        _tell_unpaid,
        note=note or "Closed as Unpaid",
        staff_user=staff_user,
        request=request,
        details={"note": note},
    )
    _end(terms, ending, now)
    return terms


def _tell_unpaid(terms, ended):
    title = f"Order #{terms.order_id} closed as Unpaid"
    produce = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    body = (
        f"{cap(OrderNames(terms).buyer)} never paid for the {produce}, so Farm to "
        "Home closed the Order as Unpaid."
    )
    notify_order(
        terms.order.buyer,
        Kind.ORDER_UNPAID,
        title,
        f"You never paid for the {produce}, so Farm to Home closed the Order as "
        "Unpaid. It can no longer be paid, and you can't propose new Orders until "
        "Farm to Home lifts the block.",
        terms,
    )
    for user in farmer_and_carrier(terms):
        notify_order(
            user, Kind.ORDER_UNPAID, title, body + " No Payout is made.", terms
        )


def lapse_uncollected(terms, now):
    """A Buyer Pickup never collected lapses (ticket 45): the system ends it,
    and the Buyer gets an ``uncollected_pickup`` Strike. ``terms`` is locked
    and re-checked by the sweep (``lapses.lapse_uncollected_pickups``)."""
    reason = NOT_COLLECTED_SWITCHED if terms.switched_to_pickup_at else NOT_COLLECTED
    ending = Ending(
        Status.LAPSED,
        Role.SYSTEM,
        CausedBy.SYSTEM,
        "ORDER_LAPSED",
        _tell_lapsed,
        note=reason,
        strike=BuyerStrike.Reason.UNCOLLECTED_PICKUP,
        details={"reason": reason, "strike": STRIKE_GIVEN},
    )
    return _end(terms, ending, now)


def _tell_lapsed(terms, ended):
    switched = terms.switched_to_pickup_at is not None
    since = "switching to Buyer Pickup" if switched else "the Pickup Date"
    title = f"Order #{terms.order_id} lapsed"
    what = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    names = OrderNames(terms)
    farm = names.farm_name or "the Farm"
    notify_order(
        terms.order.buyer,
        Kind.ORDER_LAPSED,
        title,
        f"You didn't collect the {what} at {farm} within 3 days after {since}, "
        "so the "
        "Order has lapsed and you have a Strike. Nothing was paid, so nothing "
        "is owed." + strike_notice(BuyerStrike.Reason.UNCOLLECTED_PICKUP),
        terms,
    )
    notify_order(
        terms.farmer,
        Kind.ORDER_LAPSED,
        title,
        f"{cap(names.buyer)} didn't collect the {what} within 3 days after "
        f"{since}. The "
        "Order has lapsed and the stock is back on your Crop.",
        terms,
    )


def cancel_unanswered_offer(terms, now):
    """No Mover chose the Delivery and its Buyer didn't answer the offer
    within 2 days: the system cancels it, free and with no Strike (decision
    of 2026-12-17). ``terms`` is locked and re-checked by the sweep
    (``movers.releases.cancel_unanswered``)."""
    ending = Ending(
        Status.CANCELLED,
        Role.SYSTEM,
        CausedBy.SYSTEM,
        "ORDER_CANCELLED_UNANSWERED",
        _tell_unanswered,
        note=UNANSWERED,
        details={"reason": UNANSWERED, "strike": STRIKE_GIVEN},
    )
    return _end(terms, ending, now)


def _tell_unanswered(terms, ended):
    title = f"Order #{terms.order_id} cancelled"
    what = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    notify_order(
        terms.order.buyer,
        Kind.ORDER_CANCELLED,
        title,
        f"No Mover chose the delivery of the {what}, and you didn't choose "
        "within 2 days to cancel or collect it, so it was cancelled. It is "
        "free: nothing was paid, nothing is owed, and you have no Strike.",
        terms,
    )
    notify_order(
        terms.farmer,
        Kind.ORDER_CANCELLED,
        title,
        f"No Mover chose the delivery of the {what} and {OrderNames(terms).buyer} "
        "didn't answer, so the Order was cancelled. The stock is back on your "
        "Crop.",
        terms,
    )


# ---- No Mover chose the Delivery: the Buyer's answer ----


@transaction.atomic
def choose_after_unchosen(buyer, order_id, choice, request=None, now=None):
    """The Buyer's answer to the Pickup Date offer (ticket 45): cancel
    (``CANCEL``) or collect it as a Buyer Pickup (``BUYER_PICKUP``). Nothing
    has been paid (ADR 0005), so neither choice moves any money, and
    cancelling gives no Strike: it isn't the Buyer's fault that no Mover
    came. Either choice is audited as the Buyer's doing (ticket 37)."""
    now = now or timezone.now()
    terms = locked_terms(order_id, order__buyer=buyer)
    require(terms, Viewer(BUYER), "unchosen_choice", now, facts_for(terms))
    if choice == CANCEL:
        ending = Ending(
            Status.CANCELLED,
            Role.BUYER,
            CausedBy.BUYER,
            "ORDER_CANCELLED_BY_BUYER",
            _tell_unchosen_cancelled,
            by=buyer,
            note=UNCHOSEN_CANCELLED,
            request=request,
            details={"reason": NO_MOVER_CHOSE},
        )
        _end(terms, ending, now)
    else:
        _switch_to_buyer_pickup(terms, buyer, request, now)


def _tell_unchosen_cancelled(terms, ended):
    title = f"Order #{terms.order_id} cancelled"
    names = OrderNames(terms)
    produce = f"{terms.quantity_kg} kg of {crop_label(terms)}"
    body = (
        f"{cap(possessive(names.buyer))} order of {produce} was cancelled because "
        "no Mover chose its delivery."
    )
    notify_order(
        terms.order.buyer,
        Kind.ORDER_CANCELLED,
        title,
        f"Your order of {produce} from {names.farmer} was cancelled because no "
        "Mover chose its delivery. Nothing was paid, so nothing is owed.",
        terms,
    )
    notify_order(terms.farmer, Kind.ORDER_CANCELLED, title, body, terms)


def _switch_to_buyer_pickup(terms, buyer, request, now):
    """The Order becomes a Buyer Pickup with no Delivery Fee. Its Order
    Status stays Accepted; the switch is an entry in its history (Q14)."""
    fee, fulfilment = terms.delivery_fee, terms.fulfilment
    terms.fulfilment = OrderTerms.Fulfilment.BUYER_PICKUP
    terms.delivery_fee = 0
    terms.distance_km = None
    terms.travel_minutes = None
    # The 3 days to collect count from now, not from the Pickup Date.
    terms.switched_to_pickup_at = now
    terms.save(
        update_fields=[
            "fulfilment",
            "delivery_fee",
            "distance_km",
            "travel_minutes",
            "switched_to_pickup_at",
        ]
    )
    _record(
        terms,
        terms.status,
        buyer,
        Role.BUYER,
        now,
        NO_MOVER_CHOSE,
        entry=Entry.SWITCHED_TO_BUYER_PICKUP,
    )
    log_staff_audit_change(
        staff_user=None,
        user=buyer,
        action_type="ORDER_SWITCHED_TO_BUYER_PICKUP",
        target_table="ORDER_TERMS",
        target_id=terms.order_id,
        old_values={"fulfilment": fulfilment, "delivery_fee": str(fee)},
        new_values={
            "fulfilment": terms.fulfilment,
            "delivery_fee": "0.00",
            "caused_by": CausedBy.BUYER,
            "reason": NO_MOVER_CHOSE,
        },
        request=request,
        now=now,
    )
    Order.objects.filter(pk=terms.order_id).update(total_payment=payment_total(terms))
    title = f"Order #{terms.order_id} is now a Buyer Pickup"
    notify_order(
        terms.farmer,
        Kind.DELIVERY_UNCHOSEN,
        title,
        f"{cap(OrderNames(terms).buyer)} will collect the {terms.quantity_kg} kg of "
        f"{crop_label(terms)} from the Farm. Mark it Picked Up when they do.",
        terms,
    )
    notify_order(
        buyer,
        Kind.DELIVERY_UNCHOSEN,
        title,
        f"Collect it from the Farm within 3 days after today. You no longer "
        f"pay the ₱{fee} Delivery Fee.",
        terms,
    )


# ---- What both sides see ----


def mover_data(terms):
    """The Mover carrying a Mover Delivery, so the Buyer and Farmer can message
    its Manager, with its average from 3 revealed Ratings; None until a
    Mover chooses it, and for other Orders."""
    if terms.fulfilment != OrderTerms.Fulfilment.MOVER:
        return None
    delivery = (
        Delivery.objects.active()
        .select_related("mover")
        .filter(order_id=terms.order_id)
        .first()
    )
    if delivery is None:
        return None
    return {
        "name": delivery.mover.mover_name,
        "user_id": delivery.mover.user_id,
        # Information only, from 3 revealed Ratings (capstone ticket 37).
        "rating": summary_of_user_id(delivery.mover.user_id),
    }


def farm_name(terms):
    farm = terms.crop.farm
    return (farm.farm_name or None) if farm is not None else None


def terms_data(terms):
    """The v3 Order as both the Buyer and the Farmer see it."""
    order = terms.order
    return {
        "order_id": terms.order_id,
        "version": 3,
        "status": terms.status,
        "listing_id": terms.listing_id,
        "listing_title": terms.listing.listing_title,
        "listing_price_per_kg": terms.listing.listing_price_per_kg,
        "crop_id": terms.crop_id,
        "crop_name": crop_label(terms),
        # Which Farm the Order comes from; None if the Crop's Farm is gone or
        # unnamed (UI refresh ticket 04).
        "farm_name": farm_name(terms),
        # Where it is collected, without the street, and the Farmer by name,
        # for the Order's parties only (UI refresh ticket 19).
        "farm_area": area(pickup_address(terms.listing)),
        "farmer_name": person_name(terms.farmer),
        "farmer_first_name": first_name(terms.farmer),
        "buyer_id": order.buyer_id,
        "farmer_id": terms.farmer_id,
        "is_preorder": terms.is_preorder,
        "fulfilment": terms.fulfilment,
        "quantity_kg": terms.quantity_kg,
        "agreed_price_per_kg": terms.agreed_price_per_kg,
        "produce_total": produce_total(terms),
        "distance_km": terms.distance_km,
        "travel_minutes": terms.travel_minutes,
        # When it should reach the Business: an estimate, or None (ticket 02).
        "eta": order_eta(terms),
        "delivery_fee": terms.delivery_fee,
        "total": payment_total(terms),
        "route_attribution": ATTRIBUTION if terms.distance_km is not None else None,
        "pickup_date": terms.pickup_date,
        "proposed_at": terms.proposed_at,
        "accepted_at": terms.accepted_at,
        "decline_reason": terms.decline_reason or None,
        "picked_up_at": terms.picked_up_at,
        "arrived_at": terms.arrived_at,
        "has_arrival_photo": bool(terms.arrival_photo_key),
        "payment_requested_at": terms.payment_requested_at,
        "pay_by": pay_by(terms),
        "payment_overdue_at": terms.payment_overdue_at,
        "problem_kind": terms.problem_kind or None,
        "problem_reported_at": terms.problem_reported_at,
        "problem_note": terms.problem_note or None,
        "problem_settled_at": terms.problem_settled_at,
        "farmer_shortfall": terms.farmer_shortfall
        if terms.problem_settled_at
        else None,
        "delivery_fee_shortfall": terms.delivery_fee_shortfall
        if terms.problem_settled_at
        else None,
        "completed_at": terms.completed_at,
        # A late switch to Buyer Pickup counts the 3 days to collect from here.
        "switched_to_pickup_at": terms.switched_to_pickup_at,
        # An estimate, not proof of quality (ticket 01).
        "freshness": order_freshness(terms),
        "mover": mover_data(terms),
        # The Order's history: each change of Order Status, and the switch
        # to Buyer Pickup (``type``, architecture ticket 03), which keeps the
        # status it was made in.
        "history": [
            {
                "type": change.kind,
                "status": change.status,
                "by": change.changed_by_role,
                "at": change.changed_at,
                "note": change.note or None,
            }
            for change in order.status_changes.all()
        ],
    }


TERMS_RELATED = (
    "order",
    "farmer",
    "listing__calendar__pickup_address",
    "crop__crop_type",
    "crop__farm__address",
)
