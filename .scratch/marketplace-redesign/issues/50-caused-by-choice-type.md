# 50: `caused_by` is a choice type, not bare strings

**What to build:** The code review of 2026-12-17 deferred this (docs/ARCHITECTURE.md §20 gap 15). The audit entry for an Order that ends early, and the Staff audit entries beside it, say what caused the change in `caused_by` (ticket 37). The value comes from three bare string constants, `BY_STAFF`, `BY_BUYER` and `BY_SYSTEM`, in `businesses/order_audit.py`, and nothing stops a caller passing any other string. Replace them with a TextChoices-style type that every caller uses. Keep the stored values identical (`staff`, `buyer`, `system`), so existing audit rows read the same.

**Blocked by:** none

**Status:** ready-for-agent

- [ ] `caused_by` comes from one choice type; `BY_STAFF`, `BY_BUYER` and `BY_SYSTEM` are gone.
- [ ] Every audit entry that records `caused_by` uses it.
- [ ] The stored values are unchanged: `"caused_by": "staff"`, `"buyer"` and `"system"` in the audit row's new values.
- [ ] An unknown cause is refused rather than stored.

## Comments
