# 03: Look up Business addresses once per request

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** ready-for-agent

**Blocked by:** none

## Problem
`businesses/delivery_fees.py:91` `business_address` runs one query per row.

## What to build
- Load the addresses needed by a request in one query (a per-request lookup passed down, or prefetch), keeping `business_address`'s answer the same for single callers.
- Expected (survey): `open-deliveries/` 174 → 25 queries, `open-deliveries/groups/` 350 → 25, `v3/deliveries/` 258 → 22, Buyer `notifications/?limit=20` 197 → 48.

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments
