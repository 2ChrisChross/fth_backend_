"""Farmers' SMS Commands (capstone tickets 16-18, ADR 0007).

``COMMANDS`` maps a command word to its handler, ``handler(sender, args) ->
Reply``; the words and their arguments come from ``shared/sms_parser.py``.
A command that changes something only asks for a Confirmation Code here and
names an action in ``ACTIONS``; ``YES <code>`` then runs
``action(sender, params) -> Reply``. Handlers and actions call the same
services as the Farmer API, so the rules are never written twice. A refusal
raises ``CommandRefused`` with a catalogue message.
"""

from shared.sms_catalogue import render
from shared.sms_inbound import Reply
from shared.sms_notifications import money, weight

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


COMMANDS = {
    "ORDERS": orders,
}

ACTIONS = {}
