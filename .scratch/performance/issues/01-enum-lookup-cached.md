# 01: Remember enumerated values per process

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** ready-for-agent

**Blocked by:** none

## Problem
`shared/registration.py` `resolve_enum_order_id` first selects a column that may not exist (`order_id`), fails, rolls back and retries: 6 statements per lookup and an ERROR line in the Postgres log, on every authenticated request and ~170–217 times per `conversations/` request (via `role_for`). Enumerated values are only written by migrations.

## What to build
- Keep the answers in a per-process dict (hits only, or hits and misses with a way to clear it in tests); find the working column once per process instead of failing each time; keep both column names working (production may have the legacy `order_id`).
- Expected (survey): Farmer `conversations/` 1,117 → 97 statements.

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments
