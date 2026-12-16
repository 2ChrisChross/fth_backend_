# 19: Farmer Payouts

**What to build:** When an Order's Payment clears, Farm to Home sends the Farmer's Payout (quantity times the Agreed Price) to the Farmer's Payout number through the payment layer. For a Preorder, the Payout waits until the Farmer reports the Crop as Ready for Delivery. Each Payout records its status, and Staff can see failed Payouts.

**Blocked by:** 11, 17, 18

**Status:** resolved

- [x] A Paid Order on harvested stock triggers the Farmer's Payout once.
- [x] A Paid Preorder's Payout is sent when its Crop reaches Ready for Delivery, not before.
- [x] A Farmer with no Payout number gets no Payout; the Order is flagged to Staff and the Farmer is notified.
- [x] Failed Payouts are visible to Staff and can be retried.
- [x] Tests run without calling the real gateway.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 19" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed. Xendit Payouts v2 fields must be checked in the sandbox before go-live.
