# 48: A Buyer's record for Farmers and Movers

**What to build:** Farmers and Movers now carry the risk of a Buyer not paying, so they see the Buyer's record before committing: the Buyer's **Strike** count and their number of Completed Orders. The Farmer sees it on each proposal they're deciding on. Movers see it on each Open Delivery. It appears in the API and in both portals.

**Blocked by:** 42

**Status:** resolved

- [x] Proposals shown to a Farmer carry the Buyer's Strike count and Completed Orders count.
- [x] Open Deliveries carry the same record for the Buyer.
- [x] The Farmer and Mover portals show it.
- [x] Nothing else about the Buyer (contact name, phone number or address) is exposed beyond what is shown today.

## Comments

- 2026-12-17 (implementer, branch `ticket-48`): `buyer_record` (`{"strikes", "completed_orders"}`) is on every Farmer v3 Order and each Open Delivery (`GET open-deliveries/`), counted by `businesses/buyer_record.py` as subqueries. Completed Orders are v3 Orders in `completed` that aren't deleted; Strikes are every `BUYER_STRIKES` row. The Farmer portal's Order card and the Mover portal's Open Deliveries show "Buyer's record: 3 Completed Orders · 2 Strikes". No migration. See CHANGES.md "Ticket 48".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
