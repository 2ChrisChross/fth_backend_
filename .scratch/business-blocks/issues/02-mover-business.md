# 02: A block stops new business between a Mover and a Farmer or Buyer

**Source:** owner, 2026-12-24: "If a mover gets blocked by a farmer or a buyer. It should prevent that mover from doing any business with either." See `../spec.md`, decisions 1–6.

**Status:** resolved (branch business-blocks)

**Blocked by:** 01 (the shared block filter)

## What to build
- A per-Mover form of `open_deliveries()` (e.g. `open_deliveries_for(mover)`), excluding Orders whose `farmer_id` or `order.buyer_id` has a live block either way with `mover.user`. Leave `open_deliveries()` itself unchanged.
- Use it in: `GET /api/movers/open-deliveries/` (before filters); `GET open-deliveries/groups/` via `current_groups(terms=…)`, so groups re-form without the hidden Orders; `choose_group` (a hidden Order is refused like one no longer open: today's 409 naming it); `ready_loads.matches` / `announce_ready_loads` (groups formed per Mover; a Mover isn't told of a load whose only ready form needs a hidden Order). Keep Ready Load notice bookkeeping (`ReadyLoadNotice`) correct.
- `open_deliveries.choose()`: refuse a Mover blocked with the Order's Farmer or Buyer exactly as for an Order that isn't an Open Delivery (same status and text).
- v1/v2: `GET /api/businesses/delivery-companies/` leaves out Movers blocked with the Buyer; `POST orders/`, `v2/orders/` with a `delivery_company_id` blocked with the Buyer or the Listing's Farmer answers 400 "Company is not available.".
- Deliveries already chosen, Trips, releases, unchosen offers, Staff pages: unchanged. A released Delivery is filtered again at list/choose/announce time.
- Performance: the groups list and Ready Loads must stay flat in queries per row (performance tickets 03/04 ceilings); groups per Mover may cost one more computation, measure and note it.

## Tests
Test-first at the HTTP routes and `announce_ready_loads`, each direction (Mover blocked by Farmer, by Buyer; Mover blocked them): list, groups (re-formed), choose (404 as not open), choose group (409), Ready Load not sent / sent for the rest, v1 company list and proposal; another Mover unaffected; unblock restores; a Delivery chosen before the block carries on (pickup, arrive, release). Existing answer snapshots unchanged with no blocks.

## Docs
API_GUIDE.md (open-deliveries, groups, choose, choose group, load.ready, delivery-companies, delivery_company_id), farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md.

## Comments

### 2026-12-24 (built)
- `movers/open_deliveries.py`: `open_deliveries_for(mover)` =
  `open_deliveries()` with one `NOT EXISTS` per party (`PARTY_FIELDS`:
  `farmer_id`, `order__buyer_id`) against `mover.user_id`;
  `open_deliveries()` unchanged. Used by the Open Deliveries list (before
  the filters), the groups list (`current_groups(open_deliveries_for(...))`),
  `choose_group` and `ready_loads.matches`. `choose()` refuses after
  `require` with `OrderFlowError(NOT_AN_OPEN_DELIVERY, 404)` when
  `blocks.block_pairs([mover.user_id], (farmer, buyer))` finds one.
- `movers/consolidation_groups.py`: `groups_of(terms)` (the rule over
  loaded rows, no query); `current_groups` calls it.
- `movers/ready_loads.py`: `announce_ready_loads()` loads the Open
  Deliveries once, reads the live blocks of their Farmers and Buyers in
  one query (`blocks.blocks_involving`), and `audiences()` forms groups
  once for the Movers no block touches and once per distinct set of hidden
  Orders. `ReadyLoadNotice` stays keyed by Mover and the group's Orders.
- v1/v2: `commerce.available_companies(role_id, buyer, farmer_id)` for
  `delivery-companies/` (Buyer only) and for `delivery_company_id` (Buyer
  and the Listing's Farmer).
- Choices the ticket left open:
  - In `choose()` the block is checked after `require`, so an Order another
    Mover took still answers 409 "Another Mover has already chosen this
    Delivery." (as for any Mover); only an Order that is otherwise open
    answers 404 "This is not an Open Delivery." for a blocked Mover. Either
    answer is one an unblocked Mover can get, so neither tells of a block.
  - `delivery-companies/` filters by the Buyer only (no Listing is named
    there); the Farmer's block shows when the Buyer names the Mover for a
    Listing (400 "Company is not available.").
  - Unblocking doesn't announce Ready Loads (chat would have to call into
    movers); the groups list shows them at once and `load.ready` comes with
    the next event (ARCHITECTURE §20 item 47).
  - The block is the Mover's Manager Account's (`Mover.user`), the one that
    chats.
- Measurements (test DB, warm, 6 and 30 Open Deliveries, one Buyer blocked
  with the Mover or none): groups list 7 queries before and after in every
  case (21-27 ms both); `announce_ready_loads` 15 queries before, 16 after
  (the one read of blocks), the same for 6 and 30, 21-31 ms both. Movers
  are loaded only when a group is ready or a block exists.
- Tests: `movers/test_business_blocks.py` (12): list and choose in each
  direction with the Farmer and with the Buyer, the other Mover
  unaffected, a block with someone else changes nothing, both-blocked,
  groups re-formed and the other Mover's unchanged, group choice 409
  naming the hidden Order, Ready Load sent from the Mover's own group and
  not sent for a load that needs the hidden Order (sent after unblock),
  v1/v2 list and naming, a Delivery chosen before the block through Trip,
  pickup and arrival, a released one hidden again, queries flat in rows
  for the groups list and the announcement.
