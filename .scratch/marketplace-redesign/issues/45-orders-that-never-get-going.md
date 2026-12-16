# 45: Orders that never get going

**What to build:**
- **Unclaimed Delivery.** If no Mover has chosen a Delivery by its Pickup Date, the Buyer chooses between cancelling and switching to Buyer Pickup. Cancelling is free and gives no Strike, because it isn't their fault. Switching drops the Delivery Fee from what they'll owe.
- **A Buyer Pickup never collected.** If it isn't Picked Up within 3 days after its Pickup Date, it becomes **Lapsed**. Its stock goes back to the Crop, and the Buyer gets a Strike.

Reworks tickets 10 (Lapsed now means this) and 23 (no refunds).

**Blocked by:** 41, 42

**Status:** ready-for-agent

- [ ] On the Pickup Date, the Buyer of an unclaimed Delivery is offered the two choices. Neither moves any money.
- [ ] Cancelling ends the Order Cancelled, returns its stock and gives no Strike.
- [ ] Switching makes it a Buyer Pickup with no Delivery Fee, removed from the Open Deliveries.
- [ ] A Buyer Pickup not collected 3 days after its Pickup Date lapses exactly once, returns its stock, and gives the Buyer one Strike.

## Comments
