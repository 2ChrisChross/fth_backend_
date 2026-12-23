"""Farmers' SMS Commands (capstone tickets 16-19, 28 and 41, architecture
tickets 05, 08, 10 and 12; ADR 0008).

``COMMANDS`` maps a command word to its handler, ``handler(sender, args) ->
Reply``; the words and their arguments come from ``shared/sms_parser.py``.
A command that changes something only asks for a Confirmation Code here and
names an action in ``ACTIONS``; ``YES <code>`` then runs
``action(sender, params) -> Reply``. Handlers and actions call the same
services as the Farmer API, so the rules are never written twice. A refusal
raises ``CommandRefused`` with a catalogue message.
"""

from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace

from django.db.models import Sum
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from businesses.new_commitments import (
    CHANGE_LISTING,
    POST_LISTING,
    NewCommitmentRefused,
)
from businesses.order_notices import order_values
from shared.sms_catalogue import render
from shared.sms_confirmations import ask
from shared.sms_inbound import CommandRefused, Reply, sender_for
from shared.sms_notifications import money, weight
from shared.sms_parser import pickup_date
from shared.throttles import CodeAccountThrottle

from . import listings
from .crop_type_proposals import named
from .listings import owned_listings
from .marketplace import (
    ListingOperatingExpenseSerializer,
    add_expense,
    listing_pricing_data,
)
from .models import Farm
from .orders_v3 import (
    AcceptOrderSerializer,
    DeclineOrderSerializer,
    farmer_picked_up,
    farmer_terms,
)
from .shared_pickup import NotShareable, set_shared_pickup, shareable
from .sms_ratings import command_refused, refuse_if_waiting

ORDER_STATUSES = ("proposed", "accepted")

# The SMS Command for each of the Farmer's Available Actions that has one
# (architecture ticket 10): ORDERS names them as each Order's next steps.
# ``arrived`` and ``photo`` are done in the app.
NEXT_STEPS = {
    "accept": "orders.step_accept",
    "decline": "orders.step_decline",
    "picked_up": "orders.step_picked",
    "collected": "orders.step_picked",
}


def next_steps(terms, facts, now, language):
    """The SMS Commands the Farmer can send for the Order now, from their
    Available Actions (``businesses/order_policy.py``), e.g. "ACCEPT 12
    MM/DD or DECLINE 12"; "" if there are none."""
    from businesses.order_policy import available_actions, farmer_viewer

    steps = []
    for action in available_actions(terms, farmer_viewer(), now, facts):
        step = NEXT_STEPS.get(action.action)
        if action.available and step and step not in steps:
            steps.append(step)
    texts = [render(step, language, order=terms.order_id) for step in steps]
    joined = texts[0] if texts else ""
    for text in texts[1:]:
        joined = render("orders.steps_or", language, steps=joined, step=text)
    return joined


def order_item(terms, language, steps=""):
    from businesses.order_core import crop_label

    values = {
        "order": terms.order_id,
        "crop": crop_label(terms),
        "kg": weight(terms.quantity_kg),
        "price": money(terms.agreed_price_per_kg),
        "date": f"{terms.pickup_date:%m/%d}" if terms.pickup_date else "",
    }
    if steps:
        return render(
            f"orders.item_{terms.status}_next", language, **values, steps=steps
        )
    return render(f"orders.item_{terms.status}", language, **values)


def fitting(items, message_id, language, values):
    """As many of ``items`` as fit ``message_id``, at least one."""
    shown = items[:1]
    for item in items[1:]:
        trial = "; ".join([*shown, item])
        # render() cuts what doesn't fit, so a cut item means it is full.
        if trial not in render(message_id, language, items=trial, **values):
            break
        shown.append(item)
    return shown


def page_reply(items, page, language):
    """Page ``page`` of the ORDERS reply. Page 1: every item if they fit one
    Text, else as many as fit, newest first, and how many there are. Each
    page after it starts where the one before ended, fits as many again,
    and every page but the last ends with the command for the next
    (architecture ticket 12). Each item keeps its next steps, so more Orders
    than fit means fewer a page, never steps dropped (architecture ticket
    10)."""
    count, number = len(items), 1
    while True:
        first = number == 1
        last = "orders.list" if first else "orders.page_last"
        more = "orders.list_more" if first else "orders.page_more"
        values = {"count": count} if first else {"count": count, "page": number}
        whole = "; ".join(items)
        if whole in render(last, language, items=whole, **values):
            if number != page:
                return Reply("orders.page_none", {"page": page, "pages": number})
            if first:
                return Reply(last, {"items": whole})
            return Reply(last, {"items": whole, **values})
        values["next"] = number + 1
        shown = fitting(items, more, language, values)
        if number == page:
            return Reply(more, {"items": "; ".join(shown), **values})
        items, number = items[len(shown) :], number + 1


def orders(sender, args):
    """ORDERS [<page>]: the Farmer's proposed and accepted Orders, newest
    first, each with the SMS Commands they can send for it now, one Text a
    page."""
    from businesses.order_policy import facts_by_order

    terms = list(
        farmer_terms(sender.user)
        .filter(status__in=ORDER_STATUSES)
        .order_by("-order_id")
    )
    if not terms:
        return Reply("orders.none")
    facts = facts_by_order([item.order_id for item in terms])
    now = timezone.now()
    language = sender.language
    items = [
        order_item(
            item, language, next_steps(item, facts[item.order_id], now, language)
        )
        for item in terms
    ]
    return page_reply(items, args.get("page", 1), language)


def first_error(detail):
    """The first message of a DRF ValidationError's detail."""
    if isinstance(detail, dict):
        detail = next(iter(detail.values()), "")
    if isinstance(detail, list):
        return first_error(detail[0]) if detail else ""
    return str(detail)


def valid(serializer):
    """The serializer's validated data, or a refusal with its first error."""
    if not serializer.is_valid():
        raise CommandRefused("reply.not_done", detail=first_error(serializer.errors))
    return serializer.validated_data


def confirm_with_code(sender, action, params, message_id, **values):
    """Ask for a Confirmation Code and text it with the change's summary."""
    code = ask(sender.user, sender.phone, action, params)
    return Reply(message_id, {**values, "code": code}, secret=("code",))


# Ticket 17: Listings, stock and expenses.


def crop_type_named(name, farmer):
    """The crop type a Farmer means: by its name, else by a Staff alias.
    Of the Proposed Crop Types, only the Farmer's own are found (ticket 43)."""
    return named(name, farmer)


def farm_label(farm):
    return (farm.farm_name or "").strip() or f"F{farm.pk}"


def farms_text(farms):
    return ", ".join(f"F{farm.pk} {farm_label(farm)}".strip() for farm in farms)


# The SMS side of the Listing module (architecture ticket 05): the parser
# reads the words, and every rule is ``farmers.listings``'s. A refusal is
# texted as the catalogue reply it always was.


def listing_refused(refused, listing_id=None):
    """A ListingRefused as the CommandRefused that texts it."""
    if refused.code == listings.FARM_NO_PIN:
        return CommandRefused("reply.farm_no_pin", farm=farm_label(refused.farm))
    if refused.code == listings.LISTING_NOT_FOUND:
        return CommandRefused("reply.listing_unknown", listing=listing_id)
    if refused.code in listings.NOT_FOUND:
        # The Farm (or its crop type) went between LIST and YES.
        return CommandRefused("reply.no_farm")
    return CommandRefused("reply.not_done", detail=refused.message)


@contextmanager
def texted_refusals(sender, listing_id=None):
    """Turn a Listing operation's refusals into replies."""
    try:
        yield
    except NewCommitmentRefused as refused:
        raise command_refused(refused, sender.language) from None
    except listings.ListingRefused as refused:
        raise listing_refused(refused, listing_id) from None


def new_listing(params):
    """LIST's confirmed ``params`` as a NewListing: always shown."""
    return listings.NewListing(
        crop=listings.NewCrop(
            farm_id=params["farm_id"],
            crop_type_id=params["crop_type_id"],
            available_stock_kg=Decimal(params["kg"]),
        ),
        title=params["crop"],
        price_per_kg=Decimal(params["price"]),
        is_active=True,
    )


def list_command(sender, args):
    """LIST <crop> <kg> <price> [F<farm>]: a new Listing on the Farmer's Farm."""
    refuse_if_waiting(sender, POST_LISTING)
    crop_type = crop_type_named(args["crop"], sender.user)
    if crop_type is None:
        raise CommandRefused("reply.crop_unknown", crop=args["crop"])
    # The crop type's rule before the Farm is asked for, so a crop Farm to
    # Home doesn't sell is refused at once.
    with texted_refusals(sender):
        listings.refuse_unlistable(crop_type, "crop_type_id")
    farms = list(
        Farm.objects.filter(user=sender.user, deleted_at__isnull=True)
        .select_related("address")
        .order_by("pk")
    )
    if not farms:
        raise CommandRefused("reply.no_farm")
    if args["farm"] is not None:
        farm = next((farm for farm in farms if farm.pk == args["farm"]), None)
        if farm is None:
            raise CommandRefused(
                "reply.farm_unknown", farm=args["farm"], farms=farms_text(farms)
            )
    elif len(farms) > 1:
        return Reply("reply.which_farm", {"farms": farms_text(farms)})
    else:
        farm = farms[0]
    params = {
        "farm_id": farm.pk,
        "crop_type_id": crop_type.pk,
        "crop": crop_type.crop_name or args["crop"],
        "kg": args["kg"],
        "price": args["price"],
    }
    # Every rule, the map pin's included, before any code is sent.
    with texted_refusals(sender):
        listings.check_post(sender.user, new_listing(params))
    return confirm_with_code(
        sender,
        "list",
        params,
        "confirm.list",
        kg=weight(params["kg"]),
        crop=params["crop"],
        price=money(params["price"]),
        farm=farm_label(farm),
    )


def do_list(sender, params):
    with texted_refusals(sender):
        listing = listings.post(sender.user, new_listing(params))
    return Reply(
        "done.list",
        {
            "listing": listing.pk,
            "kg": weight(listing.crop.available_stock_kg),
            "crop": params["crop"],
            "price": money(listing.listing_price_per_kg),
        },
    )


def owned_listing(sender, listing_id):
    listing = (
        owned_listings(sender.user)
        .select_related("crop__crop_type", "calendar")
        .filter(pk=listing_id)
        .first()
    )
    if listing is None:
        raise CommandRefused("reply.listing_unknown", listing=listing_id)
    return listing


def listing_crop(listing):
    crop_type = listing.crop.crop_type
    return (crop_type.crop_name if crop_type else "") or listing.listing_title or ""


def stock_change(params):
    return listings.ListingChange(available_stock_kg=Decimal(params["kg"]))


def price_change(params):
    return listings.ListingChange(price_per_kg=Decimal(params["price"]))


def check_listing_change(sender, listing, changes):
    with texted_refusals(sender, listing.pk):
        listings.check_change(sender.user, listing.pk, changes)


def change_listing(sender, listing_id, changes):
    with texted_refusals(sender, listing_id):
        return listings.change(sender.user, listing_id, changes)


def stock_command(sender, args):
    """STOCK <listing> <kg>: the harvested stock for sale."""
    refuse_if_waiting(sender, CHANGE_LISTING)
    listing = owned_listing(sender, args["listing"])
    params = {"listing": listing.pk, "kg": args["kg"]}
    check_listing_change(sender, listing, stock_change(params))
    return confirm_with_code(
        sender,
        "stock",
        params,
        "confirm.stock",
        listing=listing.pk,
        crop=listing_crop(listing),
        kg=weight(args["kg"]),
    )


def do_stock(sender, params):
    """The stock is saved either way; a hidden Listing stays hidden, and the
    reply says so and how to put it back (architecture ticket 12)."""
    listing = change_listing(sender, params["listing"], stock_change(params))
    return Reply(
        "done.stock" if listing.is_active == 1 else "done.stock_hidden",
        {
            "listing": listing.pk,
            "crop": listing_crop(listing),
            "kg": weight(listing.crop.available_stock_kg),
        },
    )


def price_command(sender, args):
    """PRICE <listing> <price>: a new price per kg."""
    refuse_if_waiting(sender, CHANGE_LISTING)
    listing = owned_listing(sender, args["listing"])
    params = {"listing": listing.pk, "price": args["price"]}
    check_listing_change(sender, listing, price_change(params))
    return confirm_with_code(
        sender,
        "price",
        params,
        "confirm.price",
        listing=listing.pk,
        crop=listing_crop(listing),
        price=money(args["price"]),
    )


def do_price(sender, params):
    listing = change_listing(sender, params["listing"], price_change(params))
    return Reply(
        "done.price",
        {
            "listing": listing.pk,
            "crop": listing_crop(listing),
            "price": money(listing.listing_price_per_kg),
        },
    )


def off_command(sender, args):
    """OFF <listing>: take the Listing off sale (architecture ticket 08).
    Taking down is never a New Commitment, so it never waits (Q20)."""
    listing = owned_listing(sender, args["listing"])
    values = {"listing": listing.pk, "crop": listing_crop(listing)}
    if listing.is_active != 1:
        return Reply("reply.off_already", values)
    check_listing_change(sender, listing, listings.TAKE_DOWN)
    return confirm_with_code(
        sender, "off", {"listing": listing.pk}, "confirm.off", **values
    )


def do_off(sender, params):
    with texted_refusals(sender, params["listing"]):
        listing = listings.take_down(sender.user, params["listing"])
    return Reply("done.off", {"listing": listing.pk, "crop": listing_crop(listing)})


# The change the app's PATCH listings/<id>/ {"is_active": true} makes, so ON
# meets the same rules: not a take-down, so it is a New Commitment and waits
# while Ratings Due, and the Farm needs its map pin (architecture ticket 12).
PUT_ON_SALE = listings.ListingChange(is_active=True)


def on_command(sender, args):
    """ON <listing>: put a Listing the Farmer took off sale back on sale
    (architecture ticket 12). A deleted Listing is no longer theirs to
    choose, so it never comes back."""
    refuse_if_waiting(sender, CHANGE_LISTING)
    listing = owned_listing(sender, args["listing"])
    values = {"listing": listing.pk, "crop": listing_crop(listing)}
    if listing.is_active == 1:
        return Reply("reply.on_already", values)
    check_listing_change(sender, listing, PUT_ON_SALE)
    return confirm_with_code(
        sender, "on", {"listing": listing.pk}, "confirm.on", **values
    )


def do_on(sender, params):
    listing = change_listing(sender, params["listing"], PUT_ON_SALE)
    return Reply(
        "done.on",
        {
            "listing": listing.pk,
            "crop": listing_crop(listing),
            "kg": weight(listing.crop.available_stock_kg),
            "price": money(listing.listing_price_per_kg),
        },
    )


def expense_data(params):
    return {
        "tag": params["note"],
        "amount": params["amount"],
        "expense_date": timezone.localdate().isoformat(),
    }


def exp_command(sender, args):
    """EXP <listing> <amount> <note>: an operating expense, dated today."""
    listing = owned_listing(sender, args["listing"])
    params = {"listing": listing.pk, "amount": args["amount"], "note": args["note"]}
    valid(ListingOperatingExpenseSerializer(data=expense_data(params)))
    return confirm_with_code(
        sender,
        "exp",
        params,
        "confirm.exp",
        listing=listing.pk,
        amount=money(args["amount"]),
        note=args["note"],
    )


def do_exp(sender, params):
    try:
        expense = add_expense(sender.user, params["listing"], expense_data(params))
    except Http404:
        raise CommandRefused(
            "reply.listing_unknown", listing=params["listing"]
        ) from None
    except ValidationError as error:
        raise CommandRefused(
            "reply.not_done", detail=first_error(error.detail)
        ) from None
    total = expense.listing.operating_expenses.not_deleted().aggregate(
        total=Sum("amount")
    )["total"]
    return Reply(
        "done.exp",
        {
            "listing": expense.listing_id,
            "amount": money(expense.amount),
            "note": expense.tag,
            "total": money(total or Decimal("0")),
        },
    )


def suggest_command(sender, args):
    """SUGGEST <listing>: the price per kg the Farmer's expenses suggest (an
    estimate, as on the Pricing screen)."""
    listing = owned_listing(sender, args["listing"])
    pricing = listing_pricing_data(listing)
    if pricing["unavailable_reason"] == "no_expenses":
        return Reply("suggest.no_expenses", {"listing": listing.pk})
    if pricing["suggested_price_per_kg"] is None:
        return Reply("suggest.no_quantity", {"listing": listing.pk})
    return Reply(
        "suggest.price",
        {
            "listing": listing.pk,
            "crop": listing_crop(listing),
            "suggested": money(pricing["suggested_price_per_kg"]),
            "total": money(pricing["total_expenses"]),
            "kg": weight(pricing["expected_quantity_kg"]),
        },
    )


# Ticket 18: Orders, through businesses/order_flow.py as in the Farmer API.


def farmer_order(sender, order_id):
    """One of the sender's Orders; any other number is "no Order" alike."""
    terms = farmer_terms(sender.user).filter(order_id=order_id).first()
    if terms is None:
        raise CommandRefused("reply.order_unknown", order=order_id)
    return terms


def require_status(terms, status, change):
    """A courtesy check before asking for a code; order_flow checks again."""
    if terms.status != status:
        raise CommandRefused(
            "reply.order_status",
            order=terms.order_id,
            status=terms.get_status_display(),
            change=change,
        )


def flow(order_id, change):
    """Run an order_flow change, turning its refusals into replies."""
    from businesses.order_core import OrderFlowError

    try:
        return change()
    except Http404:
        raise CommandRefused("reply.order_unknown", order=order_id) from None
    except OrderFlowError as error:
        if error.status_code == 404:
            raise CommandRefused("reply.order_unknown", order=order_id) from None
        raise CommandRefused("reply.not_done", detail=error.message) from None


def accepted_date(args):
    from businesses.order_flow import check_pickup_date

    day = pickup_date(args["date"], timezone.localdate())
    if day is None:
        raise CommandRefused("usage.accept")
    day = valid(AcceptOrderSerializer(data={"pickup_date": day.isoformat()}))
    day = day["pickup_date"]
    flow(args["order"], lambda: check_pickup_date(day))
    return day


def accept_command(sender, args):
    """ACCEPT <order> <pickup date>: accept a proposed Order."""
    from businesses.models import OrderTerms

    terms = farmer_order(sender, args["order"])
    require_status(terms, OrderTerms.Status.PROPOSED, "accepted")
    day = accepted_date(args)
    values = order_values(terms.order_id)
    return confirm_with_code(
        sender,
        "accept",
        {"order": terms.order_id, "date": day.isoformat()},
        "confirm.accept",
        order=terms.order_id,
        kg=values["kg"],
        crop=values["crop"],
        price=values["price"],
        date=f"{day:%m/%d/%Y}",
    )


def do_accept(sender, params):
    from datetime import date

    from businesses.order_flow import accept

    day = date.fromisoformat(params["date"])
    flow(params["order"], lambda: accept(sender.user, params["order"], day))
    return Reply("done.accept", {"order": params["order"], "date": f"{day:%m/%d}"})


def decline_command(sender, args):
    """DECLINE <order> [reason]: decline a proposed Order."""
    from businesses.models import OrderTerms

    terms = farmer_order(sender, args["order"])
    require_status(terms, OrderTerms.Status.PROPOSED, "declined")
    reason = valid(DeclineOrderSerializer(data={"reason": args["reason"]}))["reason"]
    values = order_values(terms.order_id)
    return confirm_with_code(
        sender,
        "decline",
        {"order": terms.order_id, "reason": reason},
        "confirm.decline",
        order=terms.order_id,
        kg=values["kg"],
        crop=values["crop"],
        name=values["buyer"],
    )


def do_decline(sender, params):
    from businesses.order_flow import decline

    order_id = params["order"]
    flow(order_id, lambda: decline(sender.user, order_id, params["reason"]))
    return Reply("done.decline", {"order": order_id})


def picked_command(sender, args):
    """PICKED <order>: the Buyer collected a Buyer Pickup, or the Farmer set
    off with an Order they deliver. A Mover's Order is the Mover's to mark."""
    from businesses.models import OrderTerms

    terms = farmer_order(sender, args["order"])
    if terms.fulfilment == OrderTerms.Fulfilment.MOVER:
        raise CommandRefused("reply.mover_picks_up", order=terms.order_id)
    require_status(terms, OrderTerms.Status.ACCEPTED, "picked up")
    values = order_values(terms.order_id)
    collected = not terms.fulfilment_rules.delivered  # a Buyer Pickup
    return confirm_with_code(
        sender,
        "picked",
        {"order": terms.order_id},
        "confirm.collected" if collected else "confirm.picked",
        order=terms.order_id,
        kg=values["kg"],
        crop=values["crop"],
        amount=values["amount"],
    )


def do_picked(sender, params):
    order_id = params["order"]
    terms = flow(order_id, lambda: farmer_picked_up(sender.user, order_id))
    if not terms.fulfilment_rules.delivered:  # the Buyer collected it
        amount = order_values(order_id)["amount"]
        return Reply("done.collected", {"order": order_id, "amount": amount})
    return Reply("done.picked", {"order": order_id})


# Ticket 28: Shared pickup, the same rule as PUT v3/orders/<id>/shared-pickup/.


def shared_pickup_command(open_to_share):
    """SHARE <order> / NOSHARE <order>: whether the Farmer is open to a
    shared pickup with nearby Farms. Saying what is already so needs no
    code."""
    word = "share" if open_to_share else "noshare"

    def command(sender, args):
        terms = farmer_order(sender, args["order"])
        if not shareable(terms):
            raise CommandRefused("reply.not_shareable", order=terms.order_id)
        if terms.open_to_shared_pickup == open_to_share:
            return Reply(f"reply.{word}_already", {"order": terms.order_id})
        values = order_values(terms.order_id)
        return confirm_with_code(
            sender,
            word,
            {"order": terms.order_id},
            f"confirm.{word}",
            order=terms.order_id,
            kg=values["kg"],
            crop=values["crop"],
        )

    return command


def shared_pickup_action(open_to_share):
    word = "share" if open_to_share else "noshare"

    def action(sender, params):
        order_id = params["order"]
        terms = (
            farmer_terms(sender.user)
            .select_for_update(of=("self",))
            .filter(order_id=order_id)
            .first()
        )
        if terms is None:
            raise CommandRefused("reply.order_unknown", order=order_id)
        try:
            set_shared_pickup(terms, open_to_share)
        except NotShareable:
            raise CommandRefused("reply.not_shareable", order=order_id) from None
        return Reply(f"done.{word}", {"order": order_id})

    return action


# Ticket 41: Ratings by text, through businesses/ratings.py and
# businesses/ratings_due.py as in the Ratings API.

PARTY_WORDS = {"buyer": "Buyer", "mover": "Mover"}


def rating_order(sender, order_id):
    """What the Farmer rates on one of their Orders (``order_ratings_data``),
    refused unless it can still be rated."""
    from businesses.models import OrderTerms
    from businesses.ratings import order_ratings_data

    terms = farmer_order(sender, order_id)
    if terms.status != OrderTerms.Status.COMPLETED:
        raise CommandRefused("reply.rate_not_completed", order=order_id)
    item = order_ratings_data(terms, sender.user)
    if item is None:
        raise CommandRefused("reply.order_unknown", order=order_id)
    if not item["open"]:
        raise CommandRefused("reply.rate_closed", order=order_id)
    return item


def rate_command(sender, args):
    """RATE <order> [MOVER] <stars>: stars for the Buyer, or the Mover."""
    order_id, rated = args["order"], args["rated"]
    item = rating_order(sender, order_id)
    person = next((p for p in item["people"] if p["rated"] == rated), None)
    if person is None:
        raise CommandRefused("reply.rate_no_mover", order=order_id)
    if person["rating"] is not None and person["rating"]["no_opinion"]:
        # A skip is final for that Order (owner decision R19).
        raise CommandRefused(
            "reply.rate_skipped", order=order_id, party=PARTY_WORDS[rated]
        )
    if not person["can_answer"]:
        raise CommandRefused(
            "reply.rate_fixed", order=order_id, party=PARTY_WORDS[rated]
        )
    return confirm_with_code(
        sender,
        "rate",
        {"order": order_id, "rated": rated, "stars": args["stars"]},
        "confirm.rate",
        order=order_id,
        name=person["name"],
        party=PARTY_WORDS[rated],
        stars=args["stars"],
    )


def do_rate(sender, params):
    from businesses.ratings import answer

    order_id, rated, stars = params["order"], params["rated"], params["stars"]
    flow(order_id, lambda: answer(sender.user, order_id, rated, stars=stars))
    item = rating_order(sender, order_id)
    left = [p["rated"] for p in item["people"] if p["rating"] is None]
    values = {"order": order_id, "stars": stars, "party": PARTY_WORDS[rated]}
    if left:
        return Reply(f"done.rate_then_{left[0]}", values)
    return Reply("done.rate", values)


def skip_command(sender, args):
    """SKIP <order> / SKIP ALL: "No opinion" for everyone not yet answered.
    The code's text is the "Are you sure?" step (ticket 40)."""
    from businesses.ratings_due import due

    order_id = args["order"]
    if order_id is None:
        orders = [item["order_id"] for item in due(sender.user)]
        if not orders:
            return Reply("reply.skip_all_nothing")
        return confirm_with_code(
            sender,
            "skip_all",
            {"orders": orders},
            "confirm.skip_all",
            count=len(orders),
        )
    item = rating_order(sender, order_id)
    if all(person["rating"] is not None for person in item["people"]):
        return Reply("reply.skip_nothing", {"order": order_id})
    return confirm_with_code(
        sender, "skip", {"order": order_id}, "confirm.skip", order=order_id
    )


def do_skip(sender, params):
    from businesses.ratings_due import skip

    order_id = params["order"]
    flow(order_id, lambda: skip(sender.user, order_id))
    return Reply("done.skip", {"order": order_id})


def do_skip_all(sender, params):
    """Skips the Orders the code was texted for, as many as are still in their
    7 days: what the Farmer agreed to, not an Order due since."""
    from businesses.order_core import OrderFlowError
    from businesses.ratings_due import skip

    skipped = 0
    for order_id in params["orders"]:
        try:
            skip(sender.user, order_id)
        except OrderFlowError:
            continue  # its 7 days ended meanwhile, or it is no longer theirs
        skipped += 1
    return Reply("done.skip_all", {"count": skipped})


# Ticket 19: VERIFY, from the phone of an Account not Verified yet.


def code_tries_left(phone):
    """The verify-code/ limit per phone number (``code_account``), shared by
    texts from the same number."""
    throttle = CodeAccountThrottle()
    return throttle.allow_request(SimpleNamespace(data={"phone_number": phone}), None)


def verify_by_text(phone, code):
    """VERIFY <code>: the same check as verify-code/. Returns (Reply, user):
    the user is the Account the text is now known to come from, or None."""
    from .serializers import FarmerCodeRecoverySerializer
    from .verification import DOCUMENTS_PENDING, VALID, verify_farmer_code

    known = sender_for(phone)
    if known is not None:
        return Reply("verify.already"), known
    if not code:
        return Reply("usage.verify"), None
    if not code_tries_left(phone):
        return Reply("verify.too_many"), None
    serializer = FarmerCodeRecoverySerializer(
        data={"phone_number": phone, "verification_code": code}
    )
    if not serializer.is_valid():
        return Reply("verify.wrong"), None
    outcome, user = verify_farmer_code(
        phone, serializer.validated_data["verification_code"]
    )
    if outcome == VALID:
        return Reply("verify.done"), user
    if outcome == DOCUMENTS_PENDING:
        return Reply("verify.documents"), user
    return Reply("verify.wrong"), None


COMMANDS = {
    "ORDERS": orders,
    "ACCEPT": accept_command,
    "DECLINE": decline_command,
    "PICKED": picked_command,
    "SHARE": shared_pickup_command(True),
    "NOSHARE": shared_pickup_command(False),
    # New Commitments: the rate prompt instead while Ratings Due (tickets 41
    # and architecture 02: the commands and their Listing operations ask).
    "LIST": list_command,
    "STOCK": stock_command,
    "PRICE": price_command,
    "ON": on_command,  # architecture ticket 12
    # Never waits (architecture ticket 08, Q20).
    "OFF": off_command,
    "EXP": exp_command,
    "SUGGEST": suggest_command,
    "RATE": rate_command,
    "SKIP": skip_command,
}

ACTIONS = {
    "list": do_list,
    "stock": do_stock,
    "price": do_price,
    "off": do_off,
    "on": do_on,
    "exp": do_exp,
    "accept": do_accept,
    "decline": do_decline,
    "picked": do_picked,
    "share": shared_pickup_action(True),
    "noshare": shared_pickup_action(False),
    "rate": do_rate,
    "skip": do_skip,
    "skip_all": do_skip_all,
}
