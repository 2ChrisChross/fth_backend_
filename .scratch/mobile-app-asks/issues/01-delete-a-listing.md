# 01: DELETE a Listing

**Source:** the mobile team's guide "FTH backend guide: what the mobile app uses and when" (private folder, 2026-12-23), checked against fth-web-v3 by the lead the same day; the owner said "Continue" to the lead's proposal to build these four.

**Status:** ready-for-agent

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
