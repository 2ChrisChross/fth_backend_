# 08: Compress API answers

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** ready-for-agent

**Blocked by:** none

## Problem
No compression: answers are 16–29× bigger than needed (`open-deliveries/` 377 KB → 13 KB gzipped, ~1 ms CPU). Unknown whether Render's edge already compresses (survey has a curl check for the owner).

## What to build
- Compress JSON answers under `/api/` only when the client sends `Accept-Encoding: gzip` and the body is over a small size. Don't compress HTML pages that carry CSRF tokens or secrets (BREACH): so not plain `GZipMiddleware` for everything. Streaming/file answers untouched.
- Test: same body after decompression, `Content-Encoding`/`Vary` headers right, HTML pages not compressed.

## Tests
**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md (and API_GUIDE.md only if a documented behaviour changes).

## Comments
