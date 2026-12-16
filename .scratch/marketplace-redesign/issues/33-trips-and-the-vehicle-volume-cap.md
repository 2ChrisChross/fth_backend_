# 33: Trips and the Vehicle's volume cap

**What to build:** Ticket 21 asks that a Trip stays "up to the Vehicle's weight and volume caps". Orders carry no volume, so Trips check only weight. Ticket 21 is marked resolved, and its own comment records the gap. Found in the 2026-12-16 review.

This needs a decision:
- **(a) Check volume too.** Give produce a volume (for example per kg for each Crop), so each Order has one and Trips check both caps.
- **(b) Weight only.** Remove volume from ticket 21, and keep the Vehicle's volume as information only.

Suggested: (b) for v3, and revisit if Movers report full vehicles below their weight cap.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The choice is recorded on this ticket and in ticket 21.
- [ ] If (a): Orders have a volume, a Trip refuses a Delivery that would pass either cap, and tests cover both caps.
- [ ] If (b): `docs/ARCHITECTURE.md` and the Vehicle's API docs say volume isn't enforced.

## Comments
- 2026-12-17 (user): Decided (b): Trips check weight only. Remove volume from ticket 21 and document that volume is not enforced.
