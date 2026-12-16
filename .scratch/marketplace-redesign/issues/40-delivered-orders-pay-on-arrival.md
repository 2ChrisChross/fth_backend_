# 40: Delivered Orders are paid for on arrival

**What to build:** The same flow for Orders carried by a Mover or by the Farmer.
- An Accepted Order becomes an **Open Delivery** at once, or waits for the Farmer to deliver it.
- It is Picked Up, then **Arrived** with a photo. That requests the Payment (produce plus Delivery Fee) and notifies the Buyer.
- Paying is the Buyer's confirmation of receipt. When the Payment clears, the Order becomes **Completed**. The Farmer's Payout goes out, and the Delivery Fee Payout goes to whoever carried it.

Reworks tickets 17, 19, 20 and 22 (ADR 0005).

**Blocked by:** 39

**Status:** ready-for-agent

- [ ] Open Deliveries list Accepted Orders, and Movers can choose them before any Payment.
- [ ] A chosen Delivery, or one the Farmer carries, can be marked Picked Up and then Arrived with no Payment.
- [ ] Arrived requests the Payment and notifies the Buyer; the Buyer can pay an Arrived Order, and the Buyer portal shows a Pay button for it.
- [ ] When the Payment clears, the Order becomes Completed exactly once, and both Payouts are scheduled once.
- [ ] A Preorder is paid and paid out the same way, with no separate wait for Ready for Delivery.
- [ ] No v3 Order needs a Payment before pickup any more.

## Comments
