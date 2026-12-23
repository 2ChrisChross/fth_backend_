# 01: DELETE a Listing

**Source:** the mobile team's guide "FTH backend guide: what the mobile app uses and when" (private folder, 2026-12-23), checked against fth-web-v3 by the lead the same day; the owner said "Continue" to the lead's proposal to build these four.

**Status:** resolved (branch mobile-01-02-listings)

**Blocked by:** none

The app's "Remove listing" sends `DELETE /api/farmers/listings/{id}/` and gets 405 today; it then tells the Farmer to hide it instead.

## What to build
- `DELETE /api/farmers/listings/{id}/` (the Farmer's own Listing; same 404 as PATCH otherwise) removes it for good: taken off sale (as `listings.take_down`) and marked deleted (`deleted_at`, which the model already has), so it no longer appears in the Farmer's `listings/`, the marketplace feed, or anywhere a Listing is chosen. Answer 204.
- Its past and current Orders are kept and carry on, exactly as after taking it down; Order, Payout and history screens still show its crop/name.
- Like taking down, it is **not** a New Commitment: never gated by Ratings Due (GLOSSARY: New Commitment).
- Deleting an already-deleted Listing answers 404.
- Staff pages that list Listings show a deleted one as deleted (or leave it out), consistently; check `dashboard/` Listing pages.
- Go through the Listing module (`farmers/listings.py`), not the view.

## Tests
Module test; HTTP test (204, gone from listings/ and the feed, Order still readable by Buyer and Farmer, not gated while Ratings Due, 404 for someone else's and for a second delete).

## Docs
API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md.

## Comments

**2026-12-23 (builder):** built on branch `mobile-01-02-listings` (from
`fdcac2a`). Decisions:

- **`deleted_at` was not on the model** (the ticket thought it was): added
  `MarketplaceListing.deleted_at` (nullable) in `farmers.0027_listing_deleted_at`,
  with a database constraint `listing_deleted_is_inactive` (a deleted
  Listing has `is_active` 0). Soft delete: the row stays because
  `ORDER_TERMS.listing` protects it and Orders, Payouts and history name it.
- **The module:** `listings.delete(user, listing_id, now)` is `take_down`
  then `deleted_at = now`, in one transaction, so it has exactly the
  take-down rules (never the New Commitment gate; `listing_not_found` for
  one not the Farmer's). The view's `delete_listing()` only translates the
  refusal with `http_error()`: the same `404 {"detail": "No
  MarketplaceListing matches the given query."}` as PATCH, also for a
  second delete.
- **"Gone" means `owned_listings()` leaves it out**, so every Farmer route
  of a deleted Listing (`PATCH`, `calendar/`, `expenses/`, `pricing/`)
  answers 404, as do the SMS Commands (`reply.listing_unknown`); it can
  never be put back on sale. `orderable_listings()` (v3 feed, quote,
  proposing) and `available_listings()` (v1/v2 feed) filter `deleted_at`
  explicitly too, though `is_active` 0 already kept it out.
- **Orders carry on exactly as after taking down**: the Order lifecycle
  never checks `is_active`, so a proposed Order can still be accepted or
  declined after the delete (tested).
- **Staff Listings page** (`/dashboard/listings/`, the only Staff page that
  lists Listings) keeps showing it, marked **Deleted** instead of "Not
  active"; the status filter counts it as not active (no new filter).
  The Staff simulator's Farmer API still allows only GET/POST/PATCH, so it
  doesn't offer DELETE (ARCHITECTURE §20 item 44). Other Staff pages show
  Listings only through Orders, which keep them.
- No undo; a Crop once listed keeps its crop type even if all its Listings
  are deleted (as before).
- Tests: `farmers/test_listings.py` (`DeletingTests`, and
  `NewCommitmentTests.test_deleting_never_asks`),
  `farmers/test_listing_delete.py` (HTTP), and
  `dashboard/test_monitoring_pages.py` (`test_a_deleted_listing_shows_as_deleted`).
