# 02: The conversation list's latest message in one cheap query

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** ready-for-agent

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
