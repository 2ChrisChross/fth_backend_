# 13: Road distance

**What to build:** Farm to Home can work out the road distance from a Farm's pickup address to the Buyer's Business address using hosted OpenRouteService (ADR 0003). The distance is stored on the Order when the Delivery Fee is quoted, so later map changes never alter an agreed fee. Wherever a route is shown, it credits OpenStreetMap.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Given two addresses with GPS coordinates, the system returns a road distance in km.
- [x] A missing coordinate or a routing failure gives a clear error, never a made-up distance.
- [x] The OpenRouteService key comes from configuration, and the deploy docs list it.
- [x] Tests run without calling the real service.
- [x] Routes shown in any portal credit "© OpenStreetMap contributors".

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 13" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
- 2026-12-16 (Claude): Code review follow-up: Open Deliveries and the Mover portal show routes without the OpenStreetMap credit. Fix: ticket 30.
