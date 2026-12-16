# 03: One phone number per Account

**What to build:** Registration rejects a phone number that another Account already uses, whatever way it is typed (spaces, +63, leading 0). The data-integrity audit reports any phone numbers that existing Accounts already share, so Staff can sort them out before a uniqueness rule is enforced in the database.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Registering a Farmer, Buyer or Mover Manager with a phone number already used by another Account fails with a clear message.
- [x] Different spellings of the same number count as the same number.
- [x] The data-integrity audit lists shared phone numbers and which Accounts share them.
- [x] Tests cover each registration path.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 03" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
