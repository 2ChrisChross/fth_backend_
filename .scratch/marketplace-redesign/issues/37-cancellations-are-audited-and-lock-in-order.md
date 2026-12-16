# 37: Every cancellation is audited and locks in order

**What to build:** Two review findings (2026-12-16) on the cancellation code. That code is rewritten by ticket 25's build, so fix them on the new code, not the current one:
- Ticket 24 says "Every cancellation and refund is audited". Only Staff cancellations are. Automatic ones are not: an unclaimed Delivery ending in a refund or a switch to Buyer Pickup leaves no audit entry.
- `docs/ARCHITECTURE.md` sets the lock order: Order terms, then Payments, then Deliveries, then Trips. Cancelling locks Deliveries and Trips before Payments. The risk is low today, because the terms lock serialises it.

**Blocked by:** 45, 46, 47 (the build tickets from 25 that rewrite cancellation)

**Status:** ready-for-agent

- [ ] Every cancellation, whether by Staff, the Buyer or automatic, leaves an audit entry saying who or what caused it.
- [ ] Every refund that still exists after 25 leaves an audit entry.
- [ ] Cancellation takes its locks in the documented order.

## Comments
