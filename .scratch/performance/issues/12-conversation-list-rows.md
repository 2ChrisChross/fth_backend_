# 12: Conversation list without per-row queries

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong", and later "Continue on working while I'm gone and do as much work as possible without my help". Measurements: `../survey.md`.

**Status:** resolved (branch perf-12)

**Blocked by:** soft-deletes 02 (it changes the block code in the same file; build after it, on top of it)

## Problem
Survey 1.6: after tickets 01-02, the conversation list still makes about 4 queries per row (97 statements for 28 rows): a MockBuyer lookup (`shared/conversations.py` ~:49), 2 MessageBlock queries (~:96-100) and an unread `COUNT` (~:156-158).

## What to build
- One query each for the page: MockBuyers by `buyer_id__in`; blocks where either side is the user; unread counts in one grouped query (or `Count(filter=...)`). Same answers, same order.
- Block state is a safety feature: the safety-net fixture must include blocks in both directions, an unblocked pair, Mock Buyers, unread and read conversations, unsent messages. Sending stays re-checked on POST.

## Tests
Before changing code, a test that records the full JSON answer of each affected route on a rich fixture and asserts it identical after, plus a query-count test whose ceiling does not grow with the number of rows (run it red first). One commit per ticket.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md.

## Comments

### 2026-12-24 — built (branch perf-12)

**Change:** `shared/conversations.py`. `page_data` now fetches, once for the
whole page: the latest messages (`last_messages`, ticket 02), the other
people who are Mock Buyers (`mock_buyer_ids`: `buyer_id IN`, only for
available people, as before), the live blocks between the user and the
page's other people in either direction (`block_pairs`: one query on
`MESSAGE_BLOCKS`, only for people a block can matter for), and the unread
counts (`unread_counts`: one grouped query, `(conversation = c AND id >
read pointer) OR ...` excluding the user's own messages, exactly the old
per-row filter). The availability and role checks stay in Python (no
query since ticket 01). `conversation_data` is `page_data` for one
conversation, so POST `conversations/`, block, unblock and a new Mock
Buyer answer through the same code as the list.

**Decisions:**
- Blocks are fetched for the page's other people, not "every block where
  either side is the user": same answer, and a user with many blocks does
  not read them all on every poll.
- `block_state(user, other)` keeps its signature; with no page facts it
  runs one query (two before) on `MESSAGE_BLOCKS`. Sending (message POST,
  inside its transaction), the upload slot and the Mock Buyer reply still
  call it themselves, so a stale badge can never let a blocked user send.
  The display and the check now share one rule (`_blockable` +
  `block_pairs`), so they cannot drift.
- Unread counts use each conversation's read pointer from the row already
  loaded (as before), as one range per conversation, so Postgres reads
  only the unread part of each thread from the ticket 06 index. The
  alternatives (`Count(filter=...)` on the list query, or a join comparing
  to the stored pointer) would read every message of long threads.
  Unsent messages and messages whose sender has gone still count.
- No index, no migration, no new dependency, no API change.

**Safety net:** `shared/test_conversation_rows.py`, on ticket 01's world
plus: blocks both ways on one pair, an ended block (history only), blocks
hidden by the role/account checks (same role, unverified, deleted, someone
on no page), a Mock Buyer of another Farmer that its owner blocked, one
being deleted (left out), one no longer verified, a long thread read to
the end and one read part way, and 23 more rows (blocks either way, Mock
Buyers, photos, unsent, unread). The old per-row code is kept in the test
and patched in everywhere to compare: every person's list unpaged and on
five pages (including `?limit=100` and a page past the end), with and
without the extra rows; POST `conversations/`, block and unblock for every
conversation and side (each rolled back); `block_state` for every pair of
15 people and `None`; sending and the upload slot refused (403) whichever
side blocked, allowed after an unblock, refused right after a new block.
The statement-count test was red first (31 → 91 statements for the unpaged
list with 15 more rows; 32 → 76 with `?limit=20`) and is now flat (6 and
7). Mutations checked: dropping the other side's block, not counting
messages whose sender has gone, and losing the Mock Buyer flag each fail
it.

**Measured** on a throwaway demo database (`fth_perf12_demo`, made from
the test schema, dropped afterwards): 3 big accounts with 28-31
conversations each (one 3,000 messages long; 28,440 messages in all),
blocks both ways, 3 Mock Buyers, unsent messages and photos; a Buyer with
300 conversations; a small account with 2. Django test client with a real
JWT, median of 5 warm calls, the old code patched in for "before". Every
answer byte-identical.

| Route | q before → after | ms before → after |
|---|---|---|
| Farmer `conversations/` (31 rows) | 127 → 6 | 67.0 → 14.0 |
| Buyer `conversations/` (28) | 115 → 6 | 61.7 → 13.1 |
| Mover `conversations/` (28) | 115 → 6 | 60.5 → 12.8 |
| any big account `?limit=20` | 84 → 7 | 45 → 12 |
| any big account `?limit=5&offset=3` | 24 → 7 | 15-18 → 8-9 |
| Buyer with 300 conversations, unpaged | 1,203 → 6 | 594 → 58 |
| small account (2 rows) | 7 → 6 | 7.1 → 7.1 |

`EXPLAIN (ANALYZE, BUFFERS)` of the unread query for the Farmer's 31
conversations: one bitmap heap scan on the thread index, 1.9 ms, 188
shared buffers; for 300 conversations 0.9 ms (2.6 ms planning). For 300
rows most of the 58 ms is spent in Python, not Postgres (the unread query
takes about 28 ms called from Python against about 3.5 ms in Postgres,
the rest presumably building and compiling the 300 ranges; not profiled);
clients that send `?limit=` (ticket 10) avoid it.
