# 31: Trips and money owed keep their history

**What to build:** Two places in the redesign delete domain rows outright, against the project rule that domain rows are soft-deleted (fth-add-endpoint). Found in the 2026-12-16 review:
- A Trip is deleted once it no longer has any Deliveries.
- A Farmer's owed amount is deleted once it is settled, which loses the record of what they owed and when it was paid back.

**Blocked by:** None (can start immediately). If ticket 25 removes owed amounts entirely, drop the second part.

**Status:** resolved

- [x] A Trip that ends up empty is marked as such rather than deleted, and no longer appears in the Mover's lists.
- [ ] A settled owed amount stays on record as settled, and Staff can see it.
- [x] Existing lists and totals leave out these rows as they do today.

## Comments
- 2026-12-17 (Claude): Ticket 25 drops amounts owed entirely (ticket 47 deletes them), so only the Trip part of this ticket remains.
- 2026-12-17 (Claude): Trip part implemented on branch `ticket-31`. An emptied Planned Trip is soft-deleted (`DELIVERY_TRIPS.deleted_at`, migration `logistics.0013_trip_soft_delete`), left out of `GET /api/movers/trips/`, and no longer holds its Driver or Vehicle (`DeliveryTrip.objects.in_progress()`; the `uq_driver_one_trip_in_progress` index now ignores removed Trips). The owed-amount criterion is left unticked on purpose: amounts owed are out of scope because ticket 47 deletes them, so they were not touched. Details under "Ticket 31" in `.scratch/marketplace-redesign/CHANGES.md`.

- 2026-12-17 (Claude): Resolved. The unticked criterion no longer applies: amounts owed were removed with refunds in ticket 47. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
