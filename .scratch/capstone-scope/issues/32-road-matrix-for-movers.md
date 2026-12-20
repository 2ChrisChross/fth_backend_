# 32: Road distances between a Trip's stops for the Mover app

**Source:** Frontend team request B7 (2026-12-20)

**What to build:** The Mover app plans routes with straight-line distance × a road factor. Give it road figures: `POST /api/movers/v3/road-matrix/` with up to 25 stops (latitude, longitude) returns km and minutes between every pair from `shared/routing.travel_matrix` (OpenRouteService, then OSRM; ADR 0006, 0007), cached, never guessed: 503 when no router answers, so the app keeps its own estimate. Movers only, throttled per Mover, with the OpenStreetMap attribution.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Endpoint for Movers, at most 25 stops, throttled
- [ ] 503 when no router answers; never a straight-line guess
- [ ] Tests: matrix returned, too many stops, bad pins, routers down, not a Mover
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
