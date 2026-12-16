# 32: Code uses the glossary's words for Carrier and choosing

**What to build:** Bring the code's names back in line with `GLOSSARY.md`. Found in the 2026-12-16 review:
- **Carrier** means "a Driver together with the Vehicle they are manning". The code also uses "carrier" for whoever is paid the Delivery Fee (the Mover or the Farmer). That party needs a name that doesn't clash, such as "whoever carried the Order", the glossary's wording for the Delivery Fee. If the concept needs a term of its own, propose it in the glossary first.
- A Mover **chooses** an Open Delivery. The code says `claim`, `claimed_by` and a `DELIVERY_CLAIMED` notification.

v3 is neither committed nor released to the mobile apps, so renaming API fields, model fields and the notification kind is cheap now and costly later. Rename the stored notification kind values in a migration too.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] "Carrier" in code only ever means a Driver with a Vehicle.
- [ ] Choosing a Delivery uses "choose" and "chosen" in code, API fields and notifications. The only exceptions are old migrations.
- [ ] Existing data keeps working after the migration.
- [ ] `API_GUIDE.md`, `docs/ARCHITECTURE.md` and the tests use the new names.

## Comments
