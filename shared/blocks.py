"""Blocks stop new business (GLOSSARY: Block; business blocks tickets 01-02).

A Block is set from chat (``MESSAGE_BLOCKS``). While either of two people
blocks the other, they do no new business together: what one would see of
the other, or be told of, or could choose or name, is left out exactly as
if it weren't there. Nothing about hiding is stored: every answer reads the
live blocks, so it all shows again once neither blocks the other. Ended
blocks are in ``MESSAGE_BLOCK_HISTORY`` and never count.

Two forms of one question, "is there a live block either way between this
person and that one":

- ``without_blocked(queryset, person, *fields)``: a filter in the database
  (``NOT EXISTS`` per field), so a feed costs no query per row and none at
  all before it is read.
- ``block_pairs(user_ids, other_ids)`` and ``blocks_involving(user_ids)``:
  the pairs among many people, in one query, for code that already holds
  its rows (``blocked_with`` reads them for one person).
"""

from django.db.models import Exists, OuterRef, Q

from .models import MessageBlock


def live_blocks_with(user_id, other):
    """The live blocks between ``user_id`` and ``other`` (an id, or an
    ``OuterRef`` to one), whoever set them."""
    return MessageBlock.objects.filter(
        Q(blocker_id=user_id, blocked_id=other)
        | Q(blocker_id=other, blocked_id=user_id)
    )


def without_blocked(queryset, person, *fields):
    """``queryset`` less the rows whose person in any of ``fields`` (a path
    to a User id, as for ``OuterRef``) has a live block either way with
    ``person`` (a User or a User id). Unchanged when ``person`` is None."""
    if person is None:
        return queryset
    person_id = getattr(person, "pk", person)
    for field in fields:
        queryset = queryset.filter(
            ~Exists(live_blocks_with(person_id, OuterRef(field)))
        )
    return queryset


def block_pairs(user_ids, other_ids):
    """The live blocks between anyone in ``user_ids`` and anyone in
    ``other_ids``, as a set of ``(blocker_id, blocked_id)``, in one query
    (none when either is empty)."""
    user_ids, other_ids = set(user_ids), set(other_ids)
    if not user_ids or not other_ids:
        return set()
    return set(
        MessageBlock.objects.filter(
            Q(blocker_id__in=user_ids, blocked_id__in=other_ids)
            | Q(blocked_id__in=user_ids, blocker_id__in=other_ids)
        )
        .order_by()
        .values_list("blocker_id", "blocked_id")
    )


def blocks_involving(user_ids):
    """Every live block that anyone in ``user_ids`` set or is under, as a
    set of ``(blocker_id, blocked_id)``, in one query (none when empty)."""
    user_ids = set(user_ids)
    if not user_ids:
        return set()
    return set(
        MessageBlock.objects.filter(
            Q(blocker_id__in=user_ids) | Q(blocked_id__in=user_ids)
        )
        .order_by()
        .values_list("blocker_id", "blocked_id")
    )


def blocked_with(pairs, user_id):
    """The ids ``user_id`` has a live block with, either way, in
    ``pairs`` (``block_pairs``)."""
    return {
        other
        for blocker, blocked in pairs
        for person, other in ((blocker, blocked), (blocked, blocker))
        if person == user_id
    }
