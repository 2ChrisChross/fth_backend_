# 39: A Buyer Pickup is paid for at pickup

**What to build:** The first path through paying on receipt (ADR 0005), for **Buyer Pickup** Orders only.
1. Once the Farmer accepts, nothing is owed yet.
2. When the Farmer marks the Order **Picked Up**, the Buyer is asked to pay and notified.
3. The Buyer pays from the Buyer portal's Pay button.
4. When the Payment clears, the Order becomes **Completed** and the Farmer's Payout goes out.

Delivered Orders keep paying first until ticket 40, so both flows exist side by side for now.

**Blocked by:** 32 (rename first, so this starts on the glossary's names)

**Status:** resolved

- [x] An Accepted Buyer Pickup Order can be marked Picked Up by its Farmer without any Payment.
- [x] Marking it Picked Up requests the Payment (produce only, no Delivery Fee) and notifies the Buyer.
- [x] The Buyer can pay a Picked Up Buyer Pickup Order, and only then. The Buyer portal shows a Pay button for it.
- [x] When the Payment clears, the Order becomes Completed exactly once, and the Farmer's Payout is scheduled once.
- [x] Delivered Orders still behave exactly as before.

## Comments

- 2026-12-17 (implementer, branch `ticket-39`): Built test-first. The Farmer's `picked-up/` moves an Accepted Buyer Pickup to Picked Up, sets the new `payment_requested_at` (migration `businesses/0019`) and sends `order.payment_requested` for the produce total. `pay/` takes a Buyer Pickup only while Picked Up; the cleared Payment completes it once (`mark_paid`) and schedules the Farmer's Payout once. Accepted Buyer Pickups no longer lapse unpaid. A Preorder Buyer Pickup's Payout no longer waits for Ready for Delivery (only paid-first Preorders wait). An already-Paid Buyer Pickup (ticket 23's switch) still completes on `picked-up/`. Buyer portal shows Pay on a Picked Up Buyer Pickup; Farmer portal shows "Buyer collected it" on an Accepted one. Delivered Orders unchanged (`payments/test_pay_at_pickup.py` checks they still pay first). Not done here: the 24-hour payment window and reminders (ticket 43), and withdrawal rules (ticket 42; Withdraw still works while Accepted).

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
