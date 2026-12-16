# 06: Mover in the rest of the code and docs

**What to build:** Every remaining "logistics" name in the code, templates, static files and docs is renamed to the Mover vocabulary, except the deprecated `/api/logistics/` alias. After this ticket, a search for "logistics" finds only that alias, the old migrations, the changelog's history and three deliberate exceptions kept to protect existing data (ticket 34): the Mover app's Django label `logistics`, the legacy role name `Logistics_Manager` that registration still accepts, and the `logistics/` R2 folder for Mover documents.

**Blocked by:** 05

**Status:** resolved

- [x] Code, templates and docs use Mover, Mover Manager, Driver and Carrier as the glossary defines them.
- [x] The only remaining uses of "logistics" are the deprecated alias, past migrations, changelog history and the three exceptions of ticket 34.
- [x] The full test suite and the JavaScript portal tests pass.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 06" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
- 2026-12-16 (Claude): Code review follow-up: three "logistics" names remain (app label, role name, R2 folder). Keep or rename: ticket 34.
- 2026-12-17 (Claude): Ticket 34 decided (a): the app label, the legacy role name and the R2 folder stay, as deliberate exceptions. `docs/ARCHITECTURE.md` §4 lists them with the reason.
