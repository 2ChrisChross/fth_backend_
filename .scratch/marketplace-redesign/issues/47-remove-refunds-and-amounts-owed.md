# 47: Remove refunds and amounts owed

**What to build:** The cleanup after tickets 45 and 46. Nothing in v3 refunds or records a Farmer's debt any more, so delete refunds, late-Payment refunds, and amounts owed against future Payouts, along with their dashboard pages and scheduled work.

A Payment that still clears on an Order that is already closed is flagged to Staff, who sort it out by hand (ADR 0005).

**Blocked by:** 45, 46

**Status:** ready-for-agent

- [ ] No refund or amount-owed logic remains in v3, and Payouts are never reduced by an amount owed.
- [ ] The dashboard has no refund actions; the scheduled deadlines command sends no refunds.
- [ ] A Payment clearing on a closed Order is flagged to Staff and changes nothing else.
- [ ] Migrations remove the refund and amount-owed tables and the late-refund flag.

## Comments
