# 41: Remove paying first from v3

**What to build:** The cleanup after tickets 39 and 40. Nothing in v3 pays before receipt any more, so delete what only served that flow:
- the **Paid** step before pickup;
- the lapse for Orders unpaid 24 hours after acceptance (ticket 10);
- the Buyer's separate confirm-on-arrival step, and the automatic completion after 24 hours (ticket 22);
- the Preorder Payout wait for Ready for Delivery (ticket 19).

v1 and v2 are untouched. Remove gap 15 from `docs/ARCHITECTURE.md` once the code matches ADR 0005.

**Blocked by:** 39, 40

**Status:** ready-for-agent

- [ ] Order Statuses match the glossary: Proposed, Accepted, Picked Up, Arrived, Completed, or ending Declined, Withdrawn, Lapsed, Cancelled or Unpaid (the last two may arrive in later tickets).
- [ ] The scheduled deadlines command no longer lapses unpaid Orders or completes Arrived ones.
- [ ] The confirm endpoint is gone. Paying is the only way a Buyer completes an Order.
- [ ] Docs describe pay on receipt as the v3 flow.

## Comments
