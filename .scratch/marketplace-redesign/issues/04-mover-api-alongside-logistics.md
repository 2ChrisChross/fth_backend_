# 04: Mover API alongside Logistics

**What to build:** The first step of renaming "logistics" to **Mover**, done so that nothing breaks:
- Every Mover endpoint is reachable under `/api/movers/`, and `/api/logistics/` keeps working as a deprecated alias.
- The Mover portal, emails and notifications say "Mover" and "Mover Manager".

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Every current logistics endpoint answers identically under `/api/movers/`.
- [x] `/api/logistics/` still works and is marked deprecated in API_GUIDE.md.
- [x] Text that users see says Mover and Mover Manager, never logistics company or logistics manager.
- [x] Tests run against both URL prefixes.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 04" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
