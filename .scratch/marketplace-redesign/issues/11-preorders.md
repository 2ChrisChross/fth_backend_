# 11: Preorders

**What to build:** A Buyer can propose a Preorder on a Listing whose Crop isn't harvested yet. Preorders are taken against the quantity the Farmer expects to harvest. All accepted Preorders on one Crop together may take at most 80% of that expected quantity. When the Farmer accepts a Preorder, the Pickup Date must fall within the Crop's harvesting window.

**Blocked by:** 09

**Status:** resolved

- [x] A Listing on an unharvested Crop with an expected quantity accepts proposals as Preorders.
- [x] Accepting a Preorder fails if it would push accepted Preorders past 80% of the expected quantity.
- [x] Accepting a Preorder requires a Pickup Date inside the harvesting window.
- [x] A Listing with no expected quantity does not accept Preorders.
- [x] Buyers can tell a Preorder from an Order on harvested stock.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 11" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
- 2026-12-16 (Claude): Code review follow-up: accepted Preorders never take stock once the harvest is entered, so a Crop can be oversold. Fix: ticket 26.
