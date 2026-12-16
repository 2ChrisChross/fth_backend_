# 05: Mover in the data model

**What to build:** The models, database tables, fields and role behind Movers are renamed to the glossary's terms through migrations. Existing data and existing Accounts are kept. The logistics-side "business" names (business id, business name) become Mover names, because **Business** is reserved for Buyers.

**Blocked by:** 04

**Status:** resolved

- [x] The Mover model, its table and its fields use Mover names, and no Mover field is called "business".
- [x] The Logistics Manager role becomes Mover Manager without changing anyone's role.
- [x] The migrations run forward on a copy of production-shaped data, and every row is kept.
- [x] The test database preparation command still builds a working test database.
- [x] The full test suite passes.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 05" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
