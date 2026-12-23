# 01: Remember enumerated values per process

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** resolved (branch perf-01-03)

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

### 2026-12-24 — built (branch perf-01-03)

**Change:** `shared/registration.py`. `resolve_enum_order_id` keeps the values
it has found in a per-process dict keyed by (database alias, type, value as
given); values not found are looked up again every time. The ordering column
is found once per process from the table's columns (`order_id` where the
legacy column exists, else `ordering`, the same preference as before), so the
failing `SELECT order_id`, its rollback and the Postgres ERROR line are gone.
`clear_enum_cache()` forgets everything; it also runs on `post_save` and
`post_delete` of `EnumeratedValue` and on `post_migrate`. The SELECT and the
column lookup still run inside `atomic()` with errors answered as `None`, as
before, so a failing lookup can't break an outer transaction.

**Decisions:**
- Hits only are cached (a value added later is found at once).
- Keys use the strings as given, not lowercased in Python, so two spellings
  that Postgres's `LOWER()` and Python's `lower()` treat differently can never
  share an answer.
- A change made straight in the database (not through Django) is seen after
  the next restart. Enumerated values are written only by migrations.

**Safety net:** `shared/test_conversation_world.py` (a rich world: 3 Farmers,
3 Buyers, 2 Movers, a Mock Buyer, an unverified and a deleted Account, blocks,
read pointers, photos, long and unsent messages, an empty Conversation) and
`shared/test_enum_lookup.py`: every person's `conversations/` (two pages),
`notifications/unread-count/`, `notifications/?limit=20` and `me/` answer
byte for byte as with a copy of the old lookup patched in everywhere; the
same answers as the old lookup for 11 inputs (digits, blanks, None, unknown
values, odd case and spaces); no enum query once known, with 13 or 19
conversations (red before: 106 enum statements for the Farmer's list); no
failing statement on a first lookup; saving or deleting a row forgets it; the
legacy `order_id` column, added in the test's transaction, is preferred.

**Measured** on a demo database seeded like the survey's (`fth_demo_perf13`:
575 Orders, 18,101 Notifications, 82 Conversations, 11,880 messages, plus
unsent latest messages, photos and Buyers with several Businesses), Django
test client with a real JWT, median of 3 warm calls, time frozen. "q" counts
the statements Django executes; BEGIN/ROLLBACK/COMMIT are not counted, so the
saving on the wire is about three times the drop shown (6 round trips per
lookup before). All 94 route answers (every polled route for 8 accounts) were
byte-identical before and after.

| Route | q before → after | ms before → after |
|---|---|---|
| Farmer `conversations/` | 437 → 97 | 3,962 → 3,425 |
| Buyer `conversations/` | 469 → 79 | 1,976 → 1,882 |
| Mover `conversations/` | 561 → 115 | 630 → 465 |
| any `notifications/unread-count/` | 4 → 2 | 4.2 → 1.8 (Farmer) |
| every other authenticated route | −2 | ±noise locally |

The conversation lists stay slow until ticket 02 (the latest-message query).

