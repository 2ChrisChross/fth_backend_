# 10: Changes the mobile app must adopt

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** needs-info

**Blocked by:** the mobile developers

## Problem
`notifications/` without `?limit=` returns every row (3,561 rows, 2.4 MB) every minute; Orders and Trips lists return the whole history; `fits_vehicles` is 70% of each `open-deliveries/` row; a combined Mover refresh would help once 01–05 are in.

## What to build
- Ask the mobile developers to send `?limit=` on `notifications/`, use the paginated lists, and send `Accept-Encoding: gzip`; then consider a default limit and a combined Mover refresh. Nothing to build until they answer.

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments
