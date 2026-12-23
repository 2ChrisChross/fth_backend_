# Backend performance survey (measure only, no code changed)

Date: 2026-12-24. Branch measured: `fth-web-v3` at `40f55b3`.

## How it was measured

- A throwaway demo database (`fth_demo_perf`, made with `python -m tools.demo reset`, dropped afterwards), filled through the real API (propose, accept, choose, plan a Trip, picked up, arrived, paid) so every row is in a state the app can reach:
  - 11 Farmers, 314 Listings; `demo_farmer` has 42 Listings and 221 v3 Orders.
  - 21 Buyers; `demo_buyer` has 150 v3 Orders.
  - 575 Orders in all: 162 Open Deliveries, 229 chosen Deliveries, 48 Trips, 104 Completed.
  - `demo_mover` has 15 Vehicles, 15 Drivers, 124 active Deliveries and 47 Trips.
  - 18,101 Notifications: about 3,000 to 3,500 each for `demo_farmer`, `demo_buyer` and `demo_mover`, and 200 for everyone else. These were bulk inserted. Their `data.order_id` values are synthetic, so real inboxes, which carry more real Orders, would be heavier.
  - 82 Conversations and 11,880 messages. Each big account has about 28 Conversations, and one of them is 3,000 messages long.
- "Small" accounts (`small_farmer`, `small_buyer`, `small_mover`) have 1 to 4 Orders each. They show whether a cost grows with the user's own rows (N+1) or with the whole system.
- Each route was called through Django's test client with a real JWT, the full middleware stack and `CaptureQueriesContext`. The time is the median of 5 warm calls, in process, with Windows and Postgres 18 on the same machine. Production adds a network round trip per query and per connection, so production times will be **higher** than these.
- `EXPLAIN (ANALYZE, BUFFERS)` was run on every distinct SELECT.
- "What-if" numbers come from patching two helpers in memory in the measuring process. No repository file was changed.
- The scripts are outside the repo (session scratchpad): `perf_seed.py`, `perf_measure.py`, `perf_detail.py`, `perf_where.py`, `perf_explain.py`, `perf_whatif2.py`, `perf_whatif_conv2.py`.

## The polled routes as they are today

Columns: q = SQL statements per request, ms = server time, size = JSON bytes, gz = gzip size. None of these is paginated unless `?limit=` is sent. Without it every list returns **all** rows.

| Route (big account) | q | ms | size | gz | rows | small account q / ms | Grows with |
|---|---|---|---|---|---|---|---|
| F `farmers/listings/` | 11 | 17 | 25 KB | 1.9 KB | 42 | 11 / 6 | flat |
| F `farmers/orders/` (v1) | 8 | 7 | `[]` | | 0 | 8 / 6 | flat (always empty here) |
| F `farmers/v3/orders/` | **9,595** | **9,739** | 380 KB | 23 KB | 221 | 18 / 17 | own Orders × system-wide shipping Orders |
| F `farmers/notifications/` | **9,596** | **10,083** | **2.4 MB** | 133 KB | 3,561 | 19 / 21 | own Notifications + the Orders they name |
| F `notifications/?limit=20` | 33 | 36 | 43 KB | 3 KB | 20 | 20 / 18 | |
| F `farmers/conversations/` | 1,117 | **3,317** | 10 KB | 0.9 KB | 28 | 8 / 4 | Conversations (and messages in them) |
| B `businesses/v2/orders/` | 8 | 5 | `[]` | | 0 | 8 / 5 | flat (always empty here) |
| B `businesses/v3/orders/` | 647 | 560 | 259 KB | 15 KB | 150 | **188** / 208 | own Orders + **all** Open Deliveries |
| B `businesses/v3/listings/` | 18 | 45 | 181 KB | 8 KB | 314 | 18 / 53 | flat queries; size grows with Listings |
| B `businesses/notifications/` | 648 | 654 | 1.7 MB | 96 KB | 3,257 | 180 / 203 | own + all Open Deliveries |
| B `notifications/?limit=20` | 197 | 211 | 44 KB | 2.7 KB | 20 | 181 / 194 | all Open Deliveries |
| B `businesses/conversations/` | 1,249 | **1,880** | 10 KB | | 28 | 8 / 4 | Conversations |
| M `movers/deliveries/` (v1) | 9 | 8 | `[]` | | 0 | 9 / 7 | flat (always empty here) |
| M `movers/v3/deliveries/` | 258 | 257 | 168 KB | 8.6 KB | 124 | 12 / 16 | 2 queries per Delivery |
| M `movers/open-deliveries/` | 174 | 193 | **377 KB** | 12 KB | 162 | **174 / 196** | all Open Deliveries (same for every Mover) |
| M `open-deliveries/groups/` | 350 | 374 | 402 KB | 15 KB | 14 groups | **350 / 329** | 2 queries per Open Delivery |
| M `movers/trips/` | 103 | 100 | 34 KB | 2.7 KB | 47 | 11 / 5 | 2 queries per Trip; returns all Trips ever |
| M `movers/vehicles/`, `drivers/` | 9 | 4 | 3 KB | | 15 | 9 / 3 | flat |
| M `movers/notifications/` | 467 | 525 | 1.4 MB | 81 KB | 3,208 | 8 / 5 | own Notifications + Deliveries |
| M `movers/conversations/` | 1,413 | 543 | 10 KB | | 27 | 8 / 4 | Conversations |
| any `notifications/unread-count/` | 8 | 2.3 | 14 B | | | 8 / 2.3 | flat |
| any `me/`, `ratings/due/` | 8–10 | 3–7 | < 0.5 KB | | | same | flat |
| any `conversations/{id}/messages/?after=` (new) | 11 | 5 | 0.2 KB | | 1 | | flat (max 100 rows) |
| same, `?after=0` (first open) | 11 | 9 | 23 KB | 1.3 KB | 100 | | flat |

**Server time one open phone costs per minute** (sum of its polls at these data sizes, before any production network latency):

- Farmer: about **23 s per minute**. One open Farmer phone keeps one sync worker about 40% busy.
- Buyer: about 3.7 s per minute. Conversations are polled every 45 s.
- Mover: about 2.0 s per minute, from 9 calls.

On top of this, **every** request opens a new database connection (finding 3.1), which costs about 27 ms locally.

Because nothing is ever deleted (soft deletes, owner rule), every "all rows" list above keeps growing: the Orders lists, `trips/`, `notifications/` and the Conversations.

---

## 1) Pure query fixes, no behaviour change (least risk)

These change no JSON field and no rule. They only make the same answer with fewer queries. The existing tests are the safety net. Before each one, add a test that compares the new and the old output on a list with several rows, plus a query-count test (`assertNumQueries` on 1 row and on 5 rows).

### 1.1 Enum lookups: 6 SQL statements on every authenticated request

- **Routes:** every authenticated route (all of the polled ones). In the conversation list it runs about 170 to 217 times per request.
- **Measured:**
  - Of the 8 statements in `notifications/unread-count/`, 6 are this lookup.
  - Conversations: 1,117 → 97 statements (Farmer), 1,249 → 79 (Buyer), 1,413 → 111 (Mover) with only this fix.
  - Unread count: 2.3 → 1.9 ms locally. In production each removed statement is one network round trip, so the saving is likely several ms per request (not measured).
- **Cause:** `shared/registration.py:24-60`, `resolve_enum_order_id`.
  - It first runs `SELECT order_id FROM "ENUMERATED_VALUES" …` inside `atomic()`. This schema has no `order_id` column, so Postgres raises `column "order_id" does not exist`, Django rolls back, and the function retries with `ordering`.
  - Each lookup is therefore BEGIN, failing SELECT, ROLLBACK, BEGIN, SELECT, COMMIT, and every failed statement also writes an ERROR line to the Postgres log.
  - It is called on every request by `farmers/authentication.py:17` (`get_active_farmer`) and `shared/account_api.py:25` (`active_user`), and 3 times per `role_for` call in `shared/conversations.py:36-43`. `role_for` is called up to 5 times per conversation row (`:56`, `:89-90`).
  - `database_migrations/demo_dashboard_records.sql:68-73` says production *may* still have the legacy `order_id` column. Not verified. With it, the lookup is 3 statements instead of 6. Either way it repeats on every request.
- **Fix:** memoise `(type.lower(), value.lower()) → id` in a module-level dict. Cache only found values, not `None`. Separately, find out once which column exists (or try `ordering` first), so the failing statement goes away for the first lookup too.
- **Expected gain:**
  - −6 statements (−5 if production has `order_id`) on every request on every route.
  - −1,000+ statements on each conversations poll.
  - No more ERROR spam in the Postgres logs.
- **Risk if it went wrong:**
  - If Staff edited `ENUMERATED_VALUES` while the server runs, each worker keeps the old id until the next deploy or restart. The ids are already stored in `USERS.role` and elsewhere, so editing them live is unsafe today anyway.
  - A bug would show at once as 401s for one role, which is very visible. Undo is a one-function revert.
  - **Very low.**

### 1.2 Conversation list: "latest message" query takes 3.3 s

- **Routes:** `conversations/` for all three roles. Polled every 60 s, every 45 s by Buyers.
- **Measured (EXPLAIN ANALYZE):**
  - The one query takes **3,195 ms** for `demo_farmer`'s 28 conversations (4,091 messages) and 400 ms for the Mover.
  - Plan: for each of the 4,091 rows, a correlated subquery walks `CONVERSATION_MESSAGES_pkey` backwards, filtering out about 8,344 rows each time.
  - Rewriting it as `SELECT conversation_id, MAX(id) … GROUP BY conversation_id` takes **1.0 ms** on the same data, with no new index.
- **Cause:** `shared/conversations.py:115-132`, `last_messages` (`Subquery(latest)` inside the `id = (…)` filter).
- **Fix:** two queries. First the max ids:
  ```python
  ConversationMessage.objects.filter(conversation_id__in=ids)
      .values("conversation_id").annotate(m=Max("id"))
  ```
  Then the messages with those ids, `annotate(image_count=Count("images"))`. The output is the same.
- **Expected gain (what-if, with 1.1):** conversations 3,317 → **56 ms** (Farmer), 1,880 → 47 ms (Buyer), 543 → 63 ms (Mover). Queries 1,117 → 98.
- **Risk if it went wrong:** a wrong or missing last-message preview in the chat list. That is visible but harmless, and covered by `shared/test_conversations.py`. One-function revert. **Low.**

### 1.3 `business_address(buyer)`: one query per row, in five polled routes

- **Routes and measured counts:**

  | Route | Calls per request | Before | With a per-request memo by buyer id |
  |---|---|---|---|
  | `open-deliveries/` | 162 | 174 q / 193 ms | 25 q / 76 ms |
  | `open-deliveries/groups/` | 338 | 350 q / 374 ms | 25 q / 81 ms |
  | `v3/deliveries/` | 248 | 258 q / 257 ms | 22 q / 53 ms |
  | Buyer `v3/orders/` | 162 | | |
  | Buyer `notifications/?limit=20` | 162 | 197 q / 211 ms | 48 q / 77 ms |
  | Farmer `v3/orders/` | 8,932 + 82 + 55 | | |

  The Buyer routes pay this for **every Open Delivery in the system**, not their own, because of `consolidated_counts()` (finding 1.5).
- **Cause:**
  - `businesses/delivery_fees.py:91-99` runs `buyer.businesses.filter(...).select_related("address").first()` per call.
  - Callers:
    - `movers/open_deliveries.py:103` (`open_delivery_data`)
    - `movers/open_deliveries.py:144` (`chosen_delivery_data`, a second time for the same row)
    - `movers/consolidation_groups.py:59` (`candidate_for`)
    - `movers/consolidation_groups.py:205` (`pooling_for`)
- **Fix:** look the addresses up in bulk for the page. Either a `Prefetch("order__buyer__businesses", queryset=<same filter and order>, to_attr=...)` on the list querysets, read by `business_address` when present, or a `business_addresses(buyer_ids)` dict passed down. Same first-business rule (`order_by("business_id")`).
- **Expected gain:** as in the table. These are measured with a memo; a prefetch should do as well or better.
- **Risk if it went wrong:** a wrong drop-off area or address shown to a Mover, or wrong grouping. That is visible to Movers and has some impact on their decisions. It is checkable with an output comparison test. Easy revert. **Low.**

### 1.4 Farmer `v3/orders/` and Farmer `notifications/`: group pooling rebuilt for every Order (9.7 s)

- **Routes:** `farmers/v3/orders/` (polled), `farmers/notifications/` (polled). The second embeds the same Order data through `farmer_orders_by_id`.
- **Measured:**
  - 9,595 queries and **9.7 s** (221 Orders).
  - With 1.1 and 1.3 only: 484 queries and 1.9 s.
  - The small Farmer: 18 queries.
- **Cause:**
  - `farmers/orders_v3.py:81` calls `pooling_for(terms)` per Order.
  - `pooling_for` calls `pooling_matches` (`movers/consolidation_groups.py:174-195`), which runs a new `shipping_terms()` query for every Accepted Mover Order.
  - It then builds a `Candidate` for every other shipping Order in the window (`:59` `business_address`, `:56` uncached `terms.order.buyer`).
  - The cost is (own Accepted Orders) × (system-wide shipping Orders): roughly quadratic, and it grows as the marketplace grows.
- **Fix:** in `farmer_orders_data` (`farmers/orders_v3.py:85-91`), load `shipping_terms()` once for the date span of the page, build each `Candidate` once with the addresses looked up in bulk (1.3), and pass them to a `pooling_for(terms, candidates)` that filters in memory. The rule in `movers.consolidation.pooling_partners` stays as it is.
- **Expected gain:** estimated about 20 to 30 queries and well under 200 ms (not measured; the 1.9 s left after 1.3 is the per-Order re-query and Python re-building).
- **Risk if it went wrong:**
  - A wrong "nearby farms / total kg" pooling hint for Farmers. It is a hint, but it drives the shared-pickup nudge (ticket 28), so the logic must stay identical: same window, the Farmer's own Farm excluded, the Order itself excluded.
  - Test by comparing old and new output on a seeded set.
  - **Low to medium:** subtle logic, but a pure refactor.
- Note: at today's growth this route will eventually pass gunicorn's default 30 s timeout. The worker is then killed and the phone gets 502s every minute (see 6.1).

### 1.5 Buyer `v3/orders/` (and Buyer notifications): per-Order payment, Mover and group lookups

- **Measured:**
  - 647 queries / 560 ms for 150 Orders, and 498 queries left after 1.3.
  - A 4-Order Buyer still pays 188 queries.
- **Causes (all per Order):**
  - `businesses/orders_v3.py:126` → `payments/service.py:28-35` `live_payment`: 150 queries.
  - `businesses/order_flow.py:1234` → `mover_data` (`:1148-1167`): a Delivery query (136) plus `summary_of_user_id` Ratings (50).
  - `businesses/orders_v3.py:117` → `movers/consolidation_groups.py:107-121` `consolidated_with`: an active-Delivery query (136) plus a group count.
  - `businesses/orders_v3.py:134` → `consolidated_counts()` builds **every** Open Delivery's Consolidation Group (`consolidation_groups.py:86-104`), on every Buyer poll, for any Buyer.
- **Fix:**
  - One query for the page's live Payments, one for the active Deliveries with their Mover, one `summaries()` for those Movers' users, and one for the `chosen_group` counts. Pass them in the way `facts_by_order` already is.
  - Only call `consolidated_counts()` when the page holds an Accepted Mover Order that is not yet chosen.
- **Expected gain:** estimated about 20 to 25 queries and under 100 ms for 150 Orders. The small Buyer would drop from 188 to about 15. Not measured.
- **Risk if it went wrong:** a wrong "pay" state, Mover name or "goes with N others" on the Buyer's Order screen. The payment state is the sensitive one; the Pay button itself is decided by `actions`. Test the output on Orders in every status. **Low to medium.**

### 1.6 Conversation list: 4 more queries per row

- **Measured:** after 1.1 and 1.2, 97 statements for 28 rows. Per row:
  - MockBuyer lookup (`shared/conversations.py:49`)
  - 2 MessageBlock queries (`:96-100`)
  - an unread `COUNT` (`:156-158`)
- **Fix:** one query each for the page:
  - `MockBuyer` by `buyer_id__in`
  - blocks where either side is the user
  - unread counts with `Count(filter=Q(id__gt=...))`, or one grouped query
- **Expected gain:** 97 → about 8 queries, 56 → about 15 ms (estimate).
- **Risk if it went wrong:** wrong "blocked" or unread badges. Block state is a safety feature, so this is visible and sensitive. Sending is checked again on POST (`:338`), so a wrong badge cannot let a blocked user send. **Low to medium.**

### 1.7 Mover `trips/`: 2 queries per Trip, all Trips ever

- **Measured:** 103 queries / 100 ms for 47 Trips. The small Mover: 11.
- **Cause:** `movers/operations.py:167` (`trip.deliveries.exists()`) and `:241` (manifests query) in `trip_data`, called per Trip from `TripsView.get` (`:500-514`).
- **Fix:** `prefetch_related` of `manifests__order__terms` and of the deliveries (or an `Exists` annotation) on the list queryset.
- **Expected gain:** about 5 queries, under 20 ms. The list itself still grows forever (see 5.2).
- **Risk if it went wrong:** wrong stop order or ETA on a Trip card. Visible to Movers. **Low.**

---

## 2) Database indexes

The tables are small in the demo, so most plans use seq scans and that is correct; there is no index to add for Orders, Deliveries or Trips at this size. Two indexes did help in the measurements. Production table sizes are unknown: the owner can run `SELECT relname, n_live_tup FROM pg_stat_user_tables ORDER BY 2 DESC;`.

### 2.1 `CONVERSATION_MESSAGES (conversation_id, id)`

- **Measured:** the `last_messages` query (1.2) goes from 3,195 ms to **13.7 ms** with this index and no code change. Build time: 47 ms for 11,880 rows (2 MB).
- After 1.2 the index matters less. It still serves the 5-second `messages/?after=` poll (`WHERE conversation_id = X AND id > N ORDER BY id LIMIT 100`) and the unread counts as threads get long.
- **Fix:** `models.Index(fields=["conversation", "id"])` on `ConversationMessage` (`shared/models.py:250-252`), created with `AddIndexConcurrently` in a non-atomic migration so message INSERTs are not blocked during the build. The existing single-column FK index then becomes redundant (leave it; drop it later).
- **Risk:**
  - A plain `CREATE INDEX` holds a write lock on the table for the build: seconds at most for a table of a few million rows. Chats stall for that long, and Render's pre-deploy `migrate` runs it.
  - `CONCURRENTLY` avoids the lock but cannot run in a transaction. If it fails, it leaves an INVALID index that must be dropped by hand.
  - Undo with `DROP INDEX`.
  - **Low.**

### 2.2 `NOTIFICATIONS (user_id, created_at DESC, notification_id DESC)`

- **Measured:**
  - `?limit=20` for a user with 3,561 notifications: 1.6 → 0.76 ms. Today the plan is a bitmap scan on `user_id`, then a top-N sort.
  - Build time: 11 ms for 18,101 rows (5.6 MB).
  - Small today, but the table only grows (nothing is deleted).
- The existing `notification_inbox_idx (user_id, read_at, created_at DESC)` still serves `unread-count/` and `?unread=1`. Keep it.
- **Fix:** add the index in `Notification.Meta.indexes` (`shared/models.py:525-530`) with `AddIndexConcurrently`.
- **Risk:**
  - Same lock note as 2.1. NOTIFICATIONS gets an INSERT for every Order event, so build it concurrently.
  - It costs some extra write work per notification.
  - **Low**, and the gain only shows once inboxes are large. Do it after section 1.

No other index is indicated. `ENUMERATED_VALUES` has 28 rows; its `LOWER()` lookups do not need an expression index once 1.1 caches them.

---

## 3) Settings

### 3.1 Persistent database connections (`CONN_MAX_AGE`)

- **Measured:**
  - Opening a connection to local Postgres (`scram-sha-256`) takes **27 ms** (median of 15). The whole `unread-count/` request takes **2.3 ms** on a reused connection and **38.9 ms** when it opens a new one.
  - Production opens a new one on every request: `CONN_MAX_AGE` is unset, so it is 0 (`fth_backend/settings.py:165-181`; `dj_database_url.parse` is called without `conn_max_age`).
  - On Render the database is on another host, so expect at least this cost per request, plus TLS if `DATABASE_URL` is the external URL. Not measured.
- **Fix:**
  ```python
  dj_database_url.parse(
      DATABASE_URL,
      conn_max_age=int(os.environ.get("DB_CONN_MAX_AGE", "60")),
      conn_health_checks=True,
  )
  ```
  Do the same for the local dict (`"CONN_MAX_AGE"`, `"CONN_HEALTH_CHECKS": True`). psycopg2 is installed, so Django's built-in pool (psycopg 3 only) is not an option without changing the driver.
- **Expected gain:** the connection setup (tens of ms) on every request. That is about 9 a minute per open Mover phone, plus every 5-second chat poll. For the cheap polls it is most of their latency.
- **Risk if it went wrong:**
  - Each gunicorn worker (and thread) holds one idle connection, so `workers × threads` must stay under the Render Postgres plan's connection limit (owner: check the plan). With 1 to 3 workers this is trivial.
  - A database restart or failover would break the held connections; `conn_health_checks=True` makes Django reconnect.
  - Long-held connections could keep a lock if code left a transaction open. Django closes them at the end of each request if they are in a bad state.
  - Undo: set `DB_CONN_MAX_AGE=0` in Render, with no deploy of code needed if the env var is read.
  - **Low.**

### 3.2 GZip for API responses

- **Measured:**
  - Nothing compresses JSON today. WhiteNoise compresses only static files, and there is no `GZipMiddleware` (`fth_backend/settings.py:132-142`).
  - Ratios with Django's `compress_string`:

    | Route | Before | After | Ratio | CPU |
    |---|---|---|---|---|
    | `open-deliveries/` | 377 KB | 13 KB | **29×** | 1.3 ms |
    | `v3/listings/` | 181 KB | 8.7 KB | 21× | 0.6 ms |
    | Buyer `v3/orders/` | 259 KB | 16 KB | 16× | 1.1 ms |
    | Farmer `notifications/` | 2.4 MB | 133 KB | 18× | |

  - A Mover phone downloads about 1.1 MB a minute uncompressed, from `open-deliveries/` and `groups/` alone.
- **Fix:** add `django.middleware.gzip.GZipMiddleware` near the top of `MIDDLEWARE`, after `SecurityMiddleware`. Or, safer, a small subclass that compresses only `/api/` JSON responses (see the risk below).
- **Expected gain:**
  - 15 to 30× less mobile data and transfer time on the big polls. That matters on rural mobile networks.
  - Server CPU cost is about 1 ms per 300 KB.
  - The phone only gets it if its HTTP client sends `Accept-Encoding: gzip`. OkHttp, Dart's `HttpClient` and `fetch` do by default. **Mobile developers should confirm** which client they use.
- **Risk if it went wrong:**
  - BREACH (the TLS compression attack) needs a secret and attacker-reflected input in the same compressed response. The HTML portals have CSRF tokens; the API uses Bearer headers and no cookies. Limiting it to `/api/` keeps the web portals as they are.
  - A broken proxy could double-compress; Render's does not, as far as is known.
  - Undo: remove one line.
  - **Low.**
- **Owner:** check whether Render's edge already compresses: `curl -sI -H "Accept-Encoding: gzip" -H "Authorization: Bearer <token>" https://<host>/api/businesses/v3/listings/` and look for `Content-Encoding: gzip`. Not verifiable from here. If it does, this finding is moot.

### 3.3 Checked and fine

- Logging: INFO to stderr, no per-request log lines on the polled routes. Only 4 `logger.info` calls in app code.
- Middleware: standard and lazy; the `/api/logistics/` header middleware is trivial.
- Throttles: only on login, code, register, refresh, upload and SMS routes, not on the polls. The database cache (`fth_cache`) is touched only by those and by road-distance caching.
- Health check: 2 trivial queries.
- DEBUG: on in these measurements (it adds query logging). Production has it off, which makes these numbers slightly pessimistic for Python time. That is the opposite of the network effect noted above.

---

## 4) Caching / conditional GET

- **ETag or `ConditionalGetMiddleware`:** low value here. Django would still build the whole response to hash it, so it saves only bytes, and GZip (3.2) already cuts those by 15 to 30×. The phone would also have to send `If-None-Match`, which needs the mobile developers. Not recommended before sections 1 and 3.
- **Server-side cache of Consolidation Groups and Open Deliveries:**
  - `consolidated_counts()` and `current_groups()` are the same for every Buyer and Mover, and recomputed on every poll (finding 1.5).
  - They could be cached for 15 to 30 s in the database cache.
  - Risk: for up to 30 s a Mover could see a Delivery another Mover just chose. `choose()` locks and refuses, so no double booking, just an error toast.
  - After 1.3 and 1.5 these routes cost about 25 queries and about 80 ms. **Probably not worth the staleness. Revisit only if needed. Medium risk** (stale data is visible).

---

## 5) App-visible changes and new routes (need the mobile developers)

### 5.1 Ask the app to send `?limit=` on `notifications/`

- The Farmer's poll returns all 3,561 notifications (**2.4 MB**, 10 s today), every minute.
- `?limit=20` already exists (`shared/pagination.py`): 33 queries / 36 ms / 43 KB.
- The mobile team's own list of polls shows no `limit`, and `farmers/MOBILE_API_CHANGELOG.md:1645-1651` already tells new app versions to send it.
- The background `unread-count/` poll is already the cheap change detector.
- Optional later: `?after=<notification_id>` for incremental fetch.
- **Risk:** none on the server. The app must page older notifications. **Low**, but it needs an app release.

### 5.2 Orders and Trips lists return the whole history every minute

- What the polls return:
  - Farmer `v3/orders/`: 221 Orders, 380 KB.
  - Buyer `v3/orders/`: 150 Orders, 259 KB.
  - Mover `trips/`: all 47 Trips.
- These only grow, because nothing is deleted.
- Options:
  - the app sends `?limit=` and pages;
  - or a new `?active=1` (or a multi-value `?status=`) for the poll, with history fetched on demand. Today `?status=` takes a single value.
- **Risk:** a new optional parameter breaks nothing. The app has to change to use it. **Low.**

### 5.3 Stop polling the legacy lists

- `farmers/orders/`, `businesses/v2/orders/` and `movers/deliveries/` (v1/v2) returned `[]` for every account here, at 8 to 9 statements plus a connection each, about 3 polls a minute in all.
- **Owner:** check whether production has any v1/v2 Orders (`businesses_orderreservation` / `OrderReservation` rows).
- **Mobile:** drop the polls if there are none.
- **Risk:** an old v1/v2 Order would no longer refresh in the app. **Low.**

### 5.4 Combined Mover refresh

- A Mover phone makes about 9 calls a minute, each paying auth, a connection (until 3.1) and middleware.
- One `GET movers/v3/refresh/` returning `{deliveries, open_deliveries, groups, trips, vehicles, drivers, unread}` would make it 1 call.
- Gain after 1.1 and 3.1: modest. Most of the cost is in the builders, not per request.
- **Risk:** a new route to keep in step with 7 old ones, and an app change. **Medium.** Do it only after sections 1 and 3, if the numbers still call for it.

### 5.5 `open-deliveries/` repeats the Mover's whole vehicle list in every row

- `fits_vehicles` is **1,775 of 2,534 bytes per row** (70%) with 15 Vehicles. It is the same name, plate and capacity for every row.
- It could send vehicle ids only, next to the `vehicles/` list the app already polls.
- GZip (3.2) already removes most of this cost, so **low priority**.
- **Risk:** breaking the app's field. Needs a versioned field or a mobile change. **Medium.**

### 5.6 Buyer feed `v3/listings/`

- 314 Listings, 181 KB (8 KB gzipped), 18 queries, 45 ms. Fine today: the query count is flat.
- With many more Listings, the opt-in `?limit=` exists. **Low.**

---

## 6) Infrastructure (needs the owner: Render settings, cost)

### 6.1 gunicorn workers, threads and timeout

- `render.yaml` starts `gunicorn fth_backend.wsgi:application` with no options. That is **one sync worker** unless `WEB_CONCURRENCY` is set in Render's environment (not visible from here: check the Environment tab, or count the "Booting worker" lines in the deploy log). It also means a 30 s timeout.
- With one sync worker, one 10 s Farmer `v3/orders/` request makes every other phone wait 10 s.
- As data grows past the 30 s timeout, the worker is killed and the phone gets a 502 and retries a minute later. That is a slow self-inflicted outage. Section 1 removes the cause; this is the safety margin.
- **Measured:** one warmed Django process is about **110 MB** (Windows working set; Linux is similar or less). The blueprint notes Render's default plan is 0.5 CPU / 512 MB. The actual plan is not documented.
- **Fix:** for example, `gunicorn fth_backend.wsgi:application --workers 2 --threads 4 --timeout 60`. The `gthread` class is implied by `--threads`. Most request time is database I/O, so threads help. Optionally add `--max-requests 1000 --max-requests-jitter 100`.
- **Risk:**
  - Too many workers on 512 MB means OOM kills, which are very visible.
  - Threads plus `CONN_MAX_AGE` means one connection per thread; check the Postgres connection limit.
  - Undo: edit the start command.
  - **Medium**, because it is set by hand in Render and can't be tested locally (gunicorn does not run on Windows).

### 6.2 Plan upgrade

Not needed for what was measured: the problems are query counts, not CPU. Revisit only after sections 1 and 3, using Render's CPU and memory graphs.

---

## Suggested order

1. 1.1 enum memo
2. 1.2 last-message query
3. 1.3 business addresses
4. 1.7 trips
5. 3.1 `CONN_MAX_AGE`
6. 3.2 GZip on `/api/`
7. 1.4 Farmer pooling
8. 1.5 Buyer orders
9. 1.6 conversation rows
10. 2.1 and 2.2 indexes (concurrently)
11. 6.1 gunicorn (owner)
12. Section 5 with the mobile developers

**Estimated effect for the big demo accounts.** The first column is measured; the after-fix numbers are measured where a what-if exists and estimated otherwise.

| | Today | After 1.1 + 1.2 + 1.3 (what-if) | After all of section 1 (estimate) |
|---|---|---|---|
| Farmer, per minute | about 23 s | about 4 s | under 0.5 s |
| Buyer, per minute | about 3.7 s | about 0.8 s | under 0.3 s |
| Mover, per minute | about 2 s | about 0.5 s | under 0.3 s |

## Who is needed

- **Owner (Render dashboard):**
  - `WEB_CONCURRENCY` and the gunicorn start command (6.1)
  - instance plan and memory (6.1, 6.2)
  - Postgres plan connection limit (3.1, 6.1)
  - whether the edge already gzips (3.2)
  - production table sizes (section 2)
  - whether any v1/v2 Orders exist (5.3)
  - whether `ENUMERATED_VALUES` has the legacy `order_id` column (1.1)
- **Mobile developers:**
  - send `?limit=` on `notifications/` and the Orders lists (5.1, 5.2)
  - confirm the HTTP client sends `Accept-Encoding: gzip` (3.2)
  - drop the legacy polls (5.3)
  - any combined refresh or `fits_vehicles` change (5.4, 5.5)
- **Neither:** sections 1 and 2 and 3.1/3.2 are backend-only changes.

## Not measured (be careful with these numbers)

- Production data volumes, Render's database round-trip time, TLS to the database, and real concurrency under gunicorn. Local timings exclude network latency, so production will be slower per query and per connection.
- Real notification payloads: the demo inboxes were bulk inserted with synthetic `order_id`s. Real ones embed more Orders, so they would be heavier.
- Gains for 1.4 to 1.7 are estimates from the cause, not measured after a change. 1.1 to 1.3 come from in-memory what-ifs.
- Whether the app sends `?limit=` or `Accept-Encoding` today. This survey used the mobile team's own list of polls.
