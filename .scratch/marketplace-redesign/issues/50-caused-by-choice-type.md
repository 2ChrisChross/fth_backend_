# 50: `caused_by` is a choice type, not bare strings

**What to build:** The code review of 2026-12-17 deferred this (docs/ARCHITECTURE.md §20 gap 15). The audit entry for an Order that ends early, and the Staff audit entries beside it, say what caused the change in `caused_by` (ticket 37). The value comes from three bare string constants, `BY_STAFF`, `BY_BUYER` and `BY_SYSTEM`, in `businesses/order_audit.py`, and nothing stops a caller passing any other string. Replace them with a TextChoices-style type that every caller uses. Keep the stored values identical (`staff`, `buyer`, `system`), so existing audit rows read the same.

**Blocked by:** none

**Status:** resolved

- [x] `caused_by` comes from one choice type; `BY_STAFF`, `BY_BUYER` and `BY_SYSTEM` are gone.
- [x] Every audit entry that records `caused_by` uses it.
- [x] The stored values are unchanged: `"caused_by": "staff"`, `"buyer"` and `"system"` in the audit row's new values.
- [x] An unknown cause is refused rather than stored.

## Comments

- 2026-12-17 (implementer, branch `ticket-49-51`): `businesses/order_audit.py` `CausedBy` (TextChoices `staff`, `buyer`, `system`) replaces `BY_STAFF`/`BY_BUYER`/`BY_SYSTEM` in every caller (`order_flow`, `cancellation`, `lapses`, `payment_window`, `problems`, `movers/releases.py`, `payments/service.py`). `audit_order_ended` stores `CausedBy(caused_by).value`, so an unknown cause raises ValueError before anything is written. Stored JSON is unchanged; the existing audit tests that check `"caused_by": "staff"` etc. pass as they were. No migration. See CHANGES.md "Ticket 50".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3`; 541 tests and 25 portal JS tests pass there.
