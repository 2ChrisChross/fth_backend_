# 07: Keep database connections open between requests

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** ready-for-agent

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
