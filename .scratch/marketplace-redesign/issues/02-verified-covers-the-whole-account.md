# 02: Verified covers the whole Account

**What to build:** When an Account becomes Verified, by redeeming its Verification Code or by Staff verifying it by hand, every phone number and email address of that Account is marked verified as well. The separate verified flags on a Buyer's Business and on a Mover are removed, and every screen that showed them shows the Account's Verified state instead.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Redeeming a Verification Code marks all of the Account's phone numbers and email addresses verified.
- [x] Staff verifying an Account by hand does the same.
- [x] The Business-level and Mover-level verified flags are removed by a migration, and nothing reads them.
- [x] The dashboard and portals show the Account's Verified state where they used to show those flags.
- [x] Tests cover the code path and the Staff path.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 02" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
