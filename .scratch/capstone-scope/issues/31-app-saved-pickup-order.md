# 31: The Mover app can save its own pickup order on a Trip

**Source:** Frontend team request B6 (2026-12-20)

**What to build:** Today the server stores a pickup order only when it suggests one (ticket 13). The Mover app plans its own Farm collection order and needs to save it: `PATCH v3/trips/{id}/` (or `PUT v3/trips/{id}/stops/`) accepts `pickup_order_ids` (and the existing drop-off order) for a Planned Trip of the Mover's, sets `TripManifest.pickup_sequence` from it, and marks the route as the Mover's (not a suggestion). Every Order on the Trip must appear once; 409 unless Planned. A later "Suggest stop order" replaces it only when asked.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-31-32-trip-order-and-road-matrix)

- [x] Endpoint accepts the app's pickup and drop-off order
- [x] Validation: every Order once, Planned only, the Mover's Trip only
- [x] Trip data says whether the order is the Mover's or suggested
- [x] Tests: save, wrong set of Orders, not Planned, another Mover's Trip, suggest after save
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

Decisions made while building (no one was available to ask; the conservative option was taken):
- **Endpoint:** `PUT v3/trips/{id}/stops/`, not `PATCH v3/trips/{id}/` (no such v3 route exists, and v1's `PATCH trips/{id}/` changes status). The body mirrors the trip object: `pickup_order_ids` (required) and `order_ids` (drop-off order, optional, kept if left out).
- **No migration.** Whose order it is comes from what is stored: `stop_order_source` is `"suggested"` while `route_suggested_at` is set, else `"mover"`.
- **Saving a changed order drops the suggestion and its minutes** (they belong to the suggested route). Saving exactly the order already stored is a no-op, so an app that re-sends a suggestion it kept doesn't lose its ETAs.
- **A Delivery leaving keeps the Mover's own pickup order** for the rest (like the drop-off order); only a suggestion is cleared, as before.
- **The Mover website shows the saved pickup order** ("Pick up in this order") but has no editor for it; noted in ARCHITECTURE §20.
