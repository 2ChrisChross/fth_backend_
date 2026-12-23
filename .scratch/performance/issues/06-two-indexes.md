# 06: Two indexes, built without blocking writes

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** ready-for-agent

**Blocked by:** 02 (merge order)

## Problem
Survey EXPLAIN ANALYZE: `CONVERSATION_MESSAGES (conversation_id, id)` takes the slow query 3,195 → 13.7 ms even alone; `NOTIFICATIONS (user_id, created_at DESC, notification_id DESC)` takes `?limit=20` 1.6 → 0.76 ms and grows with inboxes.

## What to build
- Add both with `AddIndexConcurrently` in a non-atomic migration (so writes aren't blocked on the live database), declared on the models' `Meta.indexes`. Check the models aren't `managed = False` in a way that needs a different approach.
- No other index is indicated at demo sizes; don't add speculative ones.

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments
