# 08: Compress API answers

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

**Status:** resolved (branch perf-06-08)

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

### 2026-12-24 (builder)
- Built: `shared.middleware.ApiGZipMiddleware`, right after `SecurityMiddleware`. Not plain `GZipMiddleware`, and not a subclass: Django's matches `gzip` case-sensitively and counts `gzip;q=0` as yes, so the middleware parses `Accept-Encoding` itself (`accepts_gzip`) and compresses with Django's `compress_string(..., max_random_bytes=100)`, as `GZipMiddleware` does.
- Compresses only when all hold: path under `/api/`; `application/json`; not streaming (so no `FileResponse`); no `Content-Encoding`; body ≥ 1,024 bytes; `Accept-Encoding` names gzip with q > 0; **no session cookie** on the request. The last one is mine, beyond the ticket: the Staff routes under `/api/farmers/admin/` are `SessionAuthentication`, so a cross-site page could make a signed-in Staff browser send them; they stay plain. Bearer-token calls (the apps and the portals' JS) can't be forged that way, and a `csrftoken` cookie alone doesn't stop compression.
- `Vary: Accept-Encoding` goes on every answer that passed the first checks (compressed or not), since its form now depends on that header. Strong `ETag`s are weakened when compressed (none are set today).
- Kill switch `API_GZIP` (default on; `off` in Render turns it off without a code deploy), because the one real risk is an app that sets `Accept-Encoding: gzip` by hand and then reads the bytes as JSON (OkHttp stops decompressing when the app sets the header itself). Said so in farmers/MOBILE_API_CHANGELOG.md.
- Tests (`shared/test_api_gzip.py`, written first: the import failed before): 12 unit tests on the middleware (gzip and decompress equal, `Content-Length`, `Vary`, header variants incl. `GZIP`, `q=0`, `br;q=1.0, gzip;q=0.8`, small, HTML under and outside `/api/`, JSON outside `/api/`, streaming, `FileResponse`, already encoded, session vs csrftoken cookie, `ETag`, `API_GZIP` off, position in `MIDDLEWARE`) and 4 through the whole stack (Farmer `notifications/` same bytes after decompression; `/api/logistics/` keeps its `Deprecation` header; Farmer and Buyer portal dashboards and `/dashboard/login/` not compressed; the Xendit webhook and `/api/sms/inbound/` answer with the same status and bytes with and without the header, and plain).
- Xendit webhook and SMS inbound: their answers are under 100 bytes (`{"outcome": …}`, `{"received": true}`, `{"detail": …}`), so they are never compressed; nothing about how we read their requests changed.
- Measured (scratch script, WSGI handler, demo database with the 06 seed, median of 7, without → with the header):
  - Farmer `notifications/` (3,561 items): 543,780 → 22,368 bytes (24.3×), 57.5 → 57.7 ms.
  - Farmer `v3/orders/`: 1,554 → 723 bytes; Buyer `v3/listings/`: 1,190 → 446 bytes (the demo has few rows; the survey's 377 KB `open-deliveries/` → 13 KB is the bigger case).
  - `unread-count/` (15 bytes) and empty lists: unchanged, as intended.
- Owner: the survey's `curl` check of Render's edge is no longer needed; after this deploy the answer carries `Content-Encoding: gzip` either way.
