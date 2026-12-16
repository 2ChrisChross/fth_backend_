"""The v3 Order flow: every change of Order Status goes through this module.

Proposed -> Accepted -> Paid -> Picked Up -> Arrived -> Completed for a
Delivery, which still pays first. A Buyer Pickup pays on receipt (ticket 39,
ADR 0005): Proposed -> Accepted -> Picked Up (Payment requested) -> Completed
when the Payment clears. An Order may instead end Declined (Farmer),
Withdrawn (Buyer, before pickup), Lapsed (a Delivery unpaid 24 hours after
acceptance) or Cancelled (Staff). See GLOSSARY.md.

Stock is held only from acceptance. A Preorder has no stock to hold until
the Farmer enters the harvest; then it takes its quantity first (ticket 26).
Each function locks the rows it changes (an Order before its Crop), records
the change in OrderStatusChange and notifies the other party.
"""

import hashlib
import json
import logging
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from farmers.models import Crop, MarketplaceListing
from shared.models import Order, OrderItem
from shared.notifications import Kind, notify

from .delivery_fees import ATTRIBUTION, DeliveryFeeError, fee_for, quote
from .models import OrderRequest, OrderStatusChange, OrderTerms

logger = logging.getLogger(__name__)
Status = OrderTerms.Status
Role = OrderStatusChange.Role
MAX_TOTAL = Decimal("10000000000")
CENT = Decimal("0.01")
# What the Buyer chooses when proposing (ticket 12).
DELIVERY = "delivery"
BUYER_PICKUP = "buyer_pickup"
DELIVERY_CHOICES = (DELIVERY, BUYER_PICKUP)
# The Buyer must pay within this long after the Farmer accepts (ticket 10).
PAYMENT_WINDOW = timedelta(hours=24)
# How long the Buyer has after arrival to confirm or report a problem.
CONFIRM_WINDOW = timedelta(hours=24)
# Accepted Preorders on one Crop may take at most this share of the Farmer's
# expected harvest (ticket 11), to absorb normal estimation error.
PREORDER_CAP = Decimal("0.80")
# Statuses in which an Order's quantity is committed to the Buyer.
COMMITTED_STATUSES = (
    Status.ACCEPTED,
    Status.PAID,
    Status.PICKED_UP,
    Status.ARRIVED,
    Status.COMPLETED,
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
        .select_related("crop", "crop__crop_type", "crop__farm__user", "calendar")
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


class OrderFlowError(Exception):
    """A request the Order's current state does not allow."""

    def __init__(self, message, status_code=409, field=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.field = field


def money(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def produce_total(terms):
    return money(terms.quantity_kg * terms.agreed_price_per_kg)


def record(terms, status, by, role, note=""):
    """Set the Order Status and write it to the Order's history."""
    terms.status = status
    OrderStatusChange.objects.create(
        order_id=terms.order_id,
        status=status,
        changed_by=by,
        changed_by_role=role,
        note=note[:255],
    )
    Order.objects.filter(pk=terms.order_id).update(updated_at=timezone.now())


def crop_label(terms):
    crop = terms.crop
    if crop.crop_type_id and crop.crop_type:
        return crop.crop_type.crop_name or "produce"
    return terms.listing.listing_title or "produce"


def _notify(user, kind, title, body, terms):
    notify(user, kind, title, body, {"order_id": terms.order_id, "version": 3})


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


def locked_terms(order_id, **filters):
    terms = (
        OrderTerms.objects.select_for_update(of=("self",))
        .select_related("crop__crop_type", "listing", "order__buyer", "farmer")
        .filter(order_id=order_id, **filters)
        .first()
    )
    if terms is None:
        raise OrderFlowError("Order not found.", status_code=404)
    return terms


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
    if terms.is_preorder:
        terms.preorder_taken_kg = terms.quantity_kg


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
                terms.save(update_fields=["preorder_taken_kg", "stock_held"])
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
    recipients = getattr(settings, "STAFF_ALERT_EMAILS", [])
    if not recipients:
        return
    staff_body = (
        f"Crop #{first.crop_id} ({crop_label(first)}) was harvested short of its "
        "accepted Preorders. Its stock is now zero.\n\n"
        + "\n".join(lines)
        + "\n\nSettle the shortfall with the Farmer and Buyers by hand."
    )

    def send():
        try:
            send_mail(title, staff_body, settings.DEFAULT_FROM_EMAIL, recipients)
        except Exception:
            logger.exception("Could not email Staff about a Preorder shortfall")

    transaction.on_commit(send)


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
            delivered=fulfilment != OrderTerms.Fulfilment.BUYER_PICKUP,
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
        delivery_fee=fee_quote["delivery_fee"],
        proposed_at=now,
    )
    OrderRequest.objects.create(
        buyer=buyer, key=idempotency_key, fingerprint=key_fingerprint, order=order
    )
    record(terms, Status.PROPOSED, buyer, Role.BUYER)
    _notify(
        farmer,
        Kind.ORDER_PROPOSED,
        f"New order proposal: {quantity_kg} kg of {crop_label(terms)}",
        f"Order #{order.pk} at ₱{agreed_price_per_kg}/kg. Accept or decline it.",
        terms,
    )
    return terms, True


@transaction.atomic
def accept(farmer, order_id, pickup_date):
    """The Farmer accepts a Proposed Order: stock is held, Pickup Date set."""
    if pickup_date < timezone.localdate():
        raise OrderFlowError("Pickup date cannot be in the past.", 400, "pickup_date")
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
        ]
    )
    if terms.fulfilment == OrderTerms.Fulfilment.BUYER_PICKUP:
        # Paid on receipt (ticket 39): nothing is owed until it is collected.
        to_pay = (
            f"Collect it at the Farm; you pay ₱{payment_total(terms)} once you "
            "have collected it."
        )
    else:
        to_pay = f"Pay ₱{payment_total(terms)} within 24 hours to keep it."
    _notify(
        terms.order.buyer,
        Kind.ORDER_ACCEPTED,
        f"Order #{terms.order_id} accepted",
        f"The Farmer accepted your order of {terms.quantity_kg} kg of "
        f"{crop_label(terms)}; pickup on {pickup_date:%Y-%m-%d}. {to_pay}",
        terms,
    )
    return terms


@transaction.atomic
def decline(farmer, order_id, reason=""):
    terms = locked_terms(order_id, farmer=farmer)
    if terms.status != Status.PROPOSED:
        raise OrderFlowError("Only a proposed Order can be declined.")
    terms.decline_reason = (reason or "").strip()[:255]
    record(terms, Status.DECLINED, farmer, Role.FARMER, terms.decline_reason)
    terms.save(update_fields=["status", "decline_reason"])
    body = (
        f"The Farmer declined your order of {terms.quantity_kg} kg of "
        f"{crop_label(terms)}."
    )
    if terms.decline_reason:
        body += f" Reason: {terms.decline_reason}"
    _notify(
        terms.order.buyer,
        Kind.ORDER_DECLINED,
        f"Order #{terms.order_id} declined",
        body,
        terms,
    )
    return terms


@transaction.atomic
def withdraw(buyer, order_id):
    """The Buyer withdraws an Order before paying; any held stock is released."""
    terms = locked_terms(order_id, order__buyer=buyer)
    if terms.status not in (Status.PROPOSED, Status.ACCEPTED):
        raise OrderFlowError("Only an unpaid Order can be withdrawn.")
    release_stock(terms)
    record(terms, Status.WITHDRAWN, buyer, Role.BUYER)
    terms.save(update_fields=["status", "stock_held"])
    _notify(
        terms.farmer,
        Kind.ORDER_WITHDRAWN,
        f"Order #{terms.order_id} withdrawn",
        f"The Buyer withdrew their order of {terms.quantity_kg} kg of "
        f"{crop_label(terms)}.",
        terms,
    )
    return terms


def payment_due_by(terms):
    """When an Accepted Order lapses if it is still unpaid."""
    return terms.accepted_at + PAYMENT_WINDOW if terms.accepted_at else None


def check_payable(terms, now=None):
    """Raise OrderFlowError unless the Buyer can pay this Order now."""
    now = now or timezone.now()
    if terms.status == Status.PAID:
        raise OrderFlowError("This Order is already paid.")
    if terms.fulfilment == OrderTerms.Fulfilment.BUYER_PICKUP:
        # Paid on receipt (ticket 39): only once the Buyer has collected it.
        if terms.status != Status.PICKED_UP:
            raise OrderFlowError(
                "A Buyer Pickup is paid once you have collected it and the "
                "Farmer has marked it Picked Up."
            )
        return
    if terms.status != Status.ACCEPTED:
        raise OrderFlowError("Only an Accepted Order can be paid.")
    if payment_due_by(terms) <= now:
        raise OrderFlowError(
            "The 24 hours to pay this Order have passed, so it has lapsed."
        )


@transaction.atomic
def mark_paid(order_id, payment_reference):
    """The gateway confirmed the Payment, exactly once per Order.

    A Picked Up Buyer Pickup is paid on receipt (ticket 39): it becomes
    Completed. A Delivery still pays first: Accepted becomes Paid.

    Returns True if the Order changed, False if it was already Paid. Raises
    OrderFlowError if the Order can no longer be paid (it lapsed or was
    withdrawn first); the caller flags the money for a refund.
    """
    terms = locked_terms(order_id)
    if terms.status == Status.PAID:
        return False
    if terms.fulfilment == OrderTerms.Fulfilment.BUYER_PICKUP:
        if terms.status != Status.PICKED_UP:
            raise OrderFlowError(f"Order is {terms.get_status_display()}, not payable.")
        from .completion import complete  # completion builds on this module

        complete(terms, None, Role.SYSTEM, f"Paid: Payment {payment_reference}")
        return True
    if terms.status != Status.ACCEPTED:
        raise OrderFlowError(f"Order is {terms.get_status_display()}, not payable.")
    record(terms, Status.PAID, None, Role.SYSTEM, f"Payment {payment_reference}")
    terms.save(update_fields=["status"])
    title = f"Order #{terms.order_id} paid"
    _notify(
        terms.farmer,
        Kind.ORDER_PAID,
        title,
        f"The Buyer paid for {terms.quantity_kg} kg of {crop_label(terms)}. "
        f"Pickup Date: {terms.pickup_date}.",
        terms,
    )
    _notify(
        terms.order.buyer,
        Kind.ORDER_PAID,
        title,
        f"We received your Payment of ₱{payment_total(terms)}.",
        terms,
    )
    return True


@transaction.atomic
def mark_picked_up(order_id, by, role, **filters):
    """Whoever carries the Order collected the produce at the Farm:
    Paid -> Picked Up."""
    terms = locked_terms(order_id, **filters)
    if terms.status != Status.PAID:
        raise OrderFlowError("Only a Paid Order can be marked Picked Up.")
    record(terms, Status.PICKED_UP, by, role)
    terms.picked_up_at = timezone.now()
    terms.save(update_fields=["status", "picked_up_at"])
    _notify(
        terms.order.buyer,
        Kind.ORDER_PICKED_UP,
        f"Order #{terms.order_id} picked up",
        f"Your {terms.quantity_kg} kg of {crop_label(terms)} has left the Farm.",
        terms,
    )
    return terms


@transaction.atomic
def mark_arrived(order_id, by, role, photo_key, **filters):
    """The produce reached the Business, with a photo: Picked Up -> Arrived."""
    terms = locked_terms(order_id, **filters)
    if terms.status != Status.PICKED_UP:
        raise OrderFlowError("Only a Picked Up Order can be marked Arrived.")
    if not photo_key:
        raise OrderFlowError("A photo of the delivery is required.", 400, "photo")
    record(terms, Status.ARRIVED, by, role)
    terms.arrived_at = timezone.now()
    terms.arrival_photo_key = photo_key
    terms.save(update_fields=["status", "arrived_at", "arrival_photo_key"])
    _notify(
        terms.order.buyer,
        Kind.ORDER_ARRIVED,
        f"Order #{terms.order_id} arrived",
        f"Your {terms.quantity_kg} kg of {crop_label(terms)} was delivered. "
        "Confirm it, or report a problem, within 24 hours.",
        terms,
    )
    return terms


def payment_total(terms):
    """What the Buyer pays: produce at the Agreed Price plus the Delivery Fee.
    A Buyer Pickup has no Delivery Fee, so it pays for the produce only."""
    if terms.fulfilment == OrderTerms.Fulfilment.BUYER_PICKUP:
        return produce_total(terms)
    return produce_total(terms) + terms.delivery_fee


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


def lapse_due_orders(now=None):
    """Lapse every Accepted Order still unpaid PAYMENT_WINDOW after acceptance.

    A Buyer Pickup owes nothing until it is collected (ticket 39), so it never
    lapses unpaid. Each Order is handled in its own transaction and locked
    with SKIP LOCKED, so two runs at once never lapse (or release stock for)
    the same Order twice. Returns the number of Orders lapsed.
    """
    now = now or timezone.now()
    due_filter = {"status": Status.ACCEPTED, "accepted_at__lte": now - PAYMENT_WINDOW}
    pays_first = OrderTerms.objects.exclude(
        fulfilment=OrderTerms.Fulfilment.BUYER_PICKUP
    )
    due = pays_first.filter(**due_filter).values_list("order_id", flat=True)
    lapsed = 0
    for order_id in list(due):
        with transaction.atomic():
            terms = (
                pays_first.select_for_update(of=("self",), skip_locked=True)
                .select_related("crop__crop_type", "listing", "order__buyer", "farmer")
                .filter(order_id=order_id, **due_filter)
                .first()
            )
            if terms is None:
                continue
            release_stock(terms)
            record(terms, Status.LAPSED, None, Role.SYSTEM, "Not paid within 24 hours")
            terms.save(update_fields=["status", "stock_held"])
            title = f"Order #{terms.order_id} lapsed"
            body = (
                f"The order of {terms.quantity_kg} kg of {crop_label(terms)} was "
                "not paid within 24 hours of acceptance, so its stock was released."
            )
            _notify(terms.order.buyer, Kind.ORDER_LAPSED, title, body, terms)
            _notify(terms.farmer, Kind.ORDER_LAPSED, title, body, terms)
            lapsed += 1
    return lapsed


def mover_data(terms):
    """The Mover carrying a Mover Delivery, so the Buyer and Farmer can message
    its Manager; None until a Mover chooses it, and for other Orders."""
    if terms.fulfilment != OrderTerms.Fulfilment.MOVER:
        return None
    from movers.models import Delivery

    delivery = (
        Delivery.objects.select_related("mover")
        .filter(order_id=terms.order_id, released_at__isnull=True)
        .first()
    )
    if delivery is None:
        return None
    return {"name": delivery.mover.mover_name, "user_id": delivery.mover.user_id}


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
        "buyer_id": order.buyer_id,
        "farmer_id": terms.farmer_id,
        "is_preorder": terms.is_preorder,
        "fulfilment": terms.fulfilment,
        "quantity_kg": terms.quantity_kg,
        "agreed_price_per_kg": terms.agreed_price_per_kg,
        "produce_total": produce_total(terms),
        "distance_km": terms.distance_km,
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
        "confirm_by": (
            terms.arrived_at + CONFIRM_WINDOW
            if terms.status == Status.ARRIVED and not terms.problem_reported_at
            else None
        ),
        "problem_reported_at": terms.problem_reported_at,
        "problem_note": terms.problem_note or None,
        "completed_at": terms.completed_at,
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


TERMS_RELATED = ("order", "listing", "crop__crop_type")
