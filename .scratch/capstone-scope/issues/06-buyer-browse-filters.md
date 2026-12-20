# 06: Buyer browse filters

**Paper:** Bulk Buyer 2

**What to build:** `GET /api/businesses/v3/listings/` takes filters: `category`, `crop_type_id`, `province`, `municipality_city`, `kind` (`available` or `preorder`), `min_kg` (stock or Preorder room at least this), `max_price`, `harvest_from`/`harvest_to` for Preorders, and `freshness` (`fresh` only) once ticket 01 lands; and `sort` by `price`, `newest` or `harvest`. Filters combine with AND; an unknown value is a 400, not an empty list. The Buyer web Browse page shows them, search and the two most-used filters visible and the rest behind "Filters", as on Staff lists.

**Blocked by:** 01, 05

**Status:** resolved (branch cap-06-browse-filters)

- [x] Server-side filters and sort with validation
- [x] Pagination still works with filters
- [x] Buyer web filters
- [x] Tests per filter and combinations
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Built in `businesses/listing_filters.py`, in the style of ticket 09's Open Delivery filters (a serializer checks the query parameters; a 400 names each bad one; empty means not sent). Tests: `businesses/test_browse_filters.py` (HTTP), `businesses/test_buyer_dashboard.js` (web).
- Choices made where the ticket was open (owner may want to confirm):
  - `sort` takes `price` (lowest first), `-price` (highest first), `newest` (latest `created_at` first) and `harvest` = "ready soonest": Listings with stock first (latest harvest first), then Preorders by `harvesting_start`. Without `sort` the order stays `listing_id`, as before.
  - `harvest_from`/`harvest_to` keep Preorder Listings whose harvesting window **overlaps** the range and leave out Listings with stock; with `kind=available` they are a 400.
  - `province` and `municipality_city` take Region III catalogue names (case ignored) and match where `farm_area` says the produce is collected (pickup address, else the Farm's). A town outside the `province` sent is a 400. The catalogue covers Region III only, not the neighbouring areas Delimitation 1 also allows (see ARCHITECTURE §20 item 20).
  - `crop_type_id` must name an existing crop type (else 400), whatever its category.
  - Web: search, Crop, In stock or Preorder and Sort always shown; Category, Province, Town or city, Farm, At least kg, Price up to, Harvest from/to and Fresh only behind "Filters". Search and Farm still narrow in the browser (no server `search` or `farm` parameter).
- Each v3 Listing item adds `crop_type_id` and `category` (additive) so clients can offer the Crop and Category choices. No new GLOSSARY terms were needed.
- Deferred: `min_kg` (Preorder room) and `freshness` are worked out in Python after the database filters (ARCHITECTURE §20 item 23); a server-side search parameter; saved Buyer default filters (Movers have them; the ticket did not ask).
