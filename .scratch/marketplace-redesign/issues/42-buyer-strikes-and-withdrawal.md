# 42: Buyer Strikes, starting with withdrawals

**What to build:** A **Strike** can now be recorded against a Buyer as well as a Mover, and Staff see each Buyer's Strikes on the dashboard. The first rule that gives one is withdrawing:
- A Buyer can withdraw an Order until it is Picked Up.
- Withdrawing is free while the Order is Proposed, and free once Accepted until 24 hours before the Pickup Date. After that it gives the Buyer a Strike.
- Withdrawing returns held stock and releases any chosen Delivery. The Farmer and any Mover are notified.

**Blocked by:** 40

**Status:** resolved

- [x] A Buyer can withdraw a Proposed or Accepted Order, but not one that is Picked Up or later.
- [x] Withdrawing less than 24 hours before the Pickup Date records one Buyer Strike; earlier, none.
- [x] A withdrawn Order returns its stock and frees its Delivery, and the Mover who chose it is notified.
- [x] Staff see Buyer Strikes on the dashboard, as they do Mover Strikes.

## Comments

- 2026-12-17 (implementer, branch `ticket-42`): Buyer Strikes are a separate `BUYER_STRIKES` table (`businesses.BuyerStrike`) with `businesses.strikes.strike_buyer()`; later tickets add a `Reason` and call it, and a unique (Order, reason) makes each rule record at most one Strike per Order. Withdrawing an Accepted Order less than 24 hours before the start of the Pickup Date records a `late_withdrawal` Strike (same cut-off as a Mover's late release, now shared); `withdraw/` returns `strike`, the Buyer's order has `withdraw_free_until`, and the Buyer portal warns first. Staff see Buyer Strikes on Marketplace Orders and on each Order's page. Migration `businesses.0020_buyer_strikes`. See CHANGES.md "Ticket 42".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
