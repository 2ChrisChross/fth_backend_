# 06: Mover in the rest of the code and docs

**What to build:** Every remaining "logistics" name in the code, templates, static files and docs is renamed to the Mover vocabulary, except the deprecated `/api/logistics/` alias. After this ticket, a search for "logistics" finds only that alias, the old migrations and the changelog's history.

**Blocked by:** 05

**Status:** resolved

- [x] Code, templates and docs use Mover, Mover Manager, Driver and Carrier as the glossary defines them.
- [x] The only remaining uses of "logistics" are the deprecated alias, past migrations and changelog history.
- [x] The full test suite and the JavaScript portal tests pass.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 06" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
- 2026-12-16 (Claude): Code review follow-up: three "logistics" names remain (app label, role name, R2 folder). Keep or rename: ticket 34.
