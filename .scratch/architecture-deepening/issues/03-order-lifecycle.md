# 03: One place moves an Order from step to step (candidate B)

**Source:** Architecture review of 2026-12-21 (candidate B), decisions Q13–Q17 in `../spec.md`.

**Status:** ready-for-agent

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

- [ ] Lifecycle module; every `record()` call goes through it
- [ ] One ending checklist; six endings use it
- [ ] Buyer Pickup switch in the Order history (API: the status-change list gains an entry type; add-only)
- [ ] Trip progress inside the lifecycle
- [ ] `now` passed once
- [ ] Tests rewritten through the interface
- [ ] Docs: API_GUIDE, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md

## Comments
