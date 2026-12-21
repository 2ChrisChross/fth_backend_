"""Cancelling a v3 Order before it is Completed (tickets 23, 24, 37, 46, 47).

Staff cancel an Order at the Buyer's or the Farmer's request (``Requester``)
with ``order_flow.cancel``, one of the Order lifecycle's endings
(architecture ticket 03). (The Buyer of an Open Delivery nobody chose by its
Pickup Date cancels it themselves, ``order_flow.choose_after_unchosen``,
ticket 45.)
Buyers pay on receipt (ADR 0005), and paying completes the Order, so nothing
has been paid for an Order that can still be cancelled: cancelling moves no
money. No refund is made, nothing is recorded against the Farmer's future
Payouts, and whoever already carried the Order earns nothing for it.

- Staff decide whether the cancellation gives the Buyer a Strike.
- Cancelling is refused while the Buyer's Payment is in progress at the
  gateway (started in the last hour, ``order_policy.staff_cancel``); it
  waits until the Payment clears (which completes the Order) or fails. A
  cleared Payment from before ticket 41 is flagged for Staff.
- Stock held for the Order is returned when it is cancelled before pickup. A
  Mover's Delivery is released, and any Trip it was on moves on without it.
- The Buyer, the Farmer and any Mover are told.
- Every cancellation is audited, naming the Staff member (ticket 37).
"""


class Requester:
    """Who asked Staff to cancel the Order (audited as ``requested_by``)."""

    FARMER = "farmer"
    BUYER = "buyer"
    CHOICES = (
        (FARMER, "The Farmer asked"),
        (BUYER, "The Buyer asked"),
    )
