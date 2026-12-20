# 02: ETA from road travel time

**Paper:** Farmer 5, Bulk Buyer 4

**What to build:** Road distance today returns only kilometres (`shared/routing.py`). Extend it to return the travel time too: OpenRouteService gives `summary.duration`, OSRM gives `routes[0].duration`. Store `travel_minutes` with the Order beside `distance_km` when it is quoted (Buyer Pickups have none). The v3 Order (Buyer, Farmer) and the Mover's Delivery gain `eta`: before pickup, the Pickup Date plus travel time is shown as "arrives the same day" (no clock time is invented); after Picked Up, `picked_up_at` + `travel_minutes` gives a clock time. On a v3 Trip, `eta` per stop is worked out from the stop order (ticket 13 when present) and replaces the hand-typed Trip ETA as the default. Label it an estimate (Delimitation 6). Existing Orders without `travel_minutes` show no ETA rather than a guess.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-02-eta)

- [x] Routing returns distance and duration from both sources; cache keeps both
- [x] `travel_minutes` stored at proposal and fixed at acceptance with the distance
- [x] `eta` on Buyer and Farmer Orders and Mover Deliveries; `null` when unknown
- [x] Trip stops carry an ETA; the Mover can still type one
- [x] Portals show ETA with the estimate label
- [x] Tests with stubbed durations; no real router
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- **Decisions made while building (owner may want to confirm):**
  - Travel time is rounded **up** to whole minutes, so an estimate never promises earlier than the router.
  - `eta` is `null` once the Order has Arrived (`arrived_at` says when), as well as before acceptance, for Buyer Pickups and without a travel time.
  - "Replaces the hand-typed Trip ETA as the default": a Trip's `eta` stays what the Mover typed; with none typed it is the last stop's clock-time ETA once there is one, flagged `eta_is_estimate: true`. Before any pickup there is no clock time, so it stays `null` (each stop still shows "the same day as pickup").
  - A route whose source sent a distance but no usable duration still prices the Delivery; only the ETA is left out (`travel_minutes: null`).
- **Deferred:** per-stop ETAs here use each Order's direct Farm-to-Business time. Ticket 13 adds route-based stop ETAs on a Trip with a Suggested Stop Order. The Buyer's and Farmer's Order `eta` keeps the direct time even when the Order rides a multi-stop Trip.
- The old road-distance cache key (`road_km:`) is no longer read; the first quote per pair of pins after deploy asks the router again.
