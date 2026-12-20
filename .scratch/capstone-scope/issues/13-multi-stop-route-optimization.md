# 13: Multi-stop route optimization

**Paper:** Logistics 4

**What to build:** When a Mover plans a v3 Trip, the server can order its stops: all pickups first, sequenced so the truck works through the Farms and ends at the one nearest the drop-offs, the way trucks collect before joining NLEX or TPLEX; then drop-offs in order of travel time. Use a travel-time matrix from the road-distance sources (OSRM `table`, OpenRouteService `matrix`), a deterministic nearest-neighbour start and 2-opt improvement, capped at the 100 stops a Trip allows. `POST v3/trips/` takes `optimize: true`, and `POST v3/trips/{id}/optimize/` re-orders a Planned Trip. The response shows the stop order, pickup and drop-off, with total km and minutes. Trip manifests gain a pickup sequence beside the drop-off sequence. When no router answers, the Mover's own order is kept and the response says so. Label it a suggestion (Delimitation 6).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Matrix call in `shared/routing.py` for both sources, never a guess
- [ ] Optimizer with tests on fixed matrices (pickups before drop-offs, deterministic)
- [ ] Pickup sequence stored; Trip shows both sequences
- [ ] Mover web "Suggest stop order" button
- [ ] Tests
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
