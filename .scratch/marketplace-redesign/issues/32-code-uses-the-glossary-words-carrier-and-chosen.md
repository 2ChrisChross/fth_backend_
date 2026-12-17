# 32: Code uses the glossary's words for Carrier and choosing

**What to build:** Bring the code's names back in line with `GLOSSARY.md`. Found in the 2026-12-16 review:
- **Carrier** means "a Driver together with the Vehicle they are manning". The code also uses "carrier" for whoever is paid the Delivery Fee (the Mover or the Farmer). That party needs a name that doesn't clash, such as "whoever carried the Order", the glossary's wording for the Delivery Fee. If the concept needs a term of its own, propose it in the glossary first.
- A Mover **chooses** an Open Delivery. The code says `claim`, `claimed_by` and a `DELIVERY_CLAIMED` notification.

v3 is neither committed nor released to the mobile apps, so renaming API fields, model fields and the notification kind is cheap now and costly later. Rename the stored notification kind values in a migration too.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] "Carrier" in code only ever means a Driver with a Vehicle.
- [x] Choosing a Delivery uses "choose" and "chosen" in code, API fields and notifications. The only exceptions are old migrations.
- [x] Existing data keeps working after the migration.
- [x] `API_GUIDE.md`, `docs/ARCHITECTURE.md` and the tests use the new names.

## Comments
- 2026-12-17 (implementer, branch `ticket-32`): Done.
  - "Carrier" now only means a Driver with a Vehicle. The Delivery Fee payee is "whoever carried the Order" (`who_carried`, `carried_by`), the glossary's own wording, so no new term was needed.
  - Choosing uses `choose`/`chosen` throughout: `choose()`, `Delivery.chosen_by`/`chosen_at`, API `chosen_at`, `delivery.chosen`. I also renamed "unclaimed" to "unchosen" (`unchosen_*` fields, `unchosen-choice/`, `unchosen_choice_open`, `delivery.unchosen`), so that "claim" stays only in old migrations and in its unrelated JWT and upload-token senses.
  - Migrations: logistics 0012 and businesses 0017 use RenameField, so the data is kept. api 0024 rewrites stored notification kinds and is reversible, with a test.
  - 452 Python tests and 17 JS tests pass.
  - Backlog tickets 44 and 45 still say "carrier's Delivery Fee" and "Unclaimed Delivery". Read those as "whoever carried it" and "unchosen".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
