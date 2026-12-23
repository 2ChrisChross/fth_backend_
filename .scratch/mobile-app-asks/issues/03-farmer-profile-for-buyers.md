# 03: A Farmer's profile for Buyers

**Source:** the mobile team's guide "FTH backend guide: what the mobile app uses and when" (private folder, 2026-12-23), checked against fth-web-v3 by the lead the same day; the owner said "Continue" to the lead's proposal to build these four.

**Status:** resolved (branch mobile-03-04-profile-codes)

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

### 2026-12-23 — built (branch mobile-03-04-profile-codes)

Built `GET /api/businesses/farmers/{farmer_id}/` in
`businesses/farmer_profile.py` (`FarmerProfileView`, `farmer_profile_data`),
routed in `businesses/api_urls.py`. Body: `farmer_id`, `name`, `verified`,
`farms`, `farmer_rating`, `listings`. Tests: `businesses/test_farmer_profile.py`
(9: shape, the feed's ids open, items equal to the feed's, privacy over every
key and value, a Farmer named by their Farm, the 404s, a Farmer verified no
longer, Buyer-only, the rating summary equal to the feed's with 3 Ratings).

Decisions:
- **Who is found:** `shared.account_api.active_user(id, "Farmer")`, the same
  test as the authentication classes and the feed's `farmer_id` (verified,
  undeleted, role Farmer). `USERS` has no suspension flag, so "suspended" is
  covered only as not Verified (0 or 2) or removed. 404 body
  `{"detail": "Farmer not found."}`.
- **`name`:** the Party name's short form (`farmer_name(user, first Farm,
  short=True)`), because the page names the Farms; with no first or last
  name, the first Farm's name, then "the Farmer". Note: GLOSSARY says names
  go only to the parties of an Order; the ticket asks for the name on a
  page any verified Buyer can open, so it is shown (ARCHITECTURE §20 item 44).
- **`verified`:** always `true` (only a Verified Farmer gets a 200).
- **`farms`:** undeleted Farms by `farm_id`, flat
  `{"farm_name", "barangay", "municipality_city", "province"}` (the
  `area()` keys the feed's `farm_area` uses; "town" is `municipality_city`).
  No `farm_id`, as the ticket lists the four fields "only". A Farm with no
  address has `null` places.
- **`listings`:** `orderable_listings()` of that Farmer (so Preorder
  Listings too), by `listing_id` (the feed's default order), through
  `listings_v3_data`; not paginated.
- `farmer_rating`: `ratings.summary_of_user_id`, which the feed uses too.
