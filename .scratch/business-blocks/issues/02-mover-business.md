# 02: A block stops new business between a Mover and a Farmer or Buyer

**Source:** owner, 2026-12-24: "If a mover gets blocked by a farmer or a buyer. It should prevent that mover from doing any business with either." See `../spec.md`, decisions 1–6.

**Status:** ready-for-agent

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
