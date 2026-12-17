# 37: Every cancellation is audited and locks in order

**What to build:** Two review findings (2026-12-16) on the cancellation code. That code is rewritten by ticket 25's build, so fix them on the new code, not the current one:
- Ticket 24 says "Every cancellation and refund is audited". Only Staff cancellations are. Automatic ones are not: an unclaimed Delivery ending in a refund or a switch to Buyer Pickup leaves no audit entry.
- `docs/ARCHITECTURE.md` sets the lock order: Order terms, then Payments, then Deliveries, then Trips. Cancelling locks Deliveries and Trips before Payments. The risk is low today, because the terms lock serialises it.

**Blocked by:** 45, 46, 47 (the build tickets from 25 that rewrite cancellation)

**Status:** resolved

- [x] Every cancellation, whether by Staff, the Buyer or automatic, leaves an audit entry saying who or what caused it.
- [x] Every refund that still exists after 25 leaves an audit entry.
- [x] Cancellation takes its locks in the documented order.

## Comments

- 2026-12-17 (implementer, branch `ticket-37`): Fixed on the v3 code after tickets 40-47. Every early end of an Order now leaves one audit entry naming who or what caused it (`caused_by`: `staff` with the Staff member, `buyer` or `system`): Staff cancel (`ORDER_CANCELLED_BY_STAFF`, now always written), Buyer withdraw (`ORDER_WITHDRAWN_BY_BUYER`), the unchosen-Delivery cancel (`ORDER_CANCELLED_BY_BUYER`), Lapsed (`ORDER_LAPSED`) and Unpaid (`ORDER_CLOSED_UNPAID_BY_STAFF`); Staff settling a Payment (`PAYMENT_SORTED_BY_STAFF`) adds `caused_by` and the Order. The switch to Buyer Pickup this ticket names is audited too (`ORDER_SWITCHED_TO_BUYER_PICKUP`). **Refunds:** v3 has none after ticket 47, so the "every refund" criterion applies to nothing; ticked on that basis. **Lock order:** ticket 46's rewrite already locks Order, Payments, Crop, Delivery, Trip; a new test pins it and fails if Payments move after Deliveries. See CHANGES.md "Ticket 37".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
