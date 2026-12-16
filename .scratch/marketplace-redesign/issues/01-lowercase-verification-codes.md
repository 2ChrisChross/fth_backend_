# 01: Lowercase Verification Codes are accepted

**What to build:** A Buyer, Mover Manager or Farmer who types their Verification Code in lowercase, or with spaces or dashes, is Verified just as if they had typed it exactly as printed. Codes issued before the current 8-character format keep their exact-match check.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] A code entered in lowercase verifies the Account.
- [x] A code entered with spaces or dashes verifies the Account.
- [x] A wrong code is still rejected and still counts towards the throttle.
- [x] Legacy plain-text codes behave exactly as before.
- [x] Tests cover all of the above for each kind of Account.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 01" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
