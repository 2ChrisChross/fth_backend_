# 09: gunicorn workers, threads and timeout

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** ready-for-human

**Blocked by:** owner (Render settings, plan memory)

## Problem
The start command has no options: one sync worker unless `WEB_CONCURRENCY` is set on Render, and a 30 s timeout. A Django process is ~110 MB.

## What to build
- Owner: check `WEB_CONCURRENCY`, the instance's memory, and the Postgres connection limit on Render.
- Then set something like `--workers 2 --threads 4 --timeout 60` (fits 512 MB) in the start command; with 07, workers × threads must stay under the Postgres limit.

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments
