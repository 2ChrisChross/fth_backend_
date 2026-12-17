"""Buyer Strikes (ticket 42) and the 24-hour notice both Buyers and Movers
must give before a Pickup Date.

A rule that gives a Buyer a Strike adds a ``BuyerStrike.Reason`` and calls
``strike_buyer`` inside the transaction that holds the Order's lock. The
rules (see GLOSSARY.md: Strike) are withdrawing late (``order_flow.withdraw``),
not paying within 24 hours (ticket 43, ``payment_window``), not collecting a
Buyer Pickup (ticket 45, ``lapses``) and Staff's choice on cancelling
(ticket 46, ``cancellation``). Refusing the produce at arrival without
reporting a Problem has no Strike of its own: it is not paying, which gives
the late-payment one. Mover Strikes are in ``movers.releases``.
"""

from datetime import datetime, time, timedelta

from django.utils import timezone

from .models import BuyerStrike

# Withdrawing (Buyer) or releasing a Delivery (Mover) closer than this to the
# start of the Pickup Date gives a Strike.
NOTICE = timedelta(hours=24)


def pickup_starts(terms):
    """The start of the Pickup Date, in local time."""
    return timezone.make_aware(datetime.combine(terms.pickup_date, time.min))


def strike_free_until(terms):
    """When pulling out of this Order stops being free, or None while it has
    no Pickup Date (a Proposed Order)."""
    if terms.pickup_date is None:
        return None
    return pickup_starts(terms) - NOTICE


def is_late(terms, now=None):
    """True once less than 24 hours are left before the Pickup Date."""
    until = strike_free_until(terms)
    return until is not None and (now or timezone.now()) >= until


def strike_buyer(terms, reason, note="", staff_user=None):
    """Record a Strike against the Order's Buyer. A second Strike for the same
    Order and Reason is not recorded; the first is returned."""
    strike, _ = BuyerStrike.objects.get_or_create(
        order_id=terms.order_id,
        reason=reason,
        defaults={
            "buyer": terms.order.buyer,
            "note": (note or "")[:255],
            "recorded_by": staff_user,
        },
    )
    return strike
