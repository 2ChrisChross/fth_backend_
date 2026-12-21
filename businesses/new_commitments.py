"""The one check for New Commitments (architecture ticket 02; see GLOSSARY.md:
New Commitment, Ratings Due).

A New Commitment is anything that commits a person to something new
(``COMMITMENTS``): a Buyer proposing an Order; a Farmer posting a Listing or
changing its price or stock; a Mover choosing a Delivery or a Consolidation
Group, or planning a Trip. Each of those operations asks ``gate`` itself,
inside its own transaction, so no screen or SMS Command can reach one
without it:

- ``order_flow.propose`` (v3 ``orders/`` and ``orders/batch/``) and the older
  ``commerce.OrdersView`` (``orders/``, ``v2/orders/``): ``PROPOSE_ORDER``;
- the Listing module (``farmers.listings``, architecture ticket 05):
  ``post`` asks ``POST_LISTING``; ``change`` asks ``CHANGE_LISTING`` (taking
  a Listing down never asks: a rule of ``change``), and so do
  ``farmers.marketplace.ListingPricingView`` and ``ListingCalendarView``;
- ``movers.open_deliveries.choose``: ``CHOOSE_DELIVERY``;
  ``movers.consolidation_groups.choose_group``: ``CHOOSE_GROUP``;
  the Trip module's ``movers.trips.plan_trip`` (``v3/trips/``) and
  ``plan_v1_trip`` (the older ``trips/``): ``PLAN_TRIP``.

The gate refuses, in this order, with a reason code:

- ``ratings_due``: the person has Ratings Due (``ratings_due.due``); the
  refusal carries the Orders to rate;
- ``payment_overdue``: a Buyer's Payment for an earlier Order is overdue;
- ``unpaid_block``: an earlier Order of the Buyer's was closed as Unpaid and
  Staff have not lifted the block.

The last two hold only a Buyer's proposals. Work already under way (accepting
or declining Orders, picking up and delivering, paying, Problems, giving back
a Delivery, taking a Listing down) never asks.

The refusal is ``NewCommitmentRefused``. Adapters only translate it: the HTTP
one (``new_commitment_api``) answers 403 ``ratings_pending`` or 409 with the
message and ``code``; the SMS one (``farmers.sms_ratings``) texts the rate
prompt. The Order policy shows the same reason on a Mover's held ``choose``
and ``add_to_trip`` (``order_policy.mover_viewer``).

This module imports only ``order_core`` and ``ratings_due``, so every Order
module may import it at the top.
"""

from .order_core import awaiting_payment, unpaid_blocks
from .ratings_due import due

# The New Commitments (GLOSSARY: New Commitment), as their operations name
# them to the gate.
PROPOSE_ORDER = "propose_order"
POST_LISTING = "post_listing"
CHANGE_LISTING = "change_listing"
CHOOSE_DELIVERY = "choose_delivery"
CHOOSE_GROUP = "choose_group"
PLAN_TRIP = "plan_trip"
COMMITMENTS = (
    PROPOSE_ORDER,
    POST_LISTING,
    CHANGE_LISTING,
    CHOOSE_DELIVERY,
    CHOOSE_GROUP,
    PLAN_TRIP,
)
# Only these wait for the Buyer's Payments as well as for Ratings Due.
BUYER_COMMITMENTS = (PROPOSE_ORDER,)

# The reason codes, shared with the Available Actions (``order_policy``).
RATINGS_DUE = "ratings_due"
PAYMENT_OVERDUE = "payment_overdue"
UNPAID_BLOCK = "unpaid_block"

RATINGS_DUE_TEXT = (
    "Rate the people on your Completed Orders first, or skip them. Then try "
    "again. Ratings help everyone on Farm to Home find people they can trust."
)
PAYMENT_OVERDUE_TEXT = (
    "Your Payment for an earlier Order is overdue. Pay for it before proposing "
    "a new Order."
)
UNPAID_BLOCK_TEXT = (
    "An earlier Order of yours was closed as Unpaid. Contact Farm to Home "
    "before proposing a new Order."
)


class NewCommitmentRefused(Exception):
    """The person may not make this New Commitment now: ``code`` (a reason
    code above), ``message`` (English) and, for Ratings Due, ``orders``, the
    Orders to rate as ``GET ratings/due/`` lists them."""

    def __init__(self, code, message, orders=()):
        super().__init__(message)
        self.code = code
        self.message = message
        self.orders = list(orders)


def has_overdue_payment(buyer):
    """True while the Buyer has an Order whose 24 hours to pay ran out and
    which is still unpaid (ticket 43). Paying it, or Staff closing it, ends
    this."""
    return (
        awaiting_payment()
        .filter(order__buyer=buyer, payment_overdue_at__isnull=False)
        .exists()
    )


def has_unpaid_block(buyer):
    """True while an Order of the Buyer's closed as Unpaid still keeps them
    from proposing new Orders. Only Staff lift it
    (``payment_window.lift_unpaid_block``)."""
    return unpaid_blocks().filter(order__buyer=buyer).exists()


def refusal(user, commitment, now=None):
    """Why ``user`` may not make ``commitment`` now, as a
    NewCommitmentRefused, or None. ValueError for anything that is not a New
    Commitment."""
    if commitment not in COMMITMENTS:
        raise ValueError(f"{commitment!r} is not a New Commitment.")
    orders = due(user, now)
    if orders:
        return NewCommitmentRefused(RATINGS_DUE, RATINGS_DUE_TEXT, orders)
    if commitment in BUYER_COMMITMENTS:
        if has_overdue_payment(user):
            return NewCommitmentRefused(PAYMENT_OVERDUE, PAYMENT_OVERDUE_TEXT)
        if has_unpaid_block(user):
            return NewCommitmentRefused(UNPAID_BLOCK, UNPAID_BLOCK_TEXT)
    return None


def gate(user, commitment, now=None):
    """Raise NewCommitmentRefused unless ``user`` may make ``commitment`` now.
    Each New Commitment's operation calls it inside its own transaction."""
    refused = refusal(user, commitment, now)
    if refused is not None:
        raise refused
