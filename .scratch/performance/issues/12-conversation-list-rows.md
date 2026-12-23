# 12: Conversation list without per-row queries

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong", and later "Continue on working while I'm gone and do as much work as possible without my help". Measurements: `../survey.md`.

**Status:** ready-for-agent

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
