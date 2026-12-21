# 03: One place moves an Order from step to step (candidate B)

**Source:** Architecture review of 2026-12-21 (candidate B), decisions Q13–Q17 in `../spec.md`.

**Status:** resolved (branch arch-03-order-lifecycle)

**Blocked by:** 01 (its policy is the lifecycle's guard)

## Problem

`businesses/order_flow.py` claims every Order Status change goes through it, but `order_core.record()` has 14 call sites in 6 modules. Six endings hand-roll the same tail (stock release, Delivery release, `record`, save, Strike, `audit_order_ended`, notices): `order_flow.withdraw`, `cancellation.cancel`, `lapses._lapse`, `payment_window.close_unpaid`, `movers/releases._cancel_unanswered`, `_cancel_unchosen`. `releases._switch_to_buyer_pickup` changes fulfilment and fee with no Order Status Change. Trip progress is stitched into `movers/trips_v3.py` views. Tests forge state with 26 `OrderTerms.objects.filter(...).update(...)` calls and 6 clock patches.

## What to build

- One Order lifecycle module performs every Order Status change. Callers (views, SMS commands, `process_order_deadlines` sweeps, Staff pages) only say who, which Order, what.
- Every ending runs one fixed checklist, in order: give back stock, free the Delivery, record the status and its cause, Strike if due, audit, notices. Each ending only states who, the reason, and whether a Strike applies (Q13).
- The switch to Buyer Pickup is recorded in the Order's history, e.g. "Switched to Buyer Pickup by the Buyer" (Q14).
- Marking a Delivery on a Trip picked up or arrived advances the Trip in the same step, wherever it is marked from (Q15).
- Each action takes `now` once; nothing inside reads the clock again (Q17).
- Keep ADR 0002 and ADR 0005; keep PostgreSQL row-lock order.
- Done already: Q16 (a deleted Order can't be chosen), commit 6662384.

## Tests

- Drive transitions through the lifecycle module with an explicit `now`; replace forged `.update(...)` rows and clock patches where the test is about Order behaviour.
- One test per ending that every checklist step happened.
- Trip advances whichever path marks the Delivery.

## Checklist

- [x] Lifecycle module; every `record()` call goes through it
- [x] One ending checklist; six endings use it
- [x] Buyer Pickup switch in the Order history (API: the status-change list gains an entry type; add-only)
- [x] Trip progress inside the lifecycle
- [x] `now` passed once
- [x] Tests rewritten through the interface
- [x] Docs: API_GUIDE, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md

## Comments

### 2026-12-21 — built (branch arch-03-order-lifecycle)

Built as specified. `businesses/order_flow.py` stays the lifecycle module
(renaming it would have moved every import for no gain); its `_record()` is
the only writer of `ORDER_STATUS_CHANGES`, and `order_core.record` is gone.
Decisions:

- **Moved, not re-exported:** `cancel` (`cancellation.py` keeps
  `Requester`), `close_unpaid` (from `payment_window.py`), `complete` and
  `collect_buyer_pickup` (from `completion.py`, which keeps `who_carried` and
  `farmer_and_carrier`), the lapse, and the unchosen Delivery's cancels and
  switch (from `movers/releases.py`). Callers' imports changed; the sweeps
  keep their find-lock-recheck and hand the locked terms over with their
  `now`.
- **Checklist rules by status:** stock goes back when the Order ends from
  Proposed or Accepted (the produce never left the Farm); the Delivery is
  freed for every ending except Unpaid, whose carrier stays on record and is
  told. These match what each ending did before.
- **Withdraw's late Strike is now written after the status** (step 4, as the
  checklist orders), not before; same Strike, same audit and notices.
- **The switch entry** (Q14) keeps the Order Status it was made in
  (`accepted`): new `ORDER_STATUS_CHANGES.kind` (`status` /
  `switched_to_buyer_pickup`, API `type`), by the Buyer, note "No Mover
  chose the Delivery", `changed_at` = `switched_to_pickup_at`. It also bumps
  `ORDERS.updated_at`, as every history entry does. Status-reading code
  (`with_open_since`, the portals' steps and tracker) counts status entries
  only; the Staff Order page shows it as "Switched to Buyer Pickup".
- **`now` once** (Q17): every operation, the Order policy, the gate (`choose`
  now takes `now`), Trip progress, the Strike module and the audit take the
  action's `now`. So Strike and audit `created_at` are the action's time:
  `BUYER_STRIKES`/`STRIKES.created_at` default to the clock instead of
  `auto_now_add` (migrations `businesses.0035`, `logistics.0019`; no schema
  change). Notifications keep their own `created_at` (when sent; ticket 06
  reworks notices).
- **Trip progress** (Q15): `mark_picked_up`/`mark_arrived` call
  `advance_trip_of(order_id, now)`. The Mover arrived view's old "Put this
  Delivery on a Trip first." after the save is gone: a Mover can only mark a
  Delivery picked up on a Trip, so it was unreachable.
- **Lock order** unchanged and documented: Order, Payments, Crop, Delivery,
  Trip; the checklist's steps come in that order.
- **Tests:** `businesses/test_order_lifecycle.py` (one test per ending
  checking the steps and their order from the writes, the switch entry in
  the API and Staff page, the Trip advance from the lifecycle, the Mover API
  and a two-Delivery Trip, timestamps at the stated `now`). Moved-back rows
  were replaced by stated times where the test drives the lifecycle or a
  sweep (`test_order_endings_audited` lapse and close-as-Unpaid,
  `movers/test_releases` late switch). Tests of `process_order_deadlines`
  itself (it reads the clock, with no `--now`), of Ratings (clock patches)
  and status forgings for unrelated set-up were left as they are. The tests
  were written before the code but not run red first.
- ARCHITECTURE §20 item 15 (the last import inside a function) is fixed:
  `choose_after_unchosen` is imported at the top of `orders_v3.py`.
