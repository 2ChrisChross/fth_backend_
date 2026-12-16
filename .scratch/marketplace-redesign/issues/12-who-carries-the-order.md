# 12: Who carries the Order

**What to build:** A Farmer can mark a Listing "Farmer delivers". When proposing an Order, the Buyer chooses either Delivery or **Buyer Pickup**. The result is recorded on the Order as one of three cases:
- **Buyer Pickup:** no Delivery Fee and no Mover.
- **The Farmer delivers:** the Listing says so and the Buyer chose Delivery.
- **Open Delivery:** a Mover will carry it.

**Blocked by:** 09

**Status:** resolved

- [x] A Farmer can set and clear "Farmer delivers" on their Listings.
- [x] Buyers see on the Listing whether the Farmer delivers.
- [x] Every v3 Order records which of the three cases applies, and it can't change after the Farmer accepts.
- [x] A Buyer Pickup Order has no Delivery Fee.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 12" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
