# 02: The conversation list's latest message in one cheap query

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** resolved (branch perf-01-03)

**Blocked by:** none

## Problem
`shared/conversations.py:115-132` finds each conversation's latest message with a correlated subquery: 3.2 s for the Farmer's list on demo data.

## What to build
- Rewrite as one `GROUP BY ... MAX(id)` (or equivalent) query; same rows, same order, unsent messages handled exactly as today.
- Expected (survey, with 01): Farmer `conversations/` 3,317 → 56 ms, Buyer 1,880 → 47 ms, Mover 543 → 63 ms.

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments

### 2026-12-24 — built (branch perf-01-03)

**Change:** `shared/conversations.py` `last_messages`: the latest ids come
from one grouped subquery, `id IN (SELECT MAX(id) … WHERE conversation_id IN
(page) GROUP BY conversation_id)`, with `image_count` counted as before. One
query (the survey suggested two; the subquery keeps it to one round trip).
No index added. Unsent messages are handled as before: an unsent message is
still the latest, previewed with no text and no photos (`_preview`
unchanged).

**Safety net:** `shared/test_conversation_latest.py` on the world from
ticket 01: every person's `conversations/` (three pages) answers byte for
byte as with a copy of the old correlated subquery patched in;
`last_messages` and `last_message_data` equal the old ones for every
person, including the Mock Buyer, unverified and deleted Accounts; unsent,
photo and empty conversations; one query with 17 or 25 conversations. The
old code was already one query, so a count ceiling can't be red; the test
that was red before the change checks the shape (`MAX(`, no per-row
`LIMIT 1`).

**Measured** (same demo database and method as ticket 01; the "before" is
before tickets 01 and 02, "01" is with 01 only). All 94 route answers
byte-identical.

| Route | q before → 01 → 02 | ms before → 01 → 02 |
|---|---|---|
| Farmer `conversations/` | 437 → 97 → 97 | 3,962 → 3,425 → **63** |
| Buyer `conversations/` | 469 → 79 → 79 | 1,976 → 1,882 → **49** |
| Mover `conversations/` | 561 → 115 → 115 | 630 → 465 → **71** |
| Buyer with one long thread (`perf_buyer1`) | 63 → 13 → 13 | 1,512 → 1,494 → **12** |
| Farmer `conversations/?limit=5&offset=3` | 88 → 22 → 22 | 168 → 137 → 18 |

`EXPLAIN (ANALYZE, BUFFERS)` of the new query for the big accounts' 28
conversations: 1.6–2.1 ms, 8 shared buffers (survey: 3,195 ms for the old
one). The remaining per-row queries (Mock Buyer, blocks, unread count:
survey 1.6) are not part of this ticket.

