"""Every SMS text Farm to Home sends, by message id and language (ADR 0007).

``CATALOGUE`` holds one dict per language, keyed by message id. English
(``en``) is the only language now and must have every message; two more
languages come later. Adding one means adding a dict here, nothing else:
``languages()`` (what an Account may choose) comes from these keys, and a
message a language lacks yet is sent in English.

Command words (HELP, ORDERS, YES, LIST, ...) are the same in every language,
so a translation keeps them as they are.

``render`` fills a message with values. Texts must fit one SMS: at most 160
characters of plain ASCII (GSM 7-bit; one "₱" or "ñ" would make the phone
network send the text as Unicode, with 70 characters per text). So values
are made plain ASCII ("Peñaranda" becomes "Penaranda") and money is written
"P49.00". Names and notes are cut to fit; numbers are never cut.
``shared/test_sms_catalogue.py`` renders every English message with the
longest realistic values.
"""

import string
import unicodedata

DEFAULT_LANGUAGE = "en"
SMS_LIMIT = 160

# The longest a free-text value may be in a text; render() cuts more if the
# whole text would still be too long. Other placeholders are numbers, dates
# and codes, which are never cut.
TEXT_WIDTHS = {
    "crop": 20,
    "name": 24,
    "farm": 24,
    "reason": 40,
    "note": 30,
    "word": 12,
    "items": 150,
    "farms": 150,
}
SHORTEST = 3
# Printable ASCII that a GSM phone shows as one character.
_NOT_GSM_BASIC = str.maketrans("", "", "[]{}~^\\|`")

CATALOGUE = {
    "en": {
        # Notifications (shared/sms_notifications.py), by notification kind.
        "order.proposed": (
            "FTH Order {order}: {name} proposes {kg}kg {crop} at P{price}/kg. "
            "Reply ACCEPT {order} MM/DD (pickup date) or DECLINE {order}"
        ),
        "order.accepted": (
            "FTH Order {order}: {kg}kg {crop} was accepted. Pickup {date}. "
            "You pay P{amount} once you have it."
        ),
        "order.declined": "FTH Order {order}: {kg}kg {crop} was declined. {reason}",
        "order.withdrawn": "FTH Order {order}: the Buyer withdrew {kg}kg {crop}.",
        "order.cancelled": (
            "FTH Order {order}: {kg}kg {crop} was cancelled. See the app for why."
        ),
        "order.picked_up": (
            "FTH Order {order}: your {kg}kg {crop} was picked up and is on its way."
        ),
        "order.payment_requested": (
            "FTH Order {order}: {kg}kg {crop} is with you. Pay P{amount} with "
            "GCash in the app, or report a problem there."
        ),
        "order.completed": "FTH Order {order}: {kg}kg {crop} is complete. Thank you.",
        "delivery.chosen": "FTH Order {order}: {name} will carry {kg}kg {crop}.",
        "payout.sent": (
            "FTH: Payout of P{amount} for Order {order} was sent to your GCash."
        ),
        # Replies to SMS Commands (shared/sms_inbound.py, ticket 16).
        "reply.help": (
            "FTH commands: ORDERS (your Orders). Changes are confirmed with "
            "YES <code>. Send HELP and a command, e.g. HELP ORDERS."
        ),
        "reply.help_other": (
            "FTH texts you updates on your Orders. Commands by text are for "
            "Farmers. Change your texts in the app under Profile."
        ),
        "reply.farmers_only": (
            "FTH: Commands by text are for Farmers. Please use the app for this."
        ),
        "reply.unknown": "FTH: {word} is not a command. Send HELP for the list.",
        "reply.unknown_sender": (
            "FTH: This number is not on a verified Farm to Home Account. To "
            "register, use the app or ask Farm to Home Staff."
        ),
        "reply.error": (
            "FTH: Something went wrong and nothing was changed. Please try again later."
        ),
        "reply.code_none_open": (
            "FTH: There is nothing to confirm. Codes last 10 minutes; send the "
            "command again for a new one."
        ),
        "reply.code_wrong": (
            "FTH: That code is not right. Reply YES and the 4-digit code we texted you."
        ),
        "reply.code_expired": (
            "FTH: That code has expired and nothing was changed. Send the "
            "command again for a new one."
        ),
        "reply.code_cancelled": (
            "FTH: Too many wrong codes, so nothing was changed. Send the command "
            "again for a new code."
        ),
        "usage.yes": (
            "FTH: To confirm a change, reply YES and the 4-digit code we texted "
            "you, e.g. YES 4821."
        ),
        "usage.orders": (
            "FTH: Send ORDERS for your proposed and accepted Orders: number, "
            "crop, kg, price, and the Pickup Date once accepted."
        ),
        "orders.none": "FTH: You have no proposed or accepted Orders.",
        "orders.list": "FTH Orders: {items}",
        "orders.list_more": "FTH {count} Orders, newest: {items}. More in the app.",
        "orders.item_proposed": "{order} {crop} {kg}kg P{price} new",
        "orders.item_accepted": "{order} {crop} {kg}kg P{price} pickup {date}",
    },
}


def languages():
    """The SMS languages an Account may choose: those in the catalogue."""
    return sorted(CATALOGUE)


def template(message_id, language=DEFAULT_LANGUAGE):
    """The message in ``language``, or in English if that language lacks it.
    An id English lacks is a programming error (KeyError)."""
    messages = CATALOGUE.get(language) or {}
    return messages.get(message_id) or CATALOGUE[DEFAULT_LANGUAGE][message_id]


def plain(value):
    """``value`` as printable plain ASCII on one line."""
    text = unicodedata.normalize("NFKD", str(value))
    text = text.encode("ascii", "ignore").decode("ascii").translate(_NOT_GSM_BASIC)
    return " ".join("".join(c for c in text if c.isprintable()).split())


def cut(value, width):
    return value[:width].rstrip(" ,;:-")


def render(message_id, language=DEFAULT_LANGUAGE, **values):
    """The text of ``message_id`` with ``values``, at most 160 characters of
    plain ASCII. Free text is cut to its width, then the longest is cut
    further while the text is too long."""
    pattern = template(message_id, language)
    names = {name for _, name, _, _ in string.Formatter().parse(pattern) if name}
    filled = {name: plain(values.get(name, "")) for name in names}
    for name in names & set(TEXT_WIDTHS):
        filled[name] = cut(filled[name], TEXT_WIDTHS[name])
    text = pattern.format(**filled)
    while len(text) > SMS_LIMIT:
        cuttable = [n for n in names & set(TEXT_WIDTHS) if len(filled[n]) > SHORTEST]
        if not cuttable:
            break
        longest = max(cuttable, key=lambda n: len(filled[n]))
        over = len(text) - SMS_LIMIT
        filled[longest] = cut(
            filled[longest], max(SHORTEST, len(filled[longest]) - over)
        )
        text = pattern.format(**filled)
    return " ".join(text.split())[:SMS_LIMIT]
