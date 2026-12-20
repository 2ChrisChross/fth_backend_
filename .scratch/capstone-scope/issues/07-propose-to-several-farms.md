# 07: Propose to several Farms at once

**Paper:** Bulk Buyer 2 (selection from one or more farmers)

**What to build:** A Buyer can select produce from several Listings, possibly from different Farms, and propose them together. `POST /api/businesses/v3/orders/batch/` takes a list of the same items as `POST v3/orders/` (each with its own `idempotency_key`) and creates one v3 Order per item in one transaction: all or nothing, with errors reported per item. Each Order then goes its own way (each Farmer accepts or declines their own). The Buyer web gets a selection basket that quotes each item and the total, then proposes them together. The Order model does not change.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Batch endpoint, all-or-nothing, per-item errors and idempotency
- [ ] Overdue and Unpaid blocks apply as for a single proposal
- [ ] Buyer web basket with per-item quotes and a total
- [ ] Tests: partial failure rolls back, replay returns the same Orders
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
