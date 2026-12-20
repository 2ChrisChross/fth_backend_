# 04: Farmer analytics

**Paper:** Farmer 8

**What to build:** `GET /api/farmers/analytics/?from=&to=` (default the last 90 days, Philippine days) returns the Farmer's basic analytics: active Listings, Orders by status, kg sold and revenue from Completed Orders (produce at the Agreed Price, what the Farmer's Payout is built from), estimated revenue from Accepted and in-transit Orders, and each of these per crop and per month. Preorders are counted with the others and flagged. The Farmer web Home gets an Analytics view built on it (simple bars per month, a table per crop). Numbers come only from v3 Orders; deleted Orders are not counted.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Endpoint with date range validation; Decimals rounded half-up
- [ ] Per crop and per month breakdowns
- [ ] Farmer web Analytics view
- [ ] Tests against fixed Orders, including deleted and cancelled ones
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
