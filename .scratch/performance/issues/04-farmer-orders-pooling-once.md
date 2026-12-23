# 04: Build shared-pickup candidates once per Farmer request

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** ready-for-agent

**Blocked by:** 01, 03 (merge order)

## Problem
Farmer `v3/orders/` and Farmer `notifications/`: ~9,600 queries and ~10 s for 221 Orders. `pooling_for` (`farmers/orders_v3.py:81` → `movers/consolidation_groups.py:174-205`) re-runs the shipping-Orders query and rebuilds every candidate for each Order: cost grows with own Orders × all shipping Orders, and will pass gunicorn's 30 s timeout as data grows (502s).

## What to build
- Compute the candidates once per request and look each Order up in them; same `pooling`/shared-pickup facts per Order. Keep the Consolidation Group rules in one place (ADR 0009); don't copy them.
- Expected: under 200 ms for the same data (survey estimate).

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments
