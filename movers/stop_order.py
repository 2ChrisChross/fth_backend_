"""The Suggested Stop Order of a Trip (capstone ticket 13). Pure: no database.

A truck collects everything before it delivers anything: all pickups first,
worked through so that the last Farm is the one nearest the drop-offs (the way
trucks collect before joining NLEX or TPLEX), then the drop-offs in order of
travel time. Built from a travel-time matrix:

1. A start: a last pickup and a first drop-off. The pickups are chained
   backwards from the last one, each time the Farm nearest the one after it
   (nearest neighbour); the drop-offs are chained forwards from the first,
   each time the nearest one.
2. Improvement, until nothing makes the whole route shorter: 2-opt
   (reversing a run of pickups, or a run of drop-offs) and moving one stop
   to another place among the pickups or among the drop-offs.
3. Steps 1 and 2 from several starts, the closest (last pickup, first
   drop-off) pairs first, as many as the Trip's size allows (all of them on a
   small Trip, one at 100 stops), keeping the shortest route.

Ties keep the order given, so the same Trip always gets the same order. A
leg with no road (None in the matrix) is never used; if every order needs
one, StopOrderError. It is a suggestion; the Mover may keep their own order.
"""

from typing import NamedTuple

MAX_STOPS = 100
NO_ROAD = float("inf")
# Smaller improvements than this are rounding, not a shorter route.
EPSILON = 1e-6
# How many starts a Trip gets: about as much work as one start on 100 stops.
WORK = MAX_STOPS**3


class StopOrderError(Exception):
    """No stop order can be suggested; the message is safe to show users."""


class StopPlan(NamedTuple):
    pickups: list  # places, in the order they are visited
    dropoffs: list
    seconds: float  # driving time from the first pickup to the last drop-off


def _leg(seconds, a, b):
    value = seconds[a][b]
    return NO_ROAD if value is None else value


def _route_seconds(path, seconds):
    return sum(_leg(seconds, a, b) for a, b in zip(path, path[1:]))


def _starts(pickups, dropoffs, seconds):
    """(last pickup, first drop-off) pairs, closest first; ties keep the
    order given. As many as the Trip's size allows."""
    pairs = [(p, d) for p in pickups for d in dropoffs]
    pairs.sort(key=lambda pair: _leg(seconds, *pair))
    size = len(pickups) + len(dropoffs)
    return pairs[: max(1, WORK // size**3)]


def _first_plan(pickups, dropoffs, seconds, last, first):
    chain = [last]
    left = [p for p in pickups if p != last]
    while left:
        nearest = min(left, key=lambda p: _leg(seconds, p, chain[0]))
        left.remove(nearest)
        chain.insert(0, nearest)
    chain.append(first)
    left = [d for d in dropoffs if d != first]
    while left:
        nearest = min(left, key=lambda d: _leg(seconds, chain[-1], d))
        left.remove(nearest)
        chain.append(nearest)
    return chain


def _changes(path, start, end):
    """Every route one change away within path[start:end]: a run reversed
    (2-opt), or one stop moved elsewhere in the run."""
    for i in range(start, end - 1):
        for j in range(i + 1, end):
            yield path[:i] + path[i : j + 1][::-1] + path[j + 1 :]
    for i in range(start, end):
        rest = path[:i] + path[i + 1 :]
        for j in range(start, end):
            if j not in (i, i + 1):
                at = j if j < i else j - 1
                yield rest[:at] + [path[i]] + rest[at:]


def _improve(path, segments, seconds):
    best = _route_seconds(path, seconds)
    improved = True
    while improved:
        improved = False
        for start, end in segments:
            for candidate in _changes(path, start, end):
                total = _route_seconds(candidate, seconds)
                if total < best - EPSILON:
                    path, best, improved = candidate, total, True
                    break
    return path, best


def suggest_stop_order(pickups, dropoffs, seconds):
    """A StopPlan for distinct pickup and drop-off places (indexes into the
    `seconds` matrix, where seconds[a][b] is the drive from a to b or None)."""
    if not pickups or not dropoffs:
        raise StopOrderError("A Trip needs at least one pickup and one drop-off.")
    if len(pickups) + len(dropoffs) > MAX_STOPS:
        raise StopOrderError(
            f"A stop order can be suggested for at most {MAX_STOPS} stops."
        )
    count, size = len(pickups), len(pickups) + len(dropoffs)
    best, total = None, NO_ROAD
    for last, first in _starts(pickups, dropoffs, seconds):
        path = _first_plan(pickups, dropoffs, seconds, last, first)
        path, seconds_taken = _improve(path, ((0, count), (count, size)), seconds)
        if best is None or seconds_taken < total - EPSILON:
            best, total = path, seconds_taken
    path = best
    if total == NO_ROAD:
        raise StopOrderError("No road route was found between some of the stops.")
    return StopPlan(path[:count], path[count:], total)
