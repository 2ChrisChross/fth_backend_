# 06: Two indexes, built without blocking writes

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** resolved (branch perf-06-08)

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

### 2026-12-24 (builder)
- Built: `conversation_thread_idx (conversation_id, id)` on `ConversationMessage.Meta.indexes` and `notification_newest_idx (user_id, created_at DESC, notification_id DESC)` on `Notification.Meta.indexes`; migration `api.0033_performance_indexes` uses `AddIndexConcurrently` with `atomic = False` (both models are managed, so no special handling). `makemigrations --check` is clean. The migration ran on the empty test database (`manage.py test --keepdb`) and forwards/backwards/forwards on a populated demo database.
- Index name: Django's limit is 30 characters, so `conversation_thread_idx`.
- Tests (`shared/test_indexes.py`, written first; the index and plan tests failed before the migration): both indexes exist, are valid and have the right column order; the old `notification_inbox_idx` is kept; `EXPLAIN` of a thread's latest message (the list preview) uses `conversation_thread_idx`; `EXPLAIN` of a `?limit=20` inbox page uses `notification_newest_idx` with no Sort; the API answers (`notifications/?limit=20&offset=40`, `messages/?after=`) are the ones the ordering defines (passed before and after). I first also asserted the plans of the `?after=` poll and of an unread count, but at test sizes the planner flips between the new index, the FK index and the primary key depending on statistics (it failed in the full `shared` run), so those two are not asserted.
- Measured (EXPLAIN ANALYZE, median of 7, demo database with 11,840 messages in 28 interleaved threads and 9,764 notifications, 3,561 for `demo_farmer`), without → with:
  - `notifications/?limit=20`: 1.10 → 0.02 ms (Sort over a bitmap scan → Index Scan on the new index).
  - `?limit=20&offset=1000`: 1.21 → 0.22 ms.
  - `conversations/` latest-message query (as it is before ticket 02): 38.5 → 36.1 ms here; the planner uses the new index as an Index Only Scan inside the subquery. The survey measured 3,195 → 13.7 ms on its data shape. Ticket 02 rewrites this query anyway.
  - `messages/?after=` and unread counts: 0.06–0.17 ms either way at this size; the planner still prefers the primary key or the FK index there. The index is for when threads and the table grow.
  - Build: the whole `migrate api 0033` took under 2 s.
- Merge note: this adds `api.0033`. If another branch also adds an `api.0033`, renumber one before merging.
- Left for later: the single-column FK index on `CONVERSATION_MESSAGES.conversation_id` is now redundant; not dropped (survey: leave it).
