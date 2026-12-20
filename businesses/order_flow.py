"""The v3 Order flow: every change of Order Status goes through this module.

The Buyer pays on receipt (ADR 0005). A delivered Order (a Mover's or the
Farmer's) goes Proposed -> Accepted -> Picked Up -> Arrived (Payment
requested, ticket 40) -> Completed when the Payment clears. A Buyer Pickup
goes Proposed -> Accepted -> Picked Up (Payment requested, ticket 39) ->
Completed. Paying is the Buyer's only confirmation of receipt (ticket 41
removed the Paid step and the separate confirm). An Order may instead end
Declined (Farmer), Withdrawn (Buyer, before pickup), Cancelled (Staff) or
Unpaid (Staff, once the Buyer's 24 hours to pay ran out; ticket 43,
``payment_window.py``). An Unpaid Order keeps its Buyer from proposing until
Staff lift the block. See GLOSSARY.md.

Stock is held only from acceptance. A Preorder has no stock to hold until
the Farmer enters the harvest; then it takes its quantity first (ticket 26).
Each function locks the rows it changes (an Order before its Crop), records
the change in OrderStatusChange and notifies the other party. What the Order
modules share (the error, totals, locking, recording) is in ``order_core``,
so this module imports ``completion`` at the top (ticket 51).
"""

import hashlib
import json
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from farmers.freshness import crop_freshness, freshness
from farmers.models import Crop, MarketplaceListing
from movers.deliveries import release_delivery
from movers.models import Delivery
from shared.models import Order, OrderItem
from shared.notifications import Kind, email_staff, notify

from .completion import complete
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
from .order_audit import CausedBy, audit_order_ended
from .order_core import (
    OrderFlowError,
    crop_label,
    locked_terms,
    money,
    notify_order,
    payment_total,
    produce_total,
    record,
)
from .order_signals import delivery_opened
from .party_names import OrderNames, cap, first_name, person_name
from .ratings import summary_of_user_id
from .strikes import is_late, strike_buyer

Status = OrderTerms.Status
Role = OrderStatusChange.Role
MAX_TOTAL = Decimal("10000000000")
# What the Buyer chooses when proposing (ticket 12).
DELIVERY = "delivery"
BUYER_PICKUP = OrderTerms.Fulfilment.BUYER_PICKUP.value
DELIVERY_CHOICES = (DELIVERY, BUYER_PICKUP)
# The Buyer's answers when no Mover chose the Delivery by its Pickup Date
# (ticket 45): cancel it, or collect it as a Buyer Pickup.
CANCEL = "cancel"
UNCHOSEN_CHOICES = (CANCEL, BUYER_PICKUP)
# The Buyer has this long after that offer to answer; then the Order is
# cancelled for them, free (decision of 2026-12-17, ``movers.releases``).
ANSWER_WITHIN = timedelta(days=2)
# Accepted Preorders on one Crop may take at most this share of the Farmer's
# expected harvest (ticket 11), to absorb normal estimation error.
PREORDER_CAP = Decimal("0.80")
# The Buyer has this long from the Payment request to pay (ticket 43), and
# to report a problem instead (ticket 44).
PAYMENT_WINDOW = timedelta(hours=24)
# Statuses in which an Order's quantity is committed to the Buyer. An Unpaid
# Order was delivered, so its quantity stays taken.
COMMITTED_STATUSES = (
    Status.ACCEPTED,
    Status.PICKED_UP,
    Status.ARRIVED,
    Status.COMPLETED,
    Status.UNPAID,
)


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


def orderable_listings():
    """Active Listings a Buyer can order from in v3: those with stock, plus
    Preorder Listings (no stock yet, an expected quantity and a harvest window).

    The v1/v2 listing feed (available_listings) is unchanged.
    """
    now = timezone.now()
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


def hold_stock(terms):
    """Take the Order's quantity from its Crop's stock. Call inside a transaction."""
    crop = Crop.objects.select_for_update().get(pk=terms.crop_id)
    now = timezone.now()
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


@transaction.atomic
def propose(
    buyer,
    listing_id,
    quantity_kg,
    agreed_price_per_kg,
    idempotency_key,
    delivery_choice=DELIVERY,
):
    """Create a Proposed Order. Returns (terms, created).

    Retrying with the same idempotency key and payload returns the first Order,
    even if the Listing has since closed; the same key with a different payload
    is refused. The whole proposal is one transaction, and the Buyer's row is
    locked first so two retries with one key can't both create an Order.
    """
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
    if has_overdue_payment(buyer):
        raise OrderFlowError(
            "Your Payment for an earlier Order is overdue. Pay for it before "
            "proposing a new Order."
        )
    if has_unpaid_block(buyer):
        raise OrderFlowError(
            "An earlier Order of yours was closed as Unpaid. Contact Farm to "
            "Home before proposing a new Order."
        )

    listing = (
        orderable_listings()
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

    now = timezone.now()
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
    record(terms, Status.PROPOSED, buyer, Role.BUYER)
    notify_order(
        farmer,
        Kind.ORDER_PROPOSED,
        f"{cap(OrderNames(terms).buyer)} proposed an order of {quantity_kg} kg of "
        f"{crop_label(terms)}",
        f"Order #{order.pk} at ₱{agreed_price_per_kg}/kg. Accept or decline it.",
        terms,
    )
    return terms, True


def check_pickup_date(pickup_date):
    """A Pickup Date must not be in the past (Philippine time)."""
    if pickup_date < timezone.localdate():
        raise OrderFlowError("Pickup date cannot be in the past.", 400, "pickup_date")


@transaction.atomic
def accept(farmer, order_id, pickup_date):
    """The Farmer accepts a Proposed Order: stock is held, Pickup Date set."""
    check_pickup_date(pickup_date)
    terms = locked_terms(order_id, farmer=farmer)
    if terms.status != Status.PROPOSED:
        raise OrderFlowError("Only a proposed Order can be accepted.")
    if terms.is_preorder:
        commit_preorder(terms, pickup_date)
        # Proposed before the harvest but accepted after it: take its stock now.
        if is_harvested(Crop.objects.get(pk=terms.crop_id)):
            hold_stock(terms)
    else:
        hold_stock(terms)
    fix_delivery_fee(terms)
    terms.pickup_date = pickup_date
    terms.accepted_at = timezone.now()
    record(terms, Status.ACCEPTED, farmer, Role.FARMER)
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
def decline(farmer, order_id, reason=""):
    terms = locked_terms(order_id, farmer=farmer)
    if terms.status != Status.PROPOSED:
        raise OrderFlowError("Only a proposed Order can be declined.")
    terms.decline_reason = (reason or "").strip()[:255]
    record(terms, Status.DECLINED, farmer, Role.FARMER, terms.decline_reason)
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


@transaction.atomic
def withdraw(buyer, order_id, request=None):
    """The Buyer withdraws an Order before pickup; any held stock is
    released, and so is a Delivery a Mover already chose (ticket 40: an
    Accepted Order is open to Movers at once).

    It is free while Proposed, and once Accepted until 24 hours before the
    Pickup Date; later it gives the Buyer a Strike (ticket 42). Audited as
    the Buyer's doing (ticket 37). Returns the Strike, or None."""
    terms = locked_terms(order_id, order__buyer=buyer)
    if terms.status not in (Status.PROPOSED, Status.ACCEPTED):
        raise OrderFlowError("Only a Proposed or Accepted Order can be withdrawn.")
    before = terms.status
    strike = None
    if terms.status == Status.ACCEPTED and is_late(terms):
        strike = strike_buyer(terms, BuyerStrike.Reason.LATE_WITHDRAWAL)
    release_stock(terms)
    mover_user = release_delivery(terms)
    record(terms, Status.WITHDRAWN, buyer, Role.BUYER)
    terms.save(update_fields=["status", "stock_held"])
    audit_order_ended(
        terms,
        "ORDER_WITHDRAWN_BY_BUYER",
        before,
        CausedBy.BUYER,
        request=request,
        strike=strike is not None,
    )
    title = (
        f"{cap(OrderNames(terms).buyer)} withdrew their order of "
        f"{terms.quantity_kg} kg of {crop_label(terms)}"
    )
    body = f"Order #{terms.order_id}."
    notify_order(terms.farmer, Kind.ORDER_WITHDRAWN, title, body, terms)
    if mover_user is not None:
        notify_order(
            mover_user,
            Kind.ORDER_WITHDRAWN,
            title,
            body + " You no longer carry it.",
            terms,
        )
    return strike


def problem_open(terms):
    """True while a problem the Buyer reported waits for Staff to settle it
    (ticket 44); the Payment request is paused until then."""
    return bool(terms.problem_reported_at) and not terms.problem_settled_at


def check_payable(terms):
    """Raise OrderFlowError unless the Buyer can pay this Order now."""
    if terms.status == Status.UNPAID:
        raise OrderFlowError(
            "Staff closed this Order as Unpaid; it can no longer be paid."
        )
    # Paid on receipt: a delivered Order once it has arrived (ticket 40), a
    # Buyer Pickup once the Buyer has collected it (ticket 39).
    if terms.status != awaiting_status(terms):
        if terms.fulfilment_rules.delivered:
            raise OrderFlowError("A delivered Order is paid once it has arrived.")
        raise OrderFlowError(
            "A Buyer Pickup is paid once you have collected it and the "
            "Farmer has marked it Picked Up."
        )
    if problem_open(terms):
        raise OrderFlowError(
            "You reported a problem with this Order; Staff will settle it before "
            "you pay."
        )


@transaction.atomic
def mark_paid(order_id, payment_reference):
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
    complete(terms, None, Role.SYSTEM, f"Paid: Payment {payment_reference}")
    return True


def carrier_name(names, role):
    """Whoever carries the Order, by name: the Farmer delivering it, or its
    Mover."""
    return names.farmer_person if role == Role.FARMER else names.mover


@transaction.atomic
def mark_picked_up(order_id, by, role, **filters):
    """Whoever carries the Order collected the produce at the Farm:
    Accepted -> Picked Up, with nothing paid yet (ticket 40)."""
    terms = locked_terms(order_id, **filters)
    if terms.status != Status.ACCEPTED:
        raise OrderFlowError("Only an Accepted Order can be marked Picked Up.")
    record(terms, Status.PICKED_UP, by, role)
    terms.picked_up_at = timezone.now()
    terms.save(update_fields=["status", "picked_up_at"])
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
def mark_arrived(order_id, by, role, photo_key, **filters):
    """The produce reached the Business, with a photo: Picked Up -> Arrived.

    This requests the Buyer's Payment, produce plus Delivery Fee (ticket 40,
    ADR 0005); paying is their confirmation of receipt.
    """
    terms = locked_terms(order_id, **filters)
    if terms.status != Status.PICKED_UP:
        raise OrderFlowError("Only a Picked Up Order can be marked Arrived.")
    if not photo_key:
        raise OrderFlowError("A photo of the delivery is required.", 400, "photo")
    record(terms, Status.ARRIVED, by, role)
    terms.arrived_at = terms.payment_requested_at = timezone.now()
    terms.arrival_photo_key = photo_key
    terms.save(
        update_fields=[
            "status",
            "arrived_at",
            "arrival_photo_key",
            "payment_requested_at",
        ]
    )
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


def awaiting_status(terms):
    """The status in which the Buyer pays: Picked Up for a Buyer Pickup,
    Arrived for a delivered Order (ADR 0005)."""
    return terms.fulfilment_rules.paid_at


def in_awaiting_status():
    """``awaiting_status`` as a query: Picked Up Buyer Pickups and Arrived
    delivered Orders, leaving out soft-deleted Orders."""
    paying = Q()
    for fulfilment in OrderTerms.Fulfilment:
        paying |= Q(fulfilment=fulfilment, status=fulfilment.paid_at)
    return Q(paying, order__deleted_at__isnull=True)


def awaiting_payment():
    """Orders whose Payment is requested and not yet made, with no problem
    waiting for Staff (a reported problem pauses the window until Staff
    settle it, ticket 44). Overdue ones included; soft-deleted ones not."""
    return OrderTerms.objects.filter(
        in_awaiting_status(),
        Q(problem_reported_at__isnull=True) | Q(problem_settled_at__isnull=False),
        payment_requested_at__isnull=False,
    )


def has_overdue_payment(buyer):
    """True while the Buyer has an Order whose 24 hours to pay ran out and
    which is still unpaid (ticket 43). Paying it, or Staff closing it, ends
    this."""
    return (
        awaiting_payment()
        .filter(order__buyer=buyer, payment_overdue_at__isnull=False)
        .exists()
    )


def unpaid_blocks():
    """Orders closed as Unpaid whose block on their Buyer Staff haven't
    lifted (decision of 2026-12-17); soft-deleted ones not."""
    return OrderTerms.objects.filter(
        status=Status.UNPAID,
        unpaid_block_lifted_at__isnull=True,
        order__deleted_at__isnull=True,
    )


def has_unpaid_block(buyer):
    """True while an Order of the Buyer's closed as Unpaid still keeps them
    from proposing new Orders. Only Staff lift it
    (``payment_window.lift_unpaid_block``)."""
    return unpaid_blocks().filter(order__buyer=buyer).exists()


def pay_by(terms):
    """When the Buyer's 24 hours to pay run out, or None unless they are
    being asked to pay."""
    if (
        terms.status != awaiting_status(terms)
        or not terms.payment_requested_at
        or problem_open(terms)
    ):
        return None
    return terms.payment_requested_at + PAYMENT_WINDOW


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
        "history": [
            {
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
