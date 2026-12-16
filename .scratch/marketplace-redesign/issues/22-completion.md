# 22: Completion and Delivery Fee Payouts

**What to build:**
- When an Order is Arrived, the Buyer has 24 hours to confirm it or report a problem.
  - Confirming, or saying nothing for 24 hours, makes it **Completed**.
  - A reported problem goes to Staff for review by hand, and the Order waits.
- On Completed, the Delivery Fee Payout goes to whoever carried the Order: the Mover, or the Farmer.
- For a Buyer Pickup, the Farmer marks the Order Picked Up, which completes it.

**Blocked by:** 19, 21

**Status:** resolved

- [x] The Buyer can confirm or report a problem on their own Arrived Orders.
- [x] Arrived Orders with no report complete automatically after 24 hours (scheduled command).
- [x] A reported problem shows on the Staff dashboard and stops auto-completion.
- [x] The Delivery Fee Payout is sent once on Completed, to the Mover's or the Farmer's Payout number.
- [x] Buyer Pickup Orders complete when the Farmer marks them Picked Up.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 22" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
