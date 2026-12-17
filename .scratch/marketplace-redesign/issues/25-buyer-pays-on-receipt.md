# 25: The Buyer pays on receipt

**Decision (2026-12-16, by the user):** The Buyer's Payment is requested only once they have received the produce: after the Farmer's produce has been carried to them by the Mover (or by the Farmer). This replaces paying before delivery.

**Why:** The code review of 2026-12-16 found that when no Mover chooses a Delivery (ticket 23), the Buyer's full refund was recorded against the Farmer's future Payouts, for a failure that wasn't the Farmer's. If no money is taken until the produce arrives, an Order that is never delivered has nothing to refund and nobody to charge.

**What to build:** Nothing yet. This ticket settles the design first. It changes when money moves in most of the Order flow, so before any code:
1. Answer the open questions below.
2. Write a new ADR. Farm to Home still collects the Payment and splits it into Payouts (ADR 0002); what changes is *when* the Payment happens.
3. Update the glossary entries that assume paying first: **Payment**, **Payout**, **Open Delivery** ("appears to Movers only once the Buyer's Payment has cleared"), and any new Order state.
4. Write build tickets, each naming the resolved tickets it changes.

Recommended route: `/grill-with-docs` on this ticket, then `/to-tickets`.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Every open question below is answered and recorded on this ticket.
- [x] A new ADR records paying on receipt and how it relates to ADR 0002 (ADR 0005).
- [x] `GLOSSARY.md` matches the new flow.
- [x] Build tickets exist for the change, each listing the resolved tickets it reworks.

## What this changes in resolved tickets

- **09, 17, 20:** Open Deliveries come from Accepted Orders, not Paid ones. Paid moves to the end of the lifecycle, roughly Accepted → Picked Up → Arrived → Paid → Completed.
- **10:** Accepted Orders no longer wait on a Payment, so "lapse after 24 hours unpaid" no longer fits. Stock is held from acceptance to delivery with no money behind it.
- **19:** The Farmer's Payout goes out after the Buyer pays, not before delivery. The same applies to Preorders.
- **22:** Paying may replace, or come together with, the Buyer's confirm-or-report step on arrival.
- **23:** An unclaimed Delivery has nothing to refund. The Buyer chooses between cancelling and switching to Buyer Pickup, and the Farmer is never charged. This settles the review finding.
- **24:** A cancellation before arrival moves no money. Recording amounts against a Farmer's future Payouts may no longer be needed at all.
- **Late-Payment refunds** (a Payment arriving after the Order was cancelled, built without a ticket, see 35) may no longer be needed.
- v3 is neither committed nor released to the mobile apps, so v3 can change without keeping the pay-first flow working.

## Open questions

1. **A Buyer who doesn't pay.** The Farmer has handed over the produce and the Mover has carried it. How long does the Buyer have to pay? What happens if they don't: reminders, a Strike-like record, blocking new Orders, suspension? Who bears the loss, and are the Farmer and the Mover still paid by Farm to Home?
2. **When exactly the Payment is requested.** On Arrived, or when the Buyer confirms? Does paying count as confirming receipt?
3. **A problem at arrival** (short, damaged or wrong produce). Does the Buyer pay for what arrived, pay nothing until Staff decide, or something else?
4. **Buyer Pickup and Farmer delivery.** Does the Buyer pay at pickup, or on arrival, in the same way?
5. **Commitment before delivery.** With no money up front, what stops a Buyer placing Orders and abandoning them, holding the Farmer's stock and a Mover's time? Is it a deposit, a limit on open Orders, only Verified Buyers, Strikes, or nothing?
6. **Preorders.** The Farmer grows for a Buyer who has committed no money. Are Preorders still allowed, and on what terms?
7. **Cancelling before arrival.** Is it free for the Buyer at any point, or does it cost something after the Mover has picked up?

## Comments

- 2026-12-16 (grilling, round 1): Answers from the user:
  - **Scope:** all three ways an Order reaches the Buyer pay on receipt: Mover Delivery, Farmer delivery and Buyer Pickup. For a Buyer Pickup, the Payment is requested when the Farmer marks it Picked Up.
  - **Q2, receipt:** the Payment is requested at Arrived. The Buyer either pays or reports a problem, and paying is their confirmation of receipt. The Order becomes Completed when the Payment clears. The confirm step, the 24-hour auto-completion and the Paid step before pickup all go. Lifecycle: Proposed → Accepted → Picked Up → Arrived → Completed.
  - **Q3, non-payment:** Payouts only ever come from the Buyer's money. The Farmer and the Mover wait while Staff chase the Buyer, and lose out if it never comes. Farm to Home never pays out money it doesn't hold.
  - **Q4, abandonment:** Buyer Strikes, mirroring Mover Strikes. A Buyer gets one for cancelling less than 24 hours before the Pickup Date, refusing the produce at arrival without reporting a problem, or not paying in time. Staff use Strikes to decide on suspension.
  - **Q5:** v3 changes in place, with no pay-first version kept; v1/v2 stay as they are.
  - Glossary updated: Payment, Payout, Open Delivery (appears once the Order is accepted), Strike (now covers Buyers), Preorder (no separate Payout wait).
- 2026-12-17 (grilling, round 2): Answers from the user (all recommendations accepted):
  - **Payment window:** 24 hours from the Payment request, with a reminder before it runs out.
  - **Overdue:** the Buyer gets a Strike and can't propose new Orders until they pay, and Staff are alerted to chase. The Order stays Arrived and can still be paid late. If Staff give up, they close it as **Unpaid** (a new final Order Status), and nobody is paid.
  - **Problem at arrival:** the Buyer reports it instead of paying, which pauses the Payment request. Staff set what the Buyer owes (full to nothing) and whose Payout bears any shortfall: the Farmer's for short or wrong produce, the carrier's Delivery Fee for damage in transit. The Payment is then requested for that amount, with a fresh 24-hour window.
  - **Withdrawing:** free while Proposed. Once Accepted, free until 24 hours before the Pickup Date, then with a Strike. Not possible once Picked Up.
  - **Orders that never get going:** an unclaimed Delivery on the Pickup Date gives the Buyer a choice between cancelling (free, no Strike) and switching to Buyer Pickup (no Delivery Fee). A Buyer Pickup not collected within 3 days after the Pickup Date is **Lapsed**: its stock returns to the Crop and the Buyer gets a Strike. The old "unpaid 24 hours after acceptance" lapse is gone.
  - **Staff cancellations:** Staff can cancel any Order before Completed, at the Buyer's or the Farmer's request. No money moves, and Staff decide whether the Buyer gets a Strike. Recording amounts against a Farmer's future Payouts is dropped entirely. If the Order was already Picked Up, whoever carried it gets nothing.
  - **No refunds in v3:** paying confirms receipt and closes the Order. Ticket 24's refund rules, the late-Payment refund flow (ticket 35) and the unclaimed-Delivery refunds all go. Staff sort out a double payment by hand.
  - **Buyer's record:** a Buyer's Strike count and number of Completed Orders are shown to the Farmer when deciding on a proposal, and to Movers on each Open Delivery.
  - **Preorders:** unchanged (80% cap, Pickup Date in the harvesting window), and the withdrawal rules apply to them.
  - Glossary updated: Order Status (new lifecycle, with Lapsed redefined and Unpaid added) and Strike (Buyer cases).
- 2026-12-17 (decisions after the final code review of `marketplace-v3`, by the user; built on branch `review-fixes`):
  1. **Unanswered unchosen choice:** two days after the Buyer is offered cancelling or Buyer Pickup for an unchosen Delivery, if they haven't answered, the Order is Cancelled automatically: free, no Strike, stock returned, the Buyer and the Farmer notified, audited with `caused_by: "system"` (`ORDER_CANCELLED_UNANSWERED`). From the offer on, the Order is no longer an Open Delivery.
  2. **Refusing at arrival:** there is no separate refusal Strike. Refusing without reporting a Problem is simply not paying, which already gives the late-payment Strike. GLOSSARY's Strike entry no longer lists refusing as its own case.
  3. **Closing as Unpaid** keeps the Buyer blocked from proposing new Orders. Staff can lift the block from the Order's dashboard page, with a required note, audited (`BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF`), under its own permission `businesses.lift_unpaid_block`. GLOSSARY's Order Status says so.
  4. **Reporting a Problem** is allowed while the Order's Payment is requested and unpaid, including after the 24-hour window has passed. A late-payment Strike already given stays. GLOSSARY now defines **Problem**.
  Also fixed from the review: a late switch to Buyer Pickup gets the full 3 days from the switch; a Payment clearing while a Problem is open completes nothing and is flagged for Staff; one "Payment in progress" rule (pending, started in the last hour); soft-deleted Orders are never chased. See CHANGES.md "Code review fixes".

- 2026-12-17 (Claude): Resolved. The design is in ADR 0005; build tickets 39–48 (plus the prefactor 32) were built and merged into `marketplace-v3`, and the code review's four decisions are recorded above. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
