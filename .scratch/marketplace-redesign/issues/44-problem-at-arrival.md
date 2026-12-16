# 44: A problem at arrival is settled by Staff

**What to build:** Instead of paying, the Buyer can report a problem: short, damaged or wrong produce. This pauses the Payment request. On the dashboard, Staff settle it:
- they set how much the Buyer owes, anywhere from the full amount to nothing;
- they set which Payout bears the shortfall: the Farmer's for short or wrong produce, the carrier's Delivery Fee for damage in transit.

The Payment is then requested for the settled amount, with a fresh 24-hour window. An amount of nothing completes the Order with no Payouts.

Reworks ticket 22's problem report.

**Blocked by:** 43

**Status:** ready-for-agent

- [ ] The Buyer can report a problem on their own Order while its Payment is requested and unpaid; the window stops running.
- [ ] Staff can settle it with an amount and a split, and the Payouts shrink by exactly that split.
- [ ] Settling requests the Payment for the new amount with a fresh 24-hour window and notifies the Buyer.
- [ ] Settling at nothing completes the Order with no Payment and no Payouts.
- [ ] Every settlement is audited.

## Comments
