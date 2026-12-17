# 47: Remove refunds and amounts owed

**What to build:** The cleanup after tickets 45 and 46. Nothing in v3 refunds or records a Farmer's debt any more, so delete refunds, late-Payment refunds, and amounts owed against future Payouts, along with their dashboard pages and scheduled work.

A Payment that still clears on an Order that is already closed is flagged to Staff, who sort it out by hand (ADR 0005).

**Blocked by:** 45, 46

**Status:** resolved

- [x] No refund or amount-owed logic remains in v3, and Payouts are never reduced by an amount owed.
- [x] The dashboard has no refund actions; the scheduled deadlines command sends no refunds.
- [x] A Payment clearing on a closed Order is flagged to Staff and changes nothing else.
- [x] Migrations remove the refund and amount-owed tables and the late-refund flag.

## Comments

- 2026-12-17 (implementer, branch `ticket-47`): Done. `payments/refunds.py`, `Refund`, `OwedAmount`, Payout deductions and the dashboard refund actions are deleted; `process_order_deadlines` sends no refunds. `Payment.needs_refund` (the late-refund flag) is renamed `needs_attention` rather than dropped, so one Staff flag remains (migration `payments.0005_remove_refunds_and_owed`, which also drops `REFUNDS`, `OWED_AMOUNTS` and `PAYOUTS.deducted`): a Payment clearing on a closed Order is flagged (webhook outcome `flagged`), changes nothing else, and Staff clear it with a note ("Mark sorted out", audited `PAYMENT_SORTED_BY_STAFF`). The Payout lists drop `owed`, `owed_total` and `deducted`. `pay_first()` is gone and ARCHITECTURE §20 gap 15 removed. `Payout.Status.CANCELLED` is kept for old rows only. See CHANGES.md "Ticket 47".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
