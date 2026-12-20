"""Farmers' SMS Commands (capstone tickets 16-18, ADR 0007).

``COMMANDS`` maps a command word to its handler, ``handler(sender, args) ->
Reply``; the words and their arguments come from ``shared/sms_parser.py``.
A command that changes something only asks for a Confirmation Code here and
names an action in ``ACTIONS``; ``YES <code>`` then runs
``action(sender, params) -> Reply``. Handlers and actions call the same
services as the Farmer API, so the rules are never written twice. A refusal
raises ``CommandRefused`` with a catalogue message.
"""

from decimal import Decimal

from django.db.models import Sum
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from shared.sms_catalogue import render
from shared.sms_confirmations import ask
from shared.sms_inbound import CommandRefused, Reply
from shared.sms_notifications import money, weight

from .marketplace import (
    CropListingInput,
    CropListingUpdate,
    ListingOperatingExpenseSerializer,
    add_expense,
    create_listing,
    listing_pricing_data,
    owned_listings,
    update_listing,
)
from .models import CropAlias, CropType, Farm
from .orders_v3 import farmer_terms

ORDER_STATUSES = ("proposed", "accepted")


def order_item(terms, language):
    from businesses.order_core import crop_label

    values = {
        "order": terms.order_id,
        "crop": crop_label(terms),
        "kg": weight(terms.quantity_kg),
        "price": money(terms.agreed_price_per_kg),
        "date": f"{terms.pickup_date:%m/%d}" if terms.pickup_date else "",
    }
    return render(f"orders.item_{terms.status}", language, **values)


def fit_items(items, language):
    """The ORDERS reply: every item if they fit one Text, else as many as
    fit, newest first, and how many there are."""
    whole = "; ".join(items)
    text = render("orders.list", language, items=whole)
    if whole in text:
        return Reply("orders.list", {"items": whole})
    shown = []
    for item in items:
        trial = "; ".join([*shown, item])
        # render() cuts what doesn't fit, so a cut item means it is full.
        if trial not in render(
            "orders.list_more", language, items=trial, count=len(items)
        ):
            break
        shown.append(item)
    return Reply("orders.list_more", {"items": "; ".join(shown), "count": len(items)})


def orders(sender, args):
    """ORDERS: the Farmer's proposed and accepted Orders, newest first."""
    terms = farmer_terms(sender.user).filter(status__in=ORDER_STATUSES)
    items = [order_item(item, sender.language) for item in terms.order_by("-order_id")]
    if not items:
        return Reply("orders.none")
    return fit_items(items, sender.language)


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


def crop_type_named(name):
    """The crop type a Farmer means: by its name, else by a Staff alias."""
    name = " ".join(name.split())
    found = CropType.objects.filter(crop_name__iexact=name).order_by("pk").first()
    if found is not None:
        return found
    alias = CropAlias.objects.filter(alias__iexact=name).select_related("crop_type")
    alias = alias.first()
    return alias.crop_type if alias else None


def farm_label(farm):
    return (farm.farm_name or "").strip() or f"F{farm.pk}"


def farms_text(farms):
    return ", ".join(f"F{farm.pk} {farm_label(farm)}".strip() for farm in farms)


def listing_input(params):
    return valid(
        CropListingInput(
            data={
                "farm_id": params["farm_id"],
                "crop_type_id": params["crop_type_id"],
                "title": params["crop"],
                "available_stock_kg": params["kg"],
                "price_per_kg": params["price"],
                "is_active": True,
            }
        )
    )


def list_command(sender, args):
    """LIST <crop> <kg> <price> [F<farm>]: a new Listing on the Farmer's Farm."""
    crop_type = crop_type_named(args["crop"])
    if crop_type is None:
        raise CommandRefused("reply.crop_unknown", crop=args["crop"])
    farms = list(
        Farm.objects.filter(user=sender.user, deleted_at__isnull=True).order_by("pk")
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
    listing_input(params)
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
    try:
        listing = create_listing(sender.user, listing_input(params))
    except Http404:
        raise CommandRefused("reply.no_farm") from None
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


def stock_command(sender, args):
    """STOCK <listing> <kg>: the harvested stock for sale."""
    listing = owned_listing(sender, args["listing"])
    params = {"listing": listing.pk, "kg": args["kg"]}
    valid(CropListingUpdate(data={"available_stock_kg": args["kg"]}))
    return confirm_with_code(
        sender,
        "stock",
        params,
        "confirm.stock",
        listing=listing.pk,
        crop=listing_crop(listing),
        kg=weight(args["kg"]),
    )


def change_listing(sender, listing_id, data):
    data = valid(CropListingUpdate(data=data))
    try:
        return update_listing(sender.user, listing_id, data)
    except Http404:
        raise CommandRefused("reply.listing_unknown", listing=listing_id) from None


def do_stock(sender, params):
    listing = change_listing(
        sender, params["listing"], {"available_stock_kg": params["kg"]}
    )
    return Reply(
        "done.stock",
        {
            "listing": listing.pk,
            "crop": listing_crop(listing),
            "kg": weight(listing.crop.available_stock_kg),
        },
    )


def price_command(sender, args):
    """PRICE <listing> <price>: a new price per kg."""
    listing = owned_listing(sender, args["listing"])
    valid(CropListingUpdate(data={"price_per_kg": args["price"]}))
    return confirm_with_code(
        sender,
        "price",
        {"listing": listing.pk, "price": args["price"]},
        "confirm.price",
        listing=listing.pk,
        crop=listing_crop(listing),
        price=money(args["price"]),
    )


def do_price(sender, params):
    listing = change_listing(
        sender, params["listing"], {"price_per_kg": params["price"]}
    )
    return Reply(
        "done.price",
        {
            "listing": listing.pk,
            "crop": listing_crop(listing),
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
    total = expense.listing.operating_expenses.aggregate(total=Sum("amount"))["total"]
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


COMMANDS = {
    "ORDERS": orders,
    "LIST": list_command,
    "STOCK": stock_command,
    "PRICE": price_command,
    "EXP": exp_command,
    "SUGGEST": suggest_command,
}

ACTIONS = {
    "list": do_list,
    "stock": do_stock,
    "price": do_price,
    "exp": do_exp,
}
