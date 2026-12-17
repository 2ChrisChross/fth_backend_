# 40: Delivered Orders are paid for on arrival

**What to build:** The same flow for Orders carried by a Mover or by the Farmer.
- An Accepted Order becomes an **Open Delivery** at once, or waits for the Farmer to deliver it.
- It is Picked Up, then **Arrived** with a photo. That requests the Payment (produce plus Delivery Fee) and notifies the Buyer.
- Paying is the Buyer's confirmation of receipt. When the Payment clears, the Order becomes **Completed**. The Farmer's Payout goes out, and the Delivery Fee Payout goes to whoever carried it.

Reworks tickets 17, 19, 20 and 22 (ADR 0005).

**Blocked by:** 39

**Status:** resolved

- [x] Open Deliveries list Accepted Orders, and Movers can choose them before any Payment.
- [x] A chosen Delivery, or one the Farmer carries, can be marked Picked Up and then Arrived with no Payment.
- [x] Arrived requests the Payment and notifies the Buyer; the Buyer can pay an Arrived Order, and the Buyer portal shows a Pay button for it.
- [x] When the Payment clears, the Order becomes Completed exactly once, and both Payouts are scheduled once.
- [x] A Preorder is paid and paid out the same way, with no separate wait for Ready for Delivery.
- [x] No v3 Order needs a Payment before pickup any more.

## Comments

- 2026-12-17 (implementer, branch `ticket-40`): Built test-first (`payments/test_pay_on_arrival.py`). Accepted Mover Orders are Open Deliveries at once; choose, Trips, release, no-shows and the unchosen offer work on Accepted. The Mover or Farmer marks an Accepted Order Picked Up, then Arrived with the photo, which sets `payment_requested_at` and sends `order.payment_requested` (produce + Delivery Fee). `pay/` takes a delivered Order only while Arrived with no reported problem; the cleared Payment completes it once (`mark_paid`, which no longer makes anything Paid) and schedules the Farmer's and the Delivery Fee Payouts once each; a Preorder's doesn't wait. Paying replaces confirming (`confirm/` 409, no `confirm_by`, no auto-completion, no unpaid lapse); Staff completing an unpaid problem pay no one. Also needed for consistency: withdrawing frees a chosen Delivery, Staff can cancel Accepted Orders (nothing refunded), the unchosen choice moves no money. Dead pay-first code left for ticket 41; tests of refunds and amounts owed now use a forged pay-first state (`pay_first()`) until tickets 45-47. No migrations.

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
