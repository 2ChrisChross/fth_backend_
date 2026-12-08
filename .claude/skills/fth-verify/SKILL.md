---
name: fth-verify
description: Run the Farm to Home backend's verification suite (Django checks, migration drift, Python and Node tests, ruff) and report results honestly. Use before saying a change is done, before committing, or when asked to "test", "check" or "verify".
---

# Verify a change

Run these from the repo root using the project venv (`.venv`). On Windows the
interpreter is `.venv/Scripts/python`; in Git Bash, plain `python` usually
resolves to it.

## 1. Fast checks (no database needed)

```sh
python manage.py check
python manage.py makemigrations --check --dry-run   # must print "No changes detected"
python -m ruff check <changed files>                # lint only what you touched
node --test farmers/test_*.js dashboard/test_*.js logistics/test_*.js   # portal JS unit tests
```

- The repo already has about 137 ruff findings, mostly E501 long lines. Don't
  add new ones. Don't mass-reformat unrelated files.
- If `makemigrations --check` reports changes, you either forgot a migration or
  changed a model by accident.

## 2. Django tests (need PostgreSQL)

```sh
python manage.py test farmers businesses logistics shared dashboard
```

- Settings only allow PostgreSQL. Credentials come from `DATABASE_URL` or
  `POSTGRES_DB/USER/PASSWORD/HOST/PORT`.
- If you see `fe_sendauth: no password supplied`, the environment has no
  password. **Ask the user** to set `POSTGRES_PASSWORD` in the shell. Never
  guess, invent or hard-code it.
- Tests marked `FTH_DATABASE_TESTS=1` need a **disposable**, preinitialised test
  database that already has the historical schema. Use `--keepdb` only with that
  database.
- **Never** point tests or seed commands at Render or production.
- Run the narrowest test module first, for example
  `python manage.py test businesses.test_workflows`, then the full suite.

## 3. Deployment-sensitive changes

If settings, security or static files changed:

```sh
python manage.py check --deploy
```

It currently fails on `mail.E001` (console email backend) and warns about HSTS,
SSL redirect, secure cookies and DEBUG. Report any **new** issues.

## Reporting

- Say exactly which commands ran and what they returned.
- Say which commands could not run, and why (for example, no Postgres password).
- Never call tests "passing" if they did not run.
