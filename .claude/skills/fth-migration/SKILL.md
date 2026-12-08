---
name: fth-migration
description: Change models or create Django migrations in the Farm to Home backend safely (legacy uppercase tables, the shared app's 'api' label, raw-SQL baseline, constraints on live data). Use whenever a model, constraint, index, enum seed or permission group changes.
---

# Model and migration changes

## Things specific to this repo

- **The `shared` app's label is `api`.**
  - Migrations: `python manage.py makemigrations shared`.
  - Dependencies and references use `("api", "00NN_…")` and `"api.User"`.
- **Legacy tables are UPPERCASE with explicit `db_table`** (`USERS`, `CROPS`,
  `MARKETPLACE_LISTINGS`, …). Keep `db_table` on legacy models, and quote these
  names in raw SQL. Newer models use Django's default table names
  (`businesses_orderreservation`).
- **A fresh database needs the historical SQL first.** Run
  `database_migrations/20260930_local_dev_schema.sql` before `migrate`, because
  the old tables were not created by migrations. Don't "fix" this by editing
  migrations that have already been applied.
- **Applied migrations are immutable.** Never edit them, renumber them, delete
  them, or use `--fake` as a shortcut. Make a new migration.
- **The Region III snapshot** (`shared/migrations/data/region3_localities_2026_q2.json`
  and `api.0013`) is frozen. Catalogue updates go in a new migration.
- **Enum values** live in `ENUMERATED_VALUES`. Add them with a data migration
  (see `api.0010` and `api.0016`). Lookups are case-insensitive, and code stores
  the `ordering` number.
- **New dashboard permissions** need a data migration that adds them to the
  right groups (see `farmers.0005` and `0007`): Reviewer, Code-mail clerk,
  Auditor, Support editor.

## Steps

1. Edit the model. Prefer nullable columns or `db_default` for new columns on
   big or live tables.
2. Generate it: `python manage.py makemigrations <app>`. Then **read the
   generated file**: rename the migration to something meaningful if it was
   auto-named, and check that it doesn't drop or rename anything you didn't
   intend.
3. For **constraints or indexes on existing data** (`CheckConstraint`,
   `UniqueConstraint`, `NOT NULL`):
   - First write an aggregate-only query to count rows that would violate it.
     Don't dump personal data.
   - Tell the user the count and plan the cleanup. Consider a staged rollout:
     add a nullable column, backfill it, then add the constraint.
   - On PostgreSQL, large index builds may need `AddIndexConcurrently` with
     `atomic = False`.
4. Write a reverse operation for data migrations (`RunPython(forward, backward)`)
   where that's possible.
5. Check: `python manage.py makemigrations --check --dry-run` prints "No changes
   detected", then `python manage.py migrate --plan`.
6. **Never run `migrate` against Render or production yourself.** Give the user
   the plan, and remind them to take a verified backup and test on a copy first.
7. Docs:
   - `farmers/MOBILE_API_CHANGELOG.md` "Migrations to apply", if the change
     affects the mobile app;
   - the `fth-update-docs` skill: ARCHITECTURE.md §17 (tables, constraints,
     latest migration per app, ER diagram) and the CHANGELOG "Migrations" line.
