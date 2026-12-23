# 07: Keep database connections open between requests

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** resolved (branch perf-06-08)

**Blocked by:** none

## Problem
`CONN_MAX_AGE` is 0: every request opens a new connection (27 ms locally; `unread-count/` 2.3 ms on a reused connection vs 38.9 ms new).

## What to build
- `CONN_MAX_AGE` from an environment variable with a safe default (e.g. 60) and `CONN_HEALTH_CHECKS = True`; document the variable in docs/ARCHITECTURE.md's settings table and `render.yaml` comments. Note the connection-limit arithmetic (workers × threads ≤ the plan's Postgres connections) for the owner.
- Tests and the demo tool keep working.

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments

### 2026-12-24 (builder)
- Built: `conn_max_age()` in `fth_backend/settings.py` reads `DB_CONN_MAX_AGE` (empty or unset: 60; a non-negative whole number; anything else raises `ImproperlyConfigured` naming the variable). Both database branches get it plus `CONN_HEALTH_CHECKS = True` (`dj_database_url.parse(..., conn_max_age=..., conn_health_checks=True)` and the local dict). psycopg2 stays (no pool).
- Tests (`shared/test_database_connections.py`, written first; 8 failed before the change except the "0 behaves as before" and "same answer" ones): settings probes in fresh processes for the local and `DATABASE_URL` cases, the env override, 0, empty, and bad values; then three `GET /` through Django's real `WSGIHandler` against the test database (the request cycle runs `close_old_connections` as under gunicorn): one backend pid for all three by default, no connection held with `0`, identical bodies.
- Measured (scratch script, same WSGI handler loop, demo database on local Postgres 18, median of 35 warm calls, before = `DB_CONN_MAX_AGE=0`, run twice each):
  - `GET /` (health check): 28.7 / 31.2 ms → 0.4 / 0.3 ms.
  - Farmer `notifications/unread-count/`: 39.1 / 39.2 ms → 2.5 / 2.4 ms (p90 148 → 2.9 ms).
- Demo: `python -m tools.demo reset` ran twice and `serve` answered `/` and three logins; `runserver` closes connections at the end of each request thread (Django's `ThreadedWSGIServer.close_request`), so the demo holds none per request (2 connections on the demo database while serving: the server's own startup one and my check).
- For the owner (also in ARCHITECTURE §3 "Database connections" and the render.yaml comment): connections held at once = `WEB_CONCURRENCY` (1 if unset) × threads (1 for the sync worker) × 2 during a deploy (old and new instance) + 1 per running cron job + `migrate`/shells. With today's start command that is about 2 + 2 + 2 = 6. Check it against the PostgreSQL plan's connection limit on its Render page, and redo the sum when ticket 09 adds workers or threads. Undo: `DB_CONN_MAX_AGE=0` in Render.
- Not changed: the gunicorn start command (ticket 09).
