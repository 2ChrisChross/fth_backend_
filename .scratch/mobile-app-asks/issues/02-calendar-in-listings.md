# 02: Calendar in the Listings list

**Source:** the mobile team's guide "FTH backend guide: what the mobile app uses and when" (private folder, 2026-12-23), checked against fth-web-v3 by the lead the same day; the owner said "Continue" to the lead's proposal to build these four.

**Status:** ready-for-agent

**Blocked by:** none

Farmer Home calls `listings/{id}/calendar/` once per Listing every 10 minutes (and Expenses/sales report do the same). Each item of `GET /api/farmers/listings/` should carry its calendar so the app can stop.

## What to build
- Add `calendar` to each item of `GET /api/farmers/listings/`, with exactly the body `GET listings/{id}/calendar/` returns today (same field names, including `land_preparation_*`, `planting_*`, `harvesting_*`, `expected_quantity_kg`, `crop_stage`). Add-only.
- No extra query per Listing (prefetch/select_related); a test checks the number of queries doesn't grow with the number of Listings.
- `GET listings/{id}/calendar/` stays as it is.

## Tests
HTTP test that each item's `calendar` equals the per-Listing route's answer; query-count test.

## Docs
API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md (tell the app it can drop the per-Listing calls), docs/ARCHITECTURE.md, docs/CHANGELOG.md.

## Comments
