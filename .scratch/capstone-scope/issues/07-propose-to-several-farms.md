# 07: Propose to several Farms at once

**Paper:** Bulk Buyer 2 (selection from one or more farmers)

**What to build:** A Buyer can select produce from several Listings, possibly from different Farms, and propose them together. `POST /api/businesses/v3/orders/batch/` takes a list of the same items as `POST v3/orders/` (each with its own `idempotency_key`) and creates one v3 Order per item in one transaction: all or nothing, with errors reported per item. Each Order then goes its own way (each Farmer accepts or declines their own). The Buyer web gets a selection basket that quotes each item and the total, then proposes them together. The Order model does not change.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-07-several-farms)

- [x] Batch endpoint, all-or-nothing, per-item errors and idempotency
- [x] Overdue and Unpaid blocks apply as for a single proposal
- [x] Buyer web basket with per-item quotes and a total
- [x] Tests: partial failure rolls back, replay returns the same Orders
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

Decisions to confirm with the owner:

- **At most 20 items** in one selection (a guard against huge requests).
- **Errors:** every item is checked and its error returned in its place
  (`{}` for a good item), in the same shape `POST v3/orders/` uses. When
  every item failed with one message (the Overdue or Unpaid block), that
  message is the `detail`. The HTTP status is the failed items' common
  status (409 blocks, 503 no road distance), else 400.
- **Total** in the answer adds each Order's `total`; the Buyer still pays
  Order by Order as each one reaches them (ADR 0005). The web says so.
- The selection is kept in the page only (not saved across reloads);
  ARCHITECTURE §20 item 22.

Notes:

- Tests: 11 HTTP tests (businesses/test_orders_batch.py: across two Farms,
  partial failure rolls back with no notification and no used key, replay,
  reused key, duplicate keys, item validation, size, Overdue and Unpaid
  blocks, router down, Buyers only) and 5 page tests
  (businesses/test_buyer_basket.js). Checked in the demo at 390 and 1366 px:
  two items quoted and proposed together.
- No new GLOSSARY term: the web calls it "Your selection"; the API calls
  them items.
