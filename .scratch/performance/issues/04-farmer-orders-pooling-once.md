# 04: Build shared-pickup candidates once per Farmer request

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** resolved (branch perf-04-05)

**Blocked by:** 01, 03 (merge order)

## Problem
Farmer `v3/orders/` and Farmer `notifications/`: ~9,600 queries and ~10 s for 221 Orders. `pooling_for` (`farmers/orders_v3.py:81` → `movers/consolidation_groups.py:174-205`) re-runs the shipping-Orders query and rebuilds every candidate for each Order: cost grows with own Orders × all shipping Orders, and will pass gunicorn's 30 s timeout as data grows (502s).

## What to build
- Compute the candidates once per request and look each Order up in them; same `pooling`/shared-pickup facts per Order. Keep the Consolidation Group rules in one place (ADR 0009); don't copy them.
- Expected: under 200 ms for the same data (survey estimate).

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments

2026-12-24 (built on branch `perf-04-05`, from `7ecffb5`):

- `movers/consolidation_groups.ShippingOrders(terms)`: one `shipping_terms()` query for the Pickup Dates within reach of all the page's Orders; each Candidate built at most once (an Order's own shipping row is its Candidate); `matches(terms)` filters in memory with the same ±2 days, leaving out the Order itself and its own Farm, then calls the unchanged `pooling_partners()`. `pooling_for(terms, shipping=None)`, `pooling_matches` and `pooling_partner_terms` (the ticket 28 nudge) go through it too, so the rules stay in one place. `dropoff_area` comes from the Order's own Candidate (the same Business address), not a second lookup.
- The other per-Order cost on this route was `terms_data`'s `mover` (a Delivery query and a Ratings `summaries()` per Mover-carried Order): `businesses/order_flow.Carriers(page)` looks them up once; `mover_data(terms, carriers=None)` keeps the rule.
- Safety net first (`businesses/test_order_list_answers.py`): rich fixture; each listed Order equals its own page, each notification's `order` equals its list row; `FTH_ANSWERS_SNAPSHOT` recorded every answer (Farmer and Buyer lists and notifications, paged and not, Mover open deliveries, groups and v3 deliveries; 1.5 MB) on the old code and it is identical after. Query test red on the old code (`[92, 62, 93] != [40, 30, 41]` after two more batches), green after.
- Measured (test fixture, 80 Farmer Orders, Windows + local Postgres, median of 5): Farmer `v3/orders/` 2,454 queries / 3,609 ms → 121 / 184 ms; Farmer `notifications/` 2,455 / 3,450 ms → 122 / 199 ms; a 24-Order Farmer 1,590 / 1,883 ms → 113 / 144 ms. Of the 121, 104 are `business_address` lookups, one per shipping Order: ticket 03 looks those up once (not done here, as asked), which leaves about 17.
- Note: `shipping_terms()` has no ORDER BY, so the order of `pooling_partner_terms` (which partner Farmer is nudged first) was and stays the database's; the counts shown are order-free.
