# 05: Buyer v3/orders without per-Order lookups

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** resolved (branch perf-04-05)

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

2026-12-24 (built on branch `perf-04-05`, after ticket 04):

- Payments: `payments.service.live_payments(order_ids)`, one query; `live_payment` and it share `live_payments_where` (pending or succeeded, newest first), so the rule is in one place.
- Movers: `order_flow.Carriers(page)` from ticket 04 (active Deliveries with their Mover, one `summaries()` for the Movers' users), used by `terms_data` for the Buyer too.
- Group counts: `movers/consolidation_groups.Consolidated(carriers)`: the page's active Deliveries, one grouped count for their `chosen_group`s, and `consolidated_counts()` as a cached property, so it runs only when an Order on the page reaches that branch of `consolidated_with` (Mover-carried, Accepted, no active Delivery) and at most once. `consolidated_with(terms, consolidated=None)` keeps the one rule; a single Order still looks up as before.
- `actions`: computed by `available_actions(terms, BUYER_VIEWER, now, facts)` from the same `facts_by_order` Facts as before (not changed); the snapshot shows them identical on every Order state, including paying, paid, overdue, problem, unpaid, unchosen and switched.
- Safety net: the answers test from ticket 04 (each listed Order = its own page, each notification's `order` = its list row, all answers recorded before ticket 04 and identical after both). The query test was extended to the Buyer's `v3/orders/` (two Buyers) and `notifications/`: red on ticket 04's code (`[110, 59, 111] != [46, 29, 47]`), green after.
- Measured (test fixture, Windows + local Postgres, median of 5): Buyer `v3/orders/` with 72 Orders 342 queries / 382 ms → 89 / 137 ms; Buyer `notifications/` 343 / 350 ms → 90 / 134 ms; a Buyer with 24 Orders and none open 206 / 258 ms → 17 / 19 ms. 72 of the 89 are the Open Deliveries' `business_address` lookups inside `consolidated_counts()` (ticket 03 looks them up once, not done here as asked).
