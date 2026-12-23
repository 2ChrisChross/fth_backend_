"""The SMS Command parser (ADR 0008): a Text in, a Command or a ParseError out.

Case and extra spaces never matter. An optional service keyword
(``SMS_KEYWORD``, default ``FTH``; empty means none) may come first, because
a shared provider number may deliver a text only if it starts with it: ``FTH
YES 4821`` and ``YES 4821`` are the same. The keyword alone, or an empty
text, asks for HELP.

Command words are English in every SMS language (the Message Catalogue only
translates replies). Each word has a grammar in ``GRAMMARS`` that turns the
words after it into the Command's ``args``, or raises ParseError with the
catalogue message to answer (usually that command's usage). Parsing only
reads the text: whether the sender may do it is the handler's business.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from django.conf import settings


@dataclass(frozen=True)
class Command:
    word: str
    args: dict = field(default_factory=dict)


class ParseError(Exception):
    def __init__(self, message_id, **values):
        super().__init__(message_id)
        self.message_id = message_id
        self.values = values


CODE = re.compile(r"^\d{4}$")
AMOUNT = re.compile(r"^\d{1,10}(\.\d{1,2})?$")
FARM = re.compile(r"^F(\d{1,9})$", re.IGNORECASE)
NUMBER = re.compile(r"^#?(\d{1,9})$")
MONTH_DAY = re.compile(r"^(\d{1,2})/(\d{1,2})$")
FULL_DATE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")


def amount(word):
    """A weight or a peso amount as typed: "1,000kg", "P45.50", "45".
    Returns the plain number as a string, or None. At most 2 decimals."""
    text = word.upper().replace(",", "")
    for prefix in ("PHP", "P", "\u20b1"):
        if text.startswith(prefix):
            text = text[len(prefix) :]
            break
    if text.endswith("KG"):
        text = text[:-2]
    return text if AMOUNT.match(text) else None


def record_number(word):
    """A Listing or Order number: "12" or "#12"."""
    match = NUMBER.match(word)
    return int(match.group(1)) if match else None


def help_args(words):
    return {"topic": words[0].upper() if words else None}


PAGE = re.compile(r"^\d{1,4}$")


def orders_args(words):
    """ORDERS [<page>]: page 1 (the newest) unless a page number follows
    (architecture ticket 12)."""
    if not words:
        return {"page": 1}
    if len(words) != 1 or not PAGE.match(words[0]) or int(words[0]) < 1:
        raise ParseError("usage.orders")
    return {"page": int(words[0])}


def yes_args(words):
    if len(words) != 1 or not CODE.match(words[0]):
        raise ParseError("usage.yes")
    return {"code": words[0]}


def list_args(words):
    """LIST <crop> <kg> <price> [F<farm>]: the crop may be several words."""
    farm = FARM.match(words[-1]) if words else None
    if farm:
        words = words[:-1]
    if len(words) < 3:
        raise ParseError("usage.list")
    kg, price = amount(words[-2]), amount(words[-1])
    crop = " ".join(words[:-2])
    if kg is None or price is None or amount(crop) is not None:
        raise ParseError("usage.list")
    return {
        "crop": crop,
        "kg": kg,
        "price": price,
        "farm": int(farm.group(1)) if farm else None,
    }


def listing_and_amount(name, usage):
    def grammar(words):
        if len(words) != 2:
            raise ParseError(usage)
        listing, value = record_number(words[0]), amount(words[1])
        if listing is None or value is None:
            raise ParseError(usage)
        return {"listing": listing, name: value}

    return grammar


def exp_args(words):
    """EXP <listing> <amount> <note>: the note may be several words."""
    if len(words) < 3:
        raise ParseError("usage.exp")
    listing, value = record_number(words[0]), amount(words[1])
    if listing is None or value is None:
        raise ParseError("usage.exp")
    return {"listing": listing, "amount": value, "note": " ".join(words[2:])}


def listing_only(usage):
    """<word> <listing>: one Listing number, else the command's usage."""

    def grammar(words):
        if len(words) != 1 or record_number(words[0]) is None:
            raise ParseError(usage)
        return {"listing": record_number(words[0])}

    return grammar


def pickup_date(word, today):
    """The date a Farmer typed: ``12/24`` (month/day) or ``2026-12-24``, or
    None when there is no such date. A month/day takes the year that puts it
    nearest ``today`` (Philippine time), so in late December ``01/05`` is next
    January and ``12/19`` is a day just gone, which ACCEPT then refuses."""
    full = FULL_DATE.match(word or "")
    if full:
        try:
            return date(*(int(part) for part in full.groups()))
        except ValueError:
            return None
    month_day = MONTH_DAY.match(word or "")
    if not month_day:
        return None
    month, day = (int(part) for part in month_day.groups())
    candidates = []
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            candidates.append(date(year, month, day))
        except ValueError:
            continue
    if not candidates:
        return None
    return min(candidates, key=lambda candidate: abs(candidate - today))


def is_date_word(word):
    return bool(MONTH_DAY.match(word) or FULL_DATE.match(word))


def accept_args(words):
    """ACCEPT <order> <pickup date>; the handler reads the date in Philippine
    time with pickup_date()."""
    if len(words) != 2 or record_number(words[0]) is None:
        raise ParseError("usage.accept")
    if not is_date_word(words[1]):
        raise ParseError("usage.accept")
    return {"order": record_number(words[0]), "date": words[1]}


def decline_args(words):
    """DECLINE <order> [reason]: the reason may be several words."""
    if not words or record_number(words[0]) is None:
        raise ParseError("usage.decline")
    return {"order": record_number(words[0]), "reason": " ".join(words[1:])}


def picked_args(words):
    if len(words) != 1 or record_number(words[0]) is None:
        raise ParseError("usage.picked")
    return {"order": record_number(words[0])}


def order_only(usage):
    """<word> <order>: one Order number, else the command's usage."""

    def grammar(words):
        if len(words) != 1 or record_number(words[0]) is None:
            raise ParseError(usage)
        return {"order": record_number(words[0])}

    return grammar


STARS = re.compile(r"^[1-5]$")
# Who RATE rates on an Order: the Buyer unless the Mover is named.
RATED_WORDS = {"BUYER": "buyer", "MOVER": "mover"}


def rate_args(words):
    """RATE <order> [MOVER|BUYER] <stars>: 1 to 5 stars, no comment."""
    if len(words) not in (2, 3) or record_number(words[0]) is None:
        raise ParseError("usage.rate")
    rated = "buyer"
    if len(words) == 3:
        rated = RATED_WORDS.get(words[1].upper())
        if rated is None:
            raise ParseError("usage.rate")
    if not STARS.match(words[-1]):
        raise ParseError("usage.rate")
    return {"order": record_number(words[0]), "rated": rated, "stars": int(words[-1])}


def skip_args(words):
    """SKIP <order> or SKIP ALL."""
    if len(words) == 1 and words[0].upper() == "ALL":
        return {"order": None}
    if len(words) != 1 or record_number(words[0]) is None:
        raise ParseError("usage.skip")
    return {"order": record_number(words[0])}


def arrived_args(words):
    """Arrived needs a photo, so it stays in the app."""
    raise ParseError("reply.arrived_in_app")


def verify_args(words):
    """VERIFY <code>: the Verification Code as printed, with or without its
    dash or spaces. An empty code is the handler's to answer, because VERIFY
    comes from a phone with no Verified Account yet."""
    return {"code": "".join(words)}


GRAMMARS = {
    "HELP": help_args,
    "ORDERS": orders_args,
    "YES": yes_args,
    # Ticket 17: Listings, stock and expenses.
    "LIST": list_args,
    "STOCK": listing_and_amount("kg", "usage.stock"),
    "PRICE": listing_and_amount("price", "usage.price"),
    "EXP": exp_args,
    "SUGGEST": listing_only("usage.suggest"),
    # Architecture ticket 08: taking a Listing down.
    "OFF": listing_only("usage.off"),
    # Architecture ticket 12: putting it back on sale.
    "ON": listing_only("usage.on"),
    # Ticket 18: Orders.
    "ACCEPT": accept_args,
    "DECLINE": decline_args,
    "PICKED": picked_args,
    "ARRIVED": arrived_args,
    # Ticket 28: Shared pickup.
    "SHARE": order_only("usage.share"),
    "NOSHARE": order_only("usage.noshare"),
    # Ticket 41: Ratings by text.
    "RATE": rate_args,
    "SKIP": skip_args,
    # Ticket 19: verifying an Account Staff registered.
    "VERIFY": verify_args,
}


def keyword():
    return (getattr(settings, "SMS_KEYWORD", "") or "").strip().upper()


def parse(text):
    """The Command in ``text``, or ParseError."""
    words = (text or "").split()
    if words and keyword() and words[0].upper() == keyword():
        words = words[1:]
    if not words:
        return Command("HELP", {"topic": None})
    word, rest = words[0].upper(), words[1:]
    grammar = GRAMMARS.get(word)
    if grammar is None:
        raise ParseError("reply.unknown", word=word)
    return Command(word, grammar(rest))
