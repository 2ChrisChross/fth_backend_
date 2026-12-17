# 49: Fulfilment rules live in one place

**What to build:** The code review of 2026-12-17 deferred this (docs/ARCHITECTURE.md §20 gap 15). The "is this a Buyer Pickup?" check is repeated wherever a rule depends on the Fulfilment: `order_flow` asks it in `propose`, `accept`, `check_payable`, `awaiting_status`, `in_awaiting_status` and `full_total`, and `orders_v3`'s quote and the Farmer's Picked Up endpoint ask it again. Each copy restates one of two rules: a Buyer Pickup has no Delivery and so no Delivery Fee, and it is paid at Picked Up rather than at Arrived. Give each Fulfilment's rules one home, such as methods or a mapping on the terms or on the Fulfilment choice, and have every site ask it. This is a refactor: no behaviour changes, and the existing tests are the safety net.

**Blocked by:** none

**Status:** resolved

- [x] Each Fulfilment's rules (delivered or not, so whether it has a Delivery Fee; the Order Status in which the Buyer pays) are written down once.
- [x] `propose`, `accept`, `check_payable`, `awaiting_status`, `in_awaiting_status`, `full_total`, the quote and the Farmer's Picked Up endpoint ask those rules instead of comparing with Buyer Pickup.
- [x] A test pins each Fulfilment's rules.
- [x] No behaviour changes: the existing tests pass unchanged.

## Comments

- 2026-12-17 (implementer, branch `ticket-49-51`): `OrderTerms.Fulfilment` has `delivered` and `paid_at`; `terms.fulfilment_rules` gives the choice for a stored Order. Every listed site asks them, and so does the dashboard's settle form (it showed the Delivery Fee by comparing with `"buyer_pickup"`). Left as identity checks, not rules: `fulfilment_for`, `lapses.uncollected` (only Buyer Pickups lapse) and the Mover-only filters. New `businesses/test_fulfilment_rules.py`; the settle form's text is now tested for both kinds. No migration. See CHANGES.md "Ticket 49".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3`; 541 tests and 25 portal JS tests pass there.
