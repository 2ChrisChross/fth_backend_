# 02: Calendar in the Listings list

**Source:** the mobile team's guide "FTH backend guide: what the mobile app uses and when" (private folder, 2026-12-23), checked against fth-web-v3 by the lead the same day; the owner said "Continue" to the lead's proposal to build these four.

**Status:** resolved (branch mobile-01-02-listings)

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

**2026-12-23 (builder):** built on branch `mobile-01-02-listings` (from
`fdcac2a`). Decisions:

- Each `GET listings/` item gains `calendar`, built by
  `listing_calendar_data()` with the same `ListingCalendarSerializer` the
  per-Listing route uses, so the fields are the same by construction (every
  field null when the Listing has no calendar, as that route answers).
- **A calendar that belongs to another Crop** (a data inconsistency the
  per-Listing route answers with `400`) gives `calendar: null` in the list,
  since one bad Listing must not fail the whole list.
- **No query per Listing:** `select_related("calendar")`, and the Crop Stage
  orderings (`crop_stage`, read from ENUMERATED_VALUES) are read once per
  page and passed in the serializer context (`stage_orderings`); without a
  context the serializer reads them itself, as before.
- **Only the list** carries it: `POST listings/` and `PATCH listings/{id}/`
  answer the listing object as before (adding it there would cost a query
  and the ticket asked for the list). `GET`/`PATCH listings/{id}/calendar/`
  unchanged.
- Tests: `farmers/test_listing_list_calendar.py` (each item equals the
  route's answer, the old fields are all still there, paginated items,
  the null case, and the query count is the same for 2 and 8 Listings).
