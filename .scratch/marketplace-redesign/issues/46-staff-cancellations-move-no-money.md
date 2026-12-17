# 46: Staff cancellations move no money

**What to build:** Staff can cancel any Order before it is Completed, at the Buyer's or the Farmer's request. No money moves, because nothing has been paid. Staff decide whether the cancellation gives the Buyer a Strike. Nothing is recorded against the Farmer's future Payouts. If the Order was already Picked Up, whoever carried it gets nothing.

Reworks ticket 24.

**Blocked by:** 40, 42

**Status:** resolved

- [x] Staff can cancel any Order before Completed, choosing who asked and whether the Buyer gets a Strike.
- [x] Cancelling returns held stock (before Picked Up) and frees any Delivery, and notifies the Buyer, the Farmer and any Mover.
- [x] No refund and no amount owed is created.
- [x] Cancelling is refused while the Order's Payment is in progress at the gateway.

## Comments

- 2026-12-17 (implementer, branch `ticket-46`): done. `cancel()` takes any Order before Completed, moves no money (no refund, no amount owed, no Payout), and is refused while a Payment is `pending`. A cleared Payment (only the old pay-first state) is flagged `needs_refund` for Staff rather than refunded. Staff tick "Give the Buyer a Strike" to record a `staff_cancellation` Strike (migration `businesses.0022`). Refund and amount-owed code is left for ticket 47; its tests now start from a late-Payment refund or a directly recorded amount owed. Proposed Orders are included, reading "any Order before Completed" literally.

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
