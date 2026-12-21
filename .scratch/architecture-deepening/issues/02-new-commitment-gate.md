# 02: One check for New Commitments (candidate C)

**Source:** Architecture review of 2026-12-21 (candidate C), decisions Q18–Q23 in `../spec.md`.

**Status:** ready-for-agent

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

- [ ] Gate inside every New Commitment operation; three blocks with codes
- [ ] Take-down never gated
- [ ] HTTP and SMS adapters only translate; add-only refusal codes
- [ ] Edge permission classes and SMS wrappers removed; names changed
- [ ] Demo seeds still run (`python -m tools.demo ... flows`)
- [ ] Tests at the agreed seams
- [ ] Docs: API_GUIDE, farmers/MOBILE_API_CHANGELOG.md, ARCHITECTURE §20 items 38–39 rewritten, docs/CHANGELOG.md

## Comments
