# 08: Drivers and Carriers

**What to build:** A Mover Manager keeps records of their Drivers (name, contact, licence) in the Mover API and portal. Drivers are not Accounts and cannot sign in. When the Mover Manager starts a Trip, they pair one Driver with one Vehicle, and that pairing is the Trip's Carrier. A Trip no longer points at a signed-in user as its driver.

**Blocked by:** 06

**Status:** resolved

- [x] A Mover Manager can add, edit and remove Drivers for their own Mover only.
- [x] Starting a Trip requires one of the Mover's Drivers and one of its Vehicles.
- [x] A Driver or Vehicle can't be on two Trips that are in progress at the same time.
- [x] Existing Trips keep working after the migration.
- [x] Tests cover access by another Mover and double-booking.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 08" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
