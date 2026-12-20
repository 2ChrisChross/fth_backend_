# 32: Road distances between a Trip's stops for the Mover app

**Source:** Frontend team request B7 (2026-12-20)

**What to build:** The Mover app plans routes with straight-line distance × a road factor. Give it road figures: `POST /api/movers/v3/road-matrix/` with up to 25 stops (latitude, longitude) returns km and minutes between every pair from `shared/routing.travel_matrix` (OpenRouteService, then OSRM; ADR 0006, 0007), cached, never guessed: 503 when no router answers, so the app keeps its own estimate. Movers only, throttled per Mover, with the OpenStreetMap attribution.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-31-32-trip-order-and-road-matrix)

- [x] Endpoint for Movers, at most 25 stops, throttled
- [x] 503 when no router answers; never a straight-line guess
- [x] Tests: matrix returned, too many stops, bad pins, routers down, not a Mover
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

Decisions made while building (no one was available to ask; the conservative option was taken):
- **Request and answer shape:** `{"stops": [{"latitude", "longitude"}, ...]}`, 2 to 25 stops (one stop has no pairs). The answer is two square matrices, `km[a][b]` and `minutes[a][b]` in the order sent, `null` where no road joins two stops, plus `estimate: true` and `route_attribution`.
- **Errors follow Delivery Fees:** no router answering (or none configured) is 503; any other routing refusal (for example OSRM finding no road near a pin) is 400. Bad pins are refused by the serializer before any router is asked.
- **Throttle:** a new per-user scope `road_matrix`, 60/hour by default (`THROTTLE_ROAD_MATRIX`), so one Mover can't use up the free routers' fair use. The 7-day cache is `travel_matrix`'s own; a cached answer still counts toward the limit.
- **No Region III check** on the pins: the figures are only information for the app, and the routers refuse pins with no road nearby.
- **No new glossary term:** this is road distance, which the glossary already uses.
