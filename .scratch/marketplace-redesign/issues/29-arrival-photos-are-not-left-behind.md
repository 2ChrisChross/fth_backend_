# 29: Arrival photos aren't left behind when Arrived fails

**What to build:** When a Mover or Farmer marks an Order Arrived, the photo is copied to its permanent Delivery key before the Order is updated, outside any transaction. If marking it Arrived then fails, the copy stays in storage with nothing pointing to it. The upload rule (fth-r2-upload) is that on any failure, the upload deletes the copies it made. Found in the 2026-12-16 review.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] If marking Arrived fails after the photo was copied, the copy is deleted.
- [x] A successful Arrived keeps the photo, and the Order points at it.
- [x] Tests cover both the Mover's and the Farmer's Arrived with a simulated failure after the copy.

## Comments

- 2026-12-17 (implementer, branch `ticket-29`): Both Arrived endpoints now call `arrive_with_photo()` in `businesses/arrival_photos.py`, which deletes the copied photo if the Arrived step fails and deletes the pending upload only on success. Tests in `movers/test_trips_v3.py` simulate another request marking the Order Arrived during the copy, for the Mover and the Farmer, plus the success path for each. No migrations.

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
