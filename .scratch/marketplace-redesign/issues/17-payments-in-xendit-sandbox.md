# 17: Payments in the Xendit sandbox

**What to build:**
- A Buyer can pay an Accepted Order by GCash. The amount is one Payment: produce at the Agreed Price plus the Delivery Fee.
- Payments go through Farm to Home's own payment layer, which talks to Xendit's sandbox, so changing gateway later only replaces that layer.
- When the gateway confirms the Payment, the Order becomes **Paid**. A failed or abandoned Payment leaves it Accepted, so it can still lapse.
- Real Payments are switched off by configuration until ticket 16 is resolved.

**Blocked by:** 10, 15

**Status:** resolved

- [x] A Buyer can start a GCash Payment for their own Accepted Order and is sent to the gateway's page.
- [x] A verified gateway confirmation marks the Order Paid exactly once, even if the confirmation arrives twice.
- [x] Confirmations that fail signature checks are rejected.
- [x] Lapsing never touches a Paid Order, and a Payment for a Lapsed Order is refused.
- [x] Sandbox credentials come from configuration, and live mode needs an explicit setting.
- [x] Tests run without calling the real gateway.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 17" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed. Xendit e-wallet charge fields must be checked in the sandbox before go-live.
