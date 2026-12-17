# 44: A problem at arrival is settled by Staff

**What to build:** Instead of paying, the Buyer can report a problem: short, damaged or wrong produce. This pauses the Payment request. On the dashboard, Staff settle it:
- they set how much the Buyer owes, anywhere from the full amount to nothing;
- they set which Payout bears the shortfall: the Farmer's for short or wrong produce, the carrier's Delivery Fee for damage in transit.

The Payment is then requested for the settled amount, with a fresh 24-hour window. An amount of nothing completes the Order with no Payouts.

Reworks ticket 22's problem report.

**Blocked by:** 43

**Status:** resolved

- [x] The Buyer can report a problem on their own Order while its Payment is requested and unpaid; the window stops running.
- [x] Staff can settle it with an amount and a split, and the Payouts shrink by exactly that split.
- [x] Settling requests the Payment for the new amount with a fresh 24-hour window and notifies the Buyer.
- [x] Settling at nothing completes the Order with no Payment and no Payouts.
- [x] Every settlement is audited.

## Comments

- 2026-12-17 (implementer, branch `ticket-44`): `businesses/problems.py` has `report_problem` (moved from `completion.py`, now with a required `kind`: short, damaged or wrong) and `settle_problem`. Reporting works on an Arrived Order or a collected Buyer Pickup, within the 24 hours to pay, once, and not while a Payment started in the last hour is pending; it pauses the window (`order_flow.problem_open`). Staff settle on Marketplace Orders or the Order page: the amount owed and the Farmer's share of the shortfall; the Delivery Fee Payout of whoever carried it bears the rest. Audited `ORDER_PROBLEM_SETTLED_BY_STAFF`; `order.problem_settled` to Buyer, Farmer and carrier; fresh `payment_requested_at`; Payouts less their shortfall; nothing owed completes with no Payouts. Replaces Complete order (`staff_complete` removed). Choices to review: reporting is closed once the 24 hours to pay have run out (the Buyer pays late or calls Staff); a Payment started before the settlement for the old amount is retired, and if it clears anyway it is flagged `needs_attention`, kept `failed` and completes nothing. Migration `businesses.0025_problem_settlement`. See CHANGES.md "Ticket 44".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
