# 49: Fulfilment rules live in one place

**What to build:** The code review of 2026-12-17 deferred this (docs/ARCHITECTURE.md §20 gap 15). The "is this a Buyer Pickup?" check is repeated wherever a rule depends on the Fulfilment: `order_flow` asks it in `propose`, `accept`, `check_payable`, `awaiting_status`, `in_awaiting_status` and `full_total`, and `orders_v3`'s quote and the Farmer's Picked Up endpoint ask it again. Each copy restates one of two rules: a Buyer Pickup has no Delivery and so no Delivery Fee, and it is paid at Picked Up rather than at Arrived. Give each Fulfilment's rules one home, such as methods or a mapping on the terms or on the Fulfilment choice, and have every site ask it. This is a refactor: no behaviour changes, and the existing tests are the safety net.

**Blocked by:** none

**Status:** ready-for-agent

- [ ] Each Fulfilment's rules (delivered or not, so whether it has a Delivery Fee; the Order Status in which the Buyer pays) are written down once.
- [ ] `propose`, `accept`, `check_payable`, `awaiting_status`, `in_awaiting_status`, `full_total`, the quote and the Farmer's Picked Up endpoint ask those rules instead of comparing with Buyer Pickup.
- [ ] A test pins each Fulfilment's rules.
- [ ] No behaviour changes: the existing tests pass unchanged.

## Comments
