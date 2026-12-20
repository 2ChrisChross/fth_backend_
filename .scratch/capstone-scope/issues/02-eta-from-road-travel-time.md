# 02: ETA from road travel time

**Paper:** Farmer 5, Bulk Buyer 4

**What to build:** Road distance today returns only kilometres (`shared/routing.py`). Extend it to return the travel time too: OpenRouteService gives `summary.duration`, OSRM gives `routes[0].duration`. Store `travel_minutes` with the Order beside `distance_km` when it is quoted (Buyer Pickups have none). The v3 Order (Buyer, Farmer) and the Mover's Delivery gain `eta`: before pickup, the Pickup Date plus travel time is shown as "arrives the same day" (no clock time is invented); after Picked Up, `picked_up_at` + `travel_minutes` gives a clock time. On a v3 Trip, `eta` per stop is worked out from the stop order (ticket 13 when present) and replaces the hand-typed Trip ETA as the default. Label it an estimate (Delimitation 6). Existing Orders without `travel_minutes` show no ETA rather than a guess.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Routing returns distance and duration from both sources; cache keeps both
- [ ] `travel_minutes` stored at proposal and fixed at acceptance with the distance
- [ ] `eta` on Buyer and Farmer Orders and Mover Deliveries; `null` when unknown
- [ ] Trip stops carry an ETA; the Mover can still type one
- [ ] Portals show ETA with the estimate label
- [ ] Tests with stubbed durations; no real router
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
