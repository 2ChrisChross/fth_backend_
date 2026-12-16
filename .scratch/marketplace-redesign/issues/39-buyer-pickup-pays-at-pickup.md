# 39: A Buyer Pickup is paid for at pickup

**What to build:** The first path through paying on receipt (ADR 0005), for **Buyer Pickup** Orders only.
1. Once the Farmer accepts, nothing is owed yet.
2. When the Farmer marks the Order **Picked Up**, the Buyer is asked to pay and notified.
3. The Buyer pays from the Buyer portal's Pay button.
4. When the Payment clears, the Order becomes **Completed** and the Farmer's Payout goes out.

Delivered Orders keep paying first until ticket 40, so both flows exist side by side for now.

**Blocked by:** 32 (rename first, so this starts on the glossary's names)

**Status:** ready-for-agent

- [ ] An Accepted Buyer Pickup Order can be marked Picked Up by its Farmer without any Payment.
- [ ] Marking it Picked Up requests the Payment (produce only, no Delivery Fee) and notifies the Buyer.
- [ ] The Buyer can pay a Picked Up Buyer Pickup Order, and only then. The Buyer portal shows a Pay button for it.
- [ ] When the Payment clears, the Order becomes Completed exactly once, and the Farmer's Payout is scheduled once.
- [ ] Delivered Orders still behave exactly as before.

## Comments
