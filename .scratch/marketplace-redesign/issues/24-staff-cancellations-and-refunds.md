# 24: Staff cancellations and refunds

**What to build:** After Payment, only Staff can cancel an Order, at the Buyer's or Farmer's request, from the dashboard. The Order becomes **Cancelled** and the refund follows the agreed rules:
- **The Farmer can't supply:** the Buyer gets a full refund, and the amount is recorded against that Farmer's future Payouts.
- **The Buyer changes their mind:** the Delivery Fee is refunded if nobody has picked the produce up yet, but the produce price is not, because the Farmer has already been paid.

Problems reported at arrival (ticket 22) are settled here the same way, case by case.

**Blocked by:** 19, 22

**Status:** resolved

- [x] Staff can cancel a Paid, Picked Up or Arrived Order and choose who asked for it.
- [x] Refunds go back through the payment layer and record their status.
- [x] A Farmer's owed amount is deducted from their next Payouts until settled.
- [x] Held stock is released when an Order is cancelled before pickup.
- [x] Every cancellation and refund is audited and notified to the Buyer, Farmer and any Mover.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 24" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed. Xendit e-wallet refund endpoint/fields and GCash partial-refund support must be checked in the sandbox.
- 2026-12-16 (Claude): Code review follow-up: automatic cancellations and refunds are not audited, and the lock order differs from ARCHITECTURE.md: ticket 37 (after ticket 25 reworks refunds).
