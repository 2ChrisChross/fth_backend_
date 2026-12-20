# 33: Reference Prices per crop type for the price screen

**Source:** Frontend team request B3 (2026-12-20)

**What to build:** The app's price suggestion screen needs the Reference Price before a Listing exists. Add `GET /api/farmers/crop-types/{id}/reference-price/` (and `reference_price` on each `crop-types/` item) with the same shape as on `listings/{id}/pricing/` (ticket 03): low, high, market, observed on, source, `is_old`, or null.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-30-33-farm-address-and-prices)

- [x] Endpoint and field, same shape as ticket 03
- [x] Tests: latest active price, retired ignored, old flagged, none → null
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- 2026-12-20 (agent): Decisions, taken without the owner (no one to ask):
  - `GET crop-types/{id}/reference-price/` answers `{"crop_type_id", "crop_name", "reference_price"}` rather than a bare object or a bare `null`, like `crop-types/{id}/calendar/`, so "none recorded" is `reference_price: null` in a `200` and not an empty body. `reference_price` itself is exactly the ticket 03 object.
  - Any existing crop type answers, even one with no supported category (as the calendar endpoint does); an unknown id is `404`.
  - The list reads every crop type's latest price in one Postgres `DISTINCT ON` query, so it does not grow with the number of crop types.
  - Web portal slice: the Farms page's Add crop dialog shows the chosen crop type's Reference Price under the crop picker, with the ticket 03 wording.
  - No new glossary terms (Reference Price already defined).

