# 31: The Mover app can save its own pickup order on a Trip

**Source:** Frontend team request B6 (2026-12-20)

**What to build:** Today the server stores a pickup order only when it suggests one (ticket 13). The Mover app plans its own Farm collection order and needs to save it: `PATCH v3/trips/{id}/` (or `PUT v3/trips/{id}/stops/`) accepts `pickup_order_ids` (and the existing drop-off order) for a Planned Trip of the Mover's, sets `TripManifest.pickup_sequence` from it, and marks the route as the Mover's (not a suggestion). Every Order on the Trip must appear once; 409 unless Planned. A later "Suggest stop order" replaces it only when asked.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Endpoint accepts the app's pickup and drop-off order
- [ ] Validation: every Order once, Planned only, the Mover's Trip only
- [ ] Trip data says whether the order is the Mover's or suggested
- [ ] Tests: save, wrong set of Orders, not Planned, another Mover's Trip, suggest after save
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
