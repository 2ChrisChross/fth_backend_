# 04: Farmer analytics

**Paper:** Farmer 8

**What to build:** `GET /api/farmers/analytics/?from=&to=` (default the last 90 days, Philippine days) returns the Farmer's basic analytics: active Listings, Orders by status, kg sold and revenue from Completed Orders (produce at the Agreed Price, what the Farmer's Payout is built from), estimated revenue from Accepted and in-transit Orders, and each of these per crop and per month. Preorders are counted with the others and flagged. The Farmer web Home gets an Analytics view built on it (simple bars per month, a table per crop). Numbers come only from v3 Orders; deleted Orders are not counted.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-04-farmer-analytics)

- [x] Endpoint with date range validation; Decimals rounded half-up
- [x] Per crop and per month breakdowns
- [x] Farmer web Analytics view
- [x] Tests against fixed Orders, including deleted and cancelled ones
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

Decisions to confirm with the owner:

- **Which day an Order counts on:** the day it was proposed (Philippine
  time), for every figure, so one answer's numbers all come from the same
  Orders and add up. The alternative, counting revenue on the day the Order
  completed, would show money in the month it came in but needs a different
  date per figure. ARCHITECTURE §20 item 21.
- **Revenue** is the produce at the Agreed Price less the Farmer's share of
  a Problem Staff settled (exactly the Farmer's Payout amount). Delivery
  Fees are left out even when the Farmer delivered. "Estimated" is the
  produce at the Agreed Price of Accepted, Picked Up and Arrived Orders.
- **Range:** at most 366 days; `from` defaults to 89 days before `to`.
- **Active Listings** are counted now (not "during the range"), per Crop
  too. `by_crop` is per Crop (a batch), as GLOSSARY defines Crop, named by
  its crop type.
- Money and kg are JSON numbers, like v3 Order objects.

Notes:

- No new GLOSSARY term: Revenue/Estimated are explained in API_GUIDE.
- The web view loads when Home shows; it was checked in the demo at 390 and
  1366 px (empty range, and a year of made-up figures through a stubbed
  response). On a phone the month columns scroll sideways.
- Tests: 7 HTTP tests (farmers/test_analytics.py), 6 page tests
  (farmers/test_farmer_analytics.js), and the dashboard render check.
