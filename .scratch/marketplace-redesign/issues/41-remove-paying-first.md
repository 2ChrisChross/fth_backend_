# 41: Remove paying first from v3

**What to build:** The cleanup after tickets 39 and 40. Nothing in v3 pays before receipt any more, so delete what only served that flow:
- the **Paid** step before pickup;
- the lapse for Orders unpaid 24 hours after acceptance (ticket 10);
- the Buyer's separate confirm-on-arrival step, and the automatic completion after 24 hours (ticket 22);
- the Preorder Payout wait for Ready for Delivery (ticket 19).

v1 and v2 are untouched. Remove gap 15 from `docs/ARCHITECTURE.md` once the code matches ADR 0005.

**Blocked by:** 39, 40

**Status:** resolved

- [x] Order Statuses match the glossary: Proposed, Accepted, Picked Up, Arrived, Completed, or ending Declined, Withdrawn, Lapsed, Cancelled or Unpaid (the last two may arrive in later tickets).
- [x] The scheduled deadlines command no longer lapses unpaid Orders or completes Arrived ones.
- [x] The confirm endpoint is gone. Paying is the only way a Buyer completes an Order.
- [x] Docs describe pay on receipt as the v3 flow.

## Comments

- 2026-12-17 (implementer, branch `ticket-41`): done. Paid status gone (migration `businesses/0021`, renumbered after ticket 42's `0020_buyer_strikes` at merge, moves any Paid Order back to Accepted), `confirm/` removed (404) with `confirm_by`, `process_order_deadlines` no longer lapses or completes, the Preorder Payout wait and `waiting` Payout status gone (migration `payments/0004`). Refunds, amounts owed and `pay_first()` kept for 45-47; `pay_first()` now leaves the Order Accepted. Gap 15 narrowed rather than removed, since refunds and amounts owed still don't match ADR 0005 until ticket 47. User-flow diagrams redrawn but not run through a Mermaid parser. See CHANGES.md "Ticket 41".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
