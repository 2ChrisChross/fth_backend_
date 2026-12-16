# 23: Releases, Strikes and unclaimed Deliveries

**What to build:**
- A Mover can release a Delivery they chose. Up to 24 hours before the Pickup Date, it simply becomes an Open Delivery again. Releasing it later, or not showing up at the Farm, gives the Mover a **Strike**.
- Staff see each Mover's Strikes on the dashboard.
- If a Paid Delivery stays Open for 48 hours, Staff are alerted.
- If it is still unclaimed on the Pickup Date, the Buyer chooses between a full refund and switching to Buyer Pickup with the Delivery Fee refunded.

**Blocked by:** 20

**Status:** resolved

- [x] Releasing early reopens the Delivery without a Strike.
- [x] Releasing within 24 hours of the Pickup Date reopens it and records a Strike.
- [x] Staff can record a no-show Strike.
- [x] Staff are alerted about Open Deliveries unclaimed for 48 hours.
- [x] On the Pickup Date, the Buyer of an unclaimed Delivery is offered the refund or Buyer Pickup choice.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 23" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed. Decision to check: when the Buyer takes a full refund because no Mover came, the Farmer's already-sent produce Payout is recorded as owed.
- 2026-12-16 (Claude): Code review follow-up: the unclaimed-Delivery refund was recorded against the Farmer. Superseded by paying on receipt: ticket 25.
