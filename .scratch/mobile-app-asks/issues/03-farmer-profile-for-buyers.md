# 03: A Farmer's profile for Buyers

**Source:** the mobile team's guide "FTH backend guide: what the mobile app uses and when" (private folder, 2026-12-23), checked against fth-web-v3 by the lead the same day; the owner said "Continue" to the lead's proposal to build these four.

**Status:** ready-for-agent

**Blocked by:** none

The app calls `GET /api/businesses/farmers/{id}/` (with the feed's `farmer_id`) and, finding nothing, builds the Farmer's page from the marketplace feed.

## What to build
- `GET /api/businesses/farmers/{id}/` for a signed-in, verified Buyer: the Farmer's party name (GLOSSARY: Party name), whether Verified, their Farms (name, barangay, town, province only), their rating summary (the same shape as the feed's `farmer_rating`), and their active Listings (the same item shape as `GET v3/listings/`).
- **Never** a phone number, email, street, house number, map pin or GPS coordinates; a test checks none of these keys or values appear.
- 404 for an id that isn't an active, verified Farmer (deleted, unverified, suspended, or another role).
- `id` is the same `farmer_id` the feed sends; check `listing_farmer_id` in businesses/orders_v3.py.

## Tests
HTTP tests: shape; privacy (no contact or street data anywhere in the body); 404 cases; Listing items equal the feed's items for the same Listings.

## Docs
API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md.

## Comments
