# 05: Buyer v3/orders without per-Order lookups

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** ready-for-agent

**Blocked by:** 01, 03 (merge order)

## Problem
Buyer `v3/orders/`: 647 queries (188 even for a 4-Order Buyer): per Order it looks up the Payment, the Mover and the group count, and `consolidated_counts()` rebuilds every Open Delivery's group on every Buyer poll.

## What to build
- Load Payments and Movers for the page in bulk; compute group counts only for the Orders on the page, once per request. Same answers.
- Check that `actions` (Available Actions, `businesses/order_policy.py`) are computed from the same facts and stay identical.

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments
