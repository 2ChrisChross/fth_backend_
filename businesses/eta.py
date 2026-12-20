"""ETA: when a delivered Order should reach the Business (capstone ticket 02).

An estimate, labelled as one (Delimitation 6), from the road travel time
quoted with the Delivery Fee (`OrderTerms.travel_minutes`):

- Accepted: the produce leaves the Farm on the Pickup Date, at a time nobody
  has set, so it "arrives the same day" (`arrives_at` is None). No clock time
  is invented.
- Picked Up: `picked_up_at` plus the travel time gives a clock time.

Anything else has no ETA (None): a Buyer Pickup, an Order not accepted yet or
already arrived, and an Order with no travel time (quoted before ticket 02,
or the router gave none). It is never guessed.
"""

from datetime import timedelta

from django.utils import timezone

from .models import OrderTerms

Status = OrderTerms.Status


def eta_data(arrives_on, arrives_at, travel_minutes):
    return {
        "estimate": True,
        "arrives_on": arrives_on,
        "arrives_at": arrives_at,
        "travel_minutes": travel_minutes,
    }


def order_eta(terms):
    """The Order's ETA as the API sends it, or None."""
    if terms.travel_minutes is None or not terms.fulfilment_rules.delivered:
        return None
    if terms.status == Status.ACCEPTED and terms.pickup_date is not None:
        return eta_data(terms.pickup_date, None, terms.travel_minutes)
    if terms.status == Status.PICKED_UP and terms.picked_up_at is not None:
        arrives_at = terms.picked_up_at + timedelta(minutes=terms.travel_minutes)
        return eta_data(
            timezone.localdate(arrives_at), arrives_at, terms.travel_minutes
        )
    return None
