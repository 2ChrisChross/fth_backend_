# 13: Multi-stop route optimization

**Paper:** Logistics 4

**What to build:** When a Mover plans a v3 Trip, the server can order its stops: all pickups first, sequenced so the truck works through the Farms and ends at the one nearest the drop-offs, the way trucks collect before joining NLEX or TPLEX; then drop-offs in order of travel time. Use a travel-time matrix from the road-distance sources (OSRM `table`, OpenRouteService `matrix`), a deterministic nearest-neighbour start and 2-opt improvement, capped at the 100 stops a Trip allows. `POST v3/trips/` takes `optimize: true`, and `POST v3/trips/{id}/optimize/` re-orders a Planned Trip. The response shows the stop order, pickup and drop-off, with total km and minutes. Trip manifests gain a pickup sequence beside the drop-off sequence. When no router answers, the Mover's own order is kept and the response says so. Label it a suggestion (Delimitation 6).

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-13-route-optimization)

- [x] Matrix call in `shared/routing.py` for both sources, never a guess
- [x] Optimizer with tests on fixed matrices (pickups before drop-offs, deterministic)
- [x] Pickup sequence stored; Trip shows both sequences
- [x] Mover web "Suggest stop order" button
- [x] Tests
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- **Decisions made while building (owner may want to confirm):**
  - The cap is **100 places** (distinct Farms and Businesses) per matrix, not 100 Deliveries. OpenRouteService's free matrix allows only 59 places; bigger Trips fall through to OSRM, and past 100 the Mover's order is kept.
  - Nearest-neighbour plus 2-opt alone was up to 25% worse than the best order on small test Trips. I added single-stop moves and several deterministic starts (closest last-pickup/first-drop-off pairs, as many as `100³ / size³`). On 300 random road-like Trips of 3 to 4 Farms and Businesses it matched the exact optimum every time, and it takes about 1 s at 100 stops.
  - Route stops are one entry per Order. Orders at the same Farm or Business follow each other with the same minutes, and sequences stay unique per Order.
  - `POST v3/trips/` with `optimize` asks the router only after the Trip is saved and its locks are released. A failed suggestion never fails the planning.
  - A Delivery leaving the Trip clears the suggestion and keeps the drop-off order.
  - After the first pickup, a stop's clock time is that pickup time plus the minutes along the route. Loading time at each Farm is not counted, so it is labelled an estimate.
- **Deferred:**
  - The Buyer's and Farmer's Order `eta` still uses the direct Farm-to-Business time even when the Order rides a Trip with a Suggested Stop Order; only the Mover's Trip stops follow the route.
  - The Mover web has the "Suggest stop order" button on Planned Trip cards, but no `optimize` checkbox in the Trip dialog (the API takes `optimize: true`).
  - No map of the route is drawn.
