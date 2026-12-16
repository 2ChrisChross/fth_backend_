# 18: Payout number

**What to build:** A Farmer or Mover Manager gives one GCash number for their Payouts. Setting it the first time is immediate. Changing it later creates a request that Staff must approve on the dashboard, and Payouts keep going to the old number until then. The Account is notified of every change request and its outcome.

**Blocked by:** 06

**Status:** resolved

- [x] Farmers and Mover Managers can view and set their Payout number.
- [x] A change waits for Staff approval, and Staff see pending changes on the dashboard.
- [x] The Account is notified when a change is requested, approved or rejected.
- [x] Buyers have no Payout number.
- [x] Every approval and rejection is audited.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 18" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
