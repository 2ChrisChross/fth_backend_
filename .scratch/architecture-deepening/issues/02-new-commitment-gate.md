# 02: One check for New Commitments (candidate C)

**Source:** Architecture review of 2026-12-21 (candidate C), decisions Q18–Q23 in `../spec.md`.

**Status:** resolved (branch arch-02-new-commitment-gate)

**Blocked by:** 01 (its reason codes and unavailable Available Actions)

## Problem

"May this Account make a **New Commitment**?" (GLOSSARY) is split. Ratings Due is checked by `NoRatingsDue` added by hand to 11 views and `new_business` wrapped round 6 SMS handlers (`businesses/ratings_gate.py`, `farmers/sms_ratings.py`); the overdue-Payment and Unpaid blocks live inside `order_flow.propose`; "taking a Listing down passes" is a hook on one view (`farmers/marketplace.py` `ratings_due_passes`). ARCHITECTURE §20 items 38–39 warn that a new endpoint or SMS command is ungated unless someone remembers.

## What to build

- One gate, asked inside each New Commitment operation's own transaction: Buyer proposing an Order; Farmer posting a Listing or changing its price or stock; Mover choosing a Delivery or Consolidation Group, or planning a Trip (Q18, list unchanged; accepting/declining Orders is not one).
- It covers Ratings Due, overdue Payment and the Unpaid block, each with its reason code (`ratings_due`, `payment_overdue`, `unpaid_block`) (Q19), and feeds the unavailable Available Actions from 01.
- Taking a Listing down never asks the gate: a rule of the Listing operation, not of a screen (Q20).
- One domain refusal; the HTTP adapter renders it exactly as today (403 `ratings_pending`; overdue/Unpaid keep their status and message and **add** `code`) (Q23); the SMS adapter renders `rating.first` as today.
- Remove `NoRatingsDue` from the views and `new_business` from the SMS tables once the operations gate themselves; rename code names away from "new business".
- `tools/demo` seeds build data that never trips the gate (Q21); a demo-only bypass, unreachable by HTTP or SMS, only if that proves awkward.

## Tests (Q22)

1. One test per New Commitment operation, through the operation.
2. One test that every HTTP view and SMS command for them renders the refusal correctly.
3. Keep a few of today's per-URL tests (`businesses/test_ratings_due.py`) as a safety net.

## Checklist

- [x] Gate inside every New Commitment operation; three blocks with codes
- [x] Take-down never gated
- [x] HTTP and SMS adapters only translate; add-only refusal codes
- [x] Edge permission classes and SMS wrappers removed; names changed
- [x] Demo seeds still run (`python -m tools.demo ... flows`)
- [x] Tests at the agreed seams
- [x] Docs: API_GUIDE, farmers/MOBILE_API_CHANGELOG.md, ARCHITECTURE §20 items 38–39 rewritten, docs/CHANGELOG.md

## Comments

### 2026-12-21 — built (branch arch-02-new-commitment-gate)

Built as specified: `businesses/new_commitments.py` (`COMMITMENTS`, `gate`,
`refusal`, `NewCommitmentRefused(code, message, orders)`; codes
`ratings_due`, `payment_overdue`, `unpaid_block`, in that order); each
operation asks it in its transaction (`propose`, the v1/v2 `OrdersView`,
`create_listing`, `update_listing` unless `takes_down_only`, the pricing and
calendar views, `choose`, `choose_group`, both Trip planners). HTTP adapter
`businesses/new_commitment_api.py` (DRF `EXCEPTION_HANDLER`); SMS adapter
`farmers/sms_ratings.command_refused`. `NoRatingsDue`/`ratings_gate.py`,
`ratings_due_passes`, `new_business` and `refuse_while_due` are gone. The
Order policy's held Mover actions read the gate (`Viewer.waits`). Tests:
`businesses/test_new_commitments.py` (gate, each operation, every
endpoint's answer), `test_ratings_due.py` kept per screen,
`farmers/test_sms_ratings.py` (every Listing `YES`), `tools/demo/test_seed.py`
(the demo world never trips the gate; no bypass was needed).

Decisions the spec didn't settle, each the option closest to its intent:

- **The v1/v2 Order view waits for the Buyer's blocks too.** GLOSSARY makes
  a Buyer's proposal wait for an overdue Payment or an Unpaid block however
  it is sent; `orders/` and `v2/orders/` now also give those two 409s (with
  their codes). Before, only v3 did.
- **Order of checks:** the gate is asked after the request's field
  validation, and in a proposal after an idempotent replay, which commits to
  nothing new (the overdue and Unpaid blocks already worked so). So a
  malformed body while due now gets its 400 rather than 403, and a replayed
  proposal gets its Order rather than 403. Otherwise the gate is first, as
  the permission was (403 before 404s and other refusals).
- **The list is today's** (Q18): the Listing pricing (markup) and calendar
  PATCHes stay New Commitments (`CHANGE_LISTING`), as `NoRatingsDue` had
  them.
- **Take-down** is `update_listing`'s rule on the validated data: exactly
  `{"is_active": False}`, so any boolean form of false passes and unknown
  fields are ignored, as elsewhere in the API.
- **Batch:** Ratings Due refuses the whole batch with the 403 body as before;
  a block is reported on each item it stops, with its `code`, and the body
  gets the `code` when every item failed for the same block.
- **SMS:** the Listing commands also ask the gate before sending a code
  (`refuse_if_waiting`), so `LIST`/`STOCK`/`PRICE` still answer the rate
  prompt at once; their `YES` actions catch the operation's own refusal.
- **`Viewer.ratings_due: bool` became `Viewer.waits: Reason | None`**, the
  gate's reason, so a held Mover action shows whatever the gate answers.
- `in_awaiting_status`, `awaiting_payment` and `unpaid_blocks` moved to
  `order_core` so the gate can sit below `order_policy`; `order_flow`
  re-exports them, so the Staff pages and Buyer standing (ticket 07's area)
  needed no change.
- The trip planners, v1/v2 orders and the Listing pricing/calendar
  operations still live in their views; the gate is asked at the top of the
  view's transaction until tickets 04 and 05 give them modules.

