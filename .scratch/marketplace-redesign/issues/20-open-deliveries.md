# 20: Open Deliveries

**What to build:** Movers see a list of **Open Deliveries**: Paid v3 Orders that are neither Buyer Pickup nor carried by the Farmer. Each shows the Pickup Date, pickup area, drop-off area, weight and Delivery Fee. A Mover chooses one, and it becomes theirs; two Movers can't choose the same Delivery. For v3 Orders, Buyers no longer pick a delivery company.

**Blocked by:** 06, 12, 17

**Status:** resolved

- [x] Only Paid Orders needing a Mover appear as Open Deliveries.
- [x] A Mover can choose an Open Delivery, and only one Mover can win it.
- [x] A chosen Delivery disappears from other Movers' lists.
- [x] The Buyer and Farmer are notified which Mover will carry the Order.
- [x] The v1/v2 delivery-company choice is untouched.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 20" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
