# 42: Buyer Strikes, starting with withdrawals

**What to build:** A **Strike** can now be recorded against a Buyer as well as a Mover, and Staff see each Buyer's Strikes on the dashboard. The first rule that gives one is withdrawing:
- A Buyer can withdraw an Order until it is Picked Up.
- Withdrawing is free while the Order is Proposed, and free once Accepted until 24 hours before the Pickup Date. After that it gives the Buyer a Strike.
- Withdrawing returns held stock and releases any chosen Delivery. The Farmer and any Mover are notified.

**Blocked by:** 40

**Status:** ready-for-agent

- [ ] A Buyer can withdraw a Proposed or Accepted Order, but not one that is Picked Up or later.
- [ ] Withdrawing less than 24 hours before the Pickup Date records one Buyer Strike; earlier, none.
- [ ] A withdrawn Order returns its stock and frees its Delivery, and the Mover who chose it is notified.
- [ ] Staff see Buyer Strikes on the dashboard, as they do Mover Strikes.

## Comments
