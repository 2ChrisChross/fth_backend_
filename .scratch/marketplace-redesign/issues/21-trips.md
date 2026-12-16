# 21: Trips

**What to build:** A Mover Manager puts one or more of their chosen Deliveries on a Trip with one Carrier (Driver plus Vehicle), up to the Vehicle's weight cap. The Vehicle's volume cap is information only and is not checked (ticket 33). Deliveries on one Trip can have different Farms and different Buyers. The Mover marks each Delivery **Picked Up** at the Farm, and **Arrived** at the Business with a photo.

**Blocked by:** 08, 20

**Status:** resolved

- [x] A Trip accepts only the Mover's own chosen Deliveries, within the Vehicle's weight cap.
- [x] Each Delivery on a Trip moves Paid → Picked Up → Arrived independently.
- [x] Arrived requires a photo.
- [x] The Buyer is notified on Picked Up and Arrived.
- [x] A Farmer who delivers can also mark Picked Up and Arrived (with a photo) on their own Orders.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 21" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed. Gap: Orders carry no volume, so v3 Trips check only the weight cap (not volume).
- 2026-12-16 (Claude): Code review follow-up: only the weight cap is enforced (see the gap above). Decide on volume: ticket 33.
- 2026-12-17 (Claude): Ticket 33 decided (b): Trips check weight only. Volume is removed from this ticket; `docs/ARCHITECTURE.md` and `API_GUIDE.md` say the Vehicle's volume cap is information only.
