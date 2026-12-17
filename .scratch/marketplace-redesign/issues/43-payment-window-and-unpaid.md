# 43: The payment window, overdue Orders and Unpaid

**What to build:** The Buyer has 24 hours from the Payment request to pay, and is reminded before it runs out. When it runs out:
- the Buyer gets a **Strike** and can't propose new Orders until they pay;
- Staff are alerted to chase the Buyer;
- the Order stays Arrived (or Picked Up for a Buyer Pickup) and can still be paid late.

If Staff give up, they close it as **Unpaid** from the dashboard. Nobody is paid.

**Blocked by:** 40, 42

**Status:** resolved

- [x] A reminder goes out once before the 24 hours run out.
- [x] When the window runs out, the Buyer gets one Strike and Staff get one alert per Order, even if the scheduled command runs twice.
- [x] A Buyer with an overdue Order can't propose a new one; once they pay, they can again.
- [x] A late Payment still completes the Order and sends the Payouts.
- [x] Staff can close an overdue Order as Unpaid. After that it can't be paid, and no Payouts go out.

## Comments

- 2026-12-17 (implementer, branch `ticket-43`): `businesses/payment_window.py` holds the sweeps and `close_unpaid()`; `process_order_deadlines` reminds once 4 hours before the 24 hours run out (`payment_reminded_at`) and, when they run out, sets `payment_overdue_at`, records a `late_payment` Buyer Strike and emails Staff, each Order once. `propose` is 409 while the Buyer has an overdue unpaid Order. Staff close one as **Unpaid** from Marketplace Orders ("Overdue Payments") or the Order page (audited; refused while a Payment started in the last hour is pending); after that `pay/` is 409 and late money is flagged `needs_refund`, no Payouts. Choice to review: a closed Unpaid Order no longer blocks proposing (the Strike stays for Staff to judge the Account). A reported problem pauses the window (ticket 44 restarts it). Order objects add `pay_by` and `payment_overdue_at`. Migration `businesses.0024_payment_window_and_unpaid` (after tickets 41, 45 and 46's 0021-0023). See CHANGES.md "Ticket 43".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
