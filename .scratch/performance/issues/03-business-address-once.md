# 03: Look up Business addresses once per request

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** resolved (branch perf-01-03)

**Blocked by:** none

## Problem
`businesses/delivery_fees.py:91` `business_address` runs one query per row.

## What to build
- Load the addresses needed by a request in one query (a per-request lookup passed down, or prefetch), keeping `business_address`'s answer the same for single callers.
- Expected (survey): `open-deliveries/` 174 → 25 queries, `open-deliveries/groups/` 350 → 25, `v3/deliveries/` 258 → 22, Buyer `notifications/?limit=20` 197 → 48.

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments

### 2026-12-24 — built (branch perf-01-03)

**Change:** `businesses/delivery_fees.py`:
`with_business_addresses(queryset, buyer="order__buyer")` adds one prefetch
of each row's Buyer's Businesses (the same rule as before: not deleted, with
an address, `order_by("business_id")`, address joined) into
`LOADED_BUSINESSES`; `business_address(buyer)` reads it when it is there and
otherwise runs the same single query as before. Its signature and answer are
unchanged for every caller. `movers/open_deliveries.py` applies it in
`open_deliveries()` and `deliveries_of()`, so it reaches `open-deliveries/`,
`open-deliveries/groups/` and their filters, `v3/deliveries/`, the Mover's
notifications (`mover_orders_by_id`) and the Buyer's `consolidated_with`
counts (`consolidated_counts` → `current_groups` → `open_deliveries()`).

**Decisions:**
- A prefetch, not a per-request memo: it is local to the querysets that
  need it, can't go stale within a request, and needs no request hook.
- `movers/consolidation_groups.py`, `farmers/orders_v3.py` and the Buyer's
  v3 Orders were not touched (tickets 04 and 05 are being built there in
  parallel). Ticket 04 can pass `shipping_terms()` through
  `with_business_addresses` for the Farmer's group pooling (survey: 8,932
  calls per Farmer `v3/orders/`), which this ticket leaves as it was.
- Other users of `open_deliveries()` get the prefetch too (one extra query
  per evaluation where no row reads an address: `alert_unchosen`'s cron
  list). `values_list`, `count` and `exists` ignore it.

**Safety net:** `movers/test_business_addresses.py`, on the Order fixtures'
world (an Order in every state, through the real flows) plus three more
Buyers with several Businesses each (a deleted one first, one with no
address, two live ones, one that lost its pin after ordering), their Open
and chosen Deliveries, and both Movers pinned: 28 answers (Mover and rival
`open-deliveries/` with paging, sorting and the drop-off distance filter,
`groups/`, `v3/deliveries/`, notifications; every Buyer's `v3/orders/` and
notifications; the Farmer's `v3/orders/` and notifications) byte for byte
as with the prefetch removed (each row asking alone), at a frozen time; the
first live Business with an address is chosen, with no query per row; and
`open-deliveries/`, `groups/` and `v3/deliveries/` make the same number of
queries after 9 more Deliveries. Red before the change: 13 → 18, 22 → 32
and 26 → 34 queries.

**Measured** (same demo database and method as ticket 01; "02" is with 01
and 02). All 94 route answers byte-identical.

| Route | q before → 02 → 03 | ms before → 02 → 03 |
|---|---|---|
| Mover `open-deliveries/` (162 rows) | 170 → 168 → **7** | 199 → 210 → **64** |
| Mover `open-deliveries/groups/` | 346 → 344 → **7** | 359 → 379 → **63** |
| Mover `v3/deliveries/` (124 rows) | 254 → 252 → **5** | 268 → 254 → **42** |
| Mover `notifications/` | 463 → 461 → **6** | 535 → 528 → **147** |
| Buyer `notifications/?limit=20` | 193 → 191 → **30** | 204 → 213 → **66** |
| Buyer `v3/orders/` (150 Orders) | 643 → 641 → 480 | 601 → 593 → 423 |
| small Buyer `v3/orders/` | 184 → 182 → **21** | 201 → 202 → **65** |

The Buyer's `v3/orders/` keeps its per-Order Payment, Mover and group
lookups (ticket 05). The Farmer's `v3/orders/` and `notifications/` are
unchanged (9,589 queries, about 10 s: ticket 04).

