"""The SMS Command parser (ADR 0007): a Text in, a Command or a ParseError out.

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


def no_args(words):
    return {}


def help_args(words):
    return {"topic": words[0].upper() if words else None}


def yes_args(words):
    if len(words) != 1 or not CODE.match(words[0]):
        raise ParseError("usage.yes")
    return {"code": words[0]}


GRAMMARS = {
    "HELP": help_args,
    "ORDERS": no_args,
    "YES": yes_args,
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
