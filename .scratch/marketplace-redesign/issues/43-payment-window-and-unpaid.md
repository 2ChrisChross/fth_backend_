# 43: The payment window, overdue Orders and Unpaid

**What to build:** The Buyer has 24 hours from the Payment request to pay, and is reminded before it runs out. When it runs out:
- the Buyer gets a **Strike** and can't propose new Orders until they pay;
- Staff are alerted to chase the Buyer;
- the Order stays Arrived (or Picked Up for a Buyer Pickup) and can still be paid late.

If Staff give up, they close it as **Unpaid** from the dashboard. Nobody is paid.

**Blocked by:** 40, 42

**Status:** ready-for-agent

- [ ] A reminder goes out once before the 24 hours run out.
- [ ] When the window runs out, the Buyer gets one Strike and Staff get one alert per Order, even if the scheduled command runs twice.
- [ ] A Buyer with an overdue Order can't propose a new one; once they pay, they can again.
- [ ] A late Payment still completes the Order and sends the Payouts.
- [ ] Staff can close an overdue Order as Unpaid. After that it can't be paid, and no Payouts go out.

## Comments
