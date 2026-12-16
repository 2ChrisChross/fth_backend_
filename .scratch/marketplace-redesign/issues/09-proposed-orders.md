# 09: Proposed Orders (v3)

**What to build:** A new v3 Order flow:
- A Buyer proposes an Order on a Listing, for a quantity at an Agreed Price that may differ from the Listing price. The Order is **Proposed** and no stock is held.
- The Farmer sees their Proposed Orders and either accepts or declines.
  - Accepting sets the Pickup Date, holds the stock and makes the Order **Accepted**.
  - Declining makes it **Declined**.
- The Buyer can withdraw a Proposed or Accepted Order before paying, which makes it **Withdrawn** and releases any held stock.
- Every change of Order Status is recorded in the Order's history with who made it.

The v1 and v2 order endpoints keep their current behaviour.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] A Buyer can propose, list and withdraw their own v3 Orders.
- [x] A Farmer can list, accept (with a Pickup Date) and decline Orders on their own Listings only.
- [x] Stock is held only when the Farmer accepts, and accepting fails if the stock is no longer there.
- [x] Withdrawing an Accepted Order releases its stock.
- [x] Each status change writes a history entry.
- [x] The Farmer is notified of a proposal, and the Buyer is notified of acceptance or decline.
- [x] v1 and v2 order endpoints behave exactly as before.
- [x] API_GUIDE.md documents the v3 endpoints.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 09" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
