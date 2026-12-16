# 29: Arrival photos aren't left behind when Arrived fails

**What to build:** When a Mover or Farmer marks an Order Arrived, the photo is copied to its permanent Delivery key before the Order is updated, outside any transaction. If marking it Arrived then fails, the copy stays in storage with nothing pointing to it. The upload rule (fth-r2-upload) is that on any failure, the upload deletes the copies it made. Found in the 2026-12-16 review.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] If marking Arrived fails after the photo was copied, the copy is deleted.
- [ ] A successful Arrived keeps the photo, and the Order points at it.
- [ ] Tests cover both the Mover's and the Farmer's Arrived with a simulated failure after the copy.

## Comments
