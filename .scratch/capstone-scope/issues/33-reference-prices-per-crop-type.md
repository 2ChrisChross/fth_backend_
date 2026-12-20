# 33: Reference Prices per crop type for the price screen

**Source:** Frontend team request B3 (2026-12-20)

**What to build:** The app's price suggestion screen needs the Reference Price before a Listing exists. Add `GET /api/farmers/crop-types/{id}/reference-price/` (and `reference_price` on each `crop-types/` item) with the same shape as on `listings/{id}/pricing/` (ticket 03): low, high, market, observed on, source, `is_old`, or null.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Endpoint and field, same shape as ticket 03
- [ ] Tests: latest active price, retired ignored, old flagged, none → null
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
