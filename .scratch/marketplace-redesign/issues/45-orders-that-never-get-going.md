# 45: Orders that never get going

**What to build:**
- **Unclaimed Delivery.** If no Mover has chosen a Delivery by its Pickup Date, the Buyer chooses between cancelling and switching to Buyer Pickup. Cancelling is free and gives no Strike, because it isn't their fault. Switching drops the Delivery Fee from what they'll owe.
- **A Buyer Pickup never collected.** If it isn't Picked Up within 3 days after its Pickup Date, it becomes **Lapsed**. Its stock goes back to the Crop, and the Buyer gets a Strike.

Reworks tickets 10 (Lapsed now means this) and 23 (no refunds).

**Blocked by:** 41, 42

**Status:** resolved

- [x] On the Pickup Date, the Buyer of an unclaimed Delivery is offered the two choices. Neither moves any money.
- [x] Cancelling ends the Order Cancelled, returns its stock and gives no Strike.
- [x] Switching makes it a Buyer Pickup with no Delivery Fee, removed from the Open Deliveries.
- [x] A Buyer Pickup not collected 3 days after its Pickup Date lapses exactly once, returns its stock, and gives the Buyer one Strike.

## Comments

- 2026-12-17 (implementer, branch `ticket-45`): built. The unchosen choice is now `{"choice": "cancel" | "buyer_pickup"}` (`"refund"` is 400); cancelling no longer goes through `cancellation.cancel()`, moves no money and gives no Strike. New `businesses/lapses.py`: `process_order_deadlines` lapses an Accepted Buyer Pickup from the 4th day after its Pickup Date (the Buyer has the date plus 3 days), once, returning stock, with one `uncollected_pickup` Buyer Strike and `order.lapsed` to Buyer and Farmer. Migration `businesses/0022_uncollected_pickup_strikes` (choices only). Open question: an unchosen Delivery whose Buyer never answers stays Accepted; the ticket doesn't say what happens to it.

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
