# Changelog

All notable changes to the Farm to Home backend. Newest first.
[ARCHITECTURE.md](ARCHITECTURE.md) describes the current state; this file
records how the system got there.

**Last commit documented:** `fbaf298` (2026-12-08).

## How to add an entry

Add an entry in the same piece of work as the change. Use this layout:

```
## YYYY-MM-DD — <short title>  (`<commit>` or "Unreleased")
**What:** behaviour, endpoints, models changed
**Why:** reason or problem fixed
**Migrations:** app.NNNN_name (or "none")
**API impact:** new/changed/removed endpoints; mobile-app action needed?
**Config/ops:** new env vars, commands, deploy steps
**Files:** main files touched
```

Then update the matching sections of ARCHITECTURE.md, including §20 "Known gaps
and risks".

---

## Unreleased

### 2026-12-24 — Order list answers test: the detail pages on the same clock (tests only)
**What:** `businesses/test_order_list_answers.py`
`test_each_listed_order_is_its_own_page` asked the lists on its fake clock
(10 AM Manila) but each Order's own page on the real clock, so from 11 AM
Manila on 2026-12-24 a Payment's 1-hour "in progress" window had ended
between the two answers and 5 subtests failed. The detail pages now use the
same clock.
**Why:** found by the business-blocks build; a test bug, not a product one.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** businesses/test_order_list_answers.py

### 2026-12-24 — A Block stops new business between a Mover and a Farmer or Buyer (business blocks ticket 02)  (Unreleased)
**What:** while a Mover's Manager and an Order's Farmer or Buyer block each
other, either way, that Mover no longer sees the Open Delivery
(`GET open-deliveries/`, before filters), can't choose it (`choose/`: the
same 404 "This is not an Open Delivery."; `groups/choose/`: the same 409
naming it as no longer open), gets Consolidation Groups formed from only
what they may choose (`groups/`), and is told only of the Ready Loads those
groups make (`load.ready`). In v1/v2, `delivery-companies/` leaves out Movers
blocked with the Buyer, and naming one blocked with the Buyer or the
Listing's Farmer answers 400 "Company is not available.". New
`open_deliveries_for(mover)` beside the unchanged `open_deliveries()`;
`consolidation_groups.groups_of()`; `ready_loads.audiences()`;
`commerce.available_companies()`; `shared.blocks.blocks_involving()`;
`order_policy.NOT_AN_OPEN_DELIVERY`. Deliveries already chosen, Trips and
releases carry on; a released Delivery is filtered again.
**Why:** owner, 2026-12-24: "If a mover gets blocked by a farmer or a buyer.
It should prevent that mover from doing any business with either."
(`.scratch/business-blocks/`).
**Migrations:** none
**API impact:** no new route, field or code; hidden things answer exactly as
missing ones. Mobile app: nothing to change. Groups list: 7 queries before
and after, with 6 or 30 Open Deliveries, with or without a block;
`announce_ready_loads`: 16 queries against 15 (one read of the blocks), flat
in rows.
**Config/ops:** none
**Files:** `movers/open_deliveries.py`, `movers/consolidation_groups.py`,
`movers/ready_loads.py`, `businesses/commerce.py`,
`businesses/order_policy.py`, `shared/blocks.py`,
`movers/test_business_blocks.py`, API_GUIDE.md, ARCHITECTURE.md §11, §20
(item 47), MOBILE_API_CHANGELOG.md.

### 2026-12-24 — A Block hides a Farmer's Listings from the Buyer (business blocks ticket 01)  (Unreleased)
**What:** a live block either way between a Buyer and a Farmer (set from
chat) now stops new business between them, answered as if the Farmer's
Listings weren't there: left out of `GET listings/` and `v3/listings/` (and
its `count`), the same 404 on `v3/listings/<id>/quote/` and on
`GET farmers/<id>/` ("Farmer not found."), and the same 400 "Listing is not
available." on `orders/`, `v2/orders/`, `v3/orders/` and each item of
`v3/orders/batch/`. New `shared/blocks.py`: `without_blocked()` (a
`NOT EXISTS` filter on `MESSAGE_BLOCKS`, no query per row), `block_pairs()`
and `live_blocks_with()`; chat's `block_pairs` uses it with the same query.
`available_listings()` and `orderable_listings()` take an optional `buyer`.
Orders already made carry on; unblocking shows everything again on the next
request (both must unblock if both blocked).
**Why:** owner, 2026-12-24: "when blocking a user you would not be able to
see their listings in the application" (`.scratch/business-blocks/`).
**Migrations:** none
**API impact:** no new route, field or code; hidden things answer exactly as
missing ones. Mobile app: nothing to change (MOBILE_API_CHANGELOG "A block
stops new business").
**Config/ops:** none
**Files:** `shared/blocks.py`, `shared/conversations.py`,
`businesses/commerce.py`, `businesses/order_flow.py`,
`businesses/orders_v3.py`, `businesses/farmer_profile.py`,
`businesses/test_business_blocks.py`, API_GUIDE.md, ARCHITECTURE.md §10, §12,
MOBILE_API_CHANGELOG.md.

### 2026-12-24 — Mobile changelog: what the 2026-12-24 push changed for the apps (docs only)
**What:** `farmers/MOBILE_API_CHANGELOG.md`: the summary for the mobile
developers moved to the top and gained what was added on 2026-12-24 (backend
`fd5acce`) and what we ask of the app (`?limit=` on `notifications/`, paging
the long lists, letting the HTTP library ask for gzip, and whether the Mover
app still plans Trips with v1 `POST /api/movers/trips/`, architecture
ticket 09). New entries: "Faster answers, the same bytes" (performance
01-07, 11, 12) and "SMS: ON, ORDERS pages and a clearer STOCK reply"
(architecture 08, 10, 12, until now only in API_GUIDE.md). "Every delete is
a soft delete" gains a deleted Account's code no longer verifying and the
history kept on unblock and on leaving a Trip (soft deletes 02).
API_GUIDE.md: Farmer `verify-code/` says a deleted Account never matches.
**Why:** Owner, 2026-12-24: add to the mobile developers' guide what the
push changed.
**Migrations:** none
**API impact:** none (documents existing behaviour)
**Config/ops:** none
**Files:** farmers/MOBILE_API_CHANGELOG.md, API_GUIDE.md

### 2026-12-24 — The conversation list without per-row queries (performance ticket 12)
**What:** `shared/conversations.page_data` fetches each page's Mock Buyers
(`mock_buyer_ids`, by `buyer_id IN`), live blocks in either direction
(`block_pairs`) and unread counts (`unread_counts`, one grouped query over
each conversation's range after its read pointer) once for the page,
instead of four statements per row. `conversation_data` is now
`page_data` for one conversation; `block_state` takes the page's blocks,
or runs its own single query when given none, as every send, upload slot
and Mock Buyer reply does. Same answers byte for byte, paged and unpaged;
`MESSAGE_BLOCKS` still means "blocked now", so an ended block never counts.
A big account's list: 127 → 6 statements, 67 → 14 ms; 300 conversations:
1,203 → 6, 594 → 58 ms.
**Why:** owner, 2026-12-24: make the backend faster, least risky first
(`.scratch/performance/`, survey 1.6).
**Migrations:** none
**API impact:** none.
**Config/ops:** none
**Files:** `shared/conversations.py`; test `shared/test_conversation_rows.py`.

### 2026-12-24 — Three findings of the API guide audit
**What:**
- `PATCH /api/farmers/listings/<id>/pricing/` and `.../calendar/` now check
  the Listing and the body before Ratings Due (`farmers/marketplace.py`), as
  every other New Commitment does since architecture ticket 02. While due, a
  malformed body now gets its `400` and a missing Listing its `404` instead of
  `403 ratings_pending`; a valid change still gets the `403`.
- A Buyer's or Mover's legacy Verification Code (an Account with no Code
  Requests) no longer verifies a deleted Account (`shared/code_workflows.py`),
  as the normal path already refused (soft deletes 01).
- `shared/test_no_hard_deletes.py` now says what its allowed erase in
  `shared/account_documents.py` covers: also the replaced documents' files on
  a reapply. Whether to keep them is left to the owner (Data Privacy Act).
**Tests:** `businesses/test_new_commitments.py` (a malformed change and a
missing Listing while due), `shared/test_account_rules.py` (a deleted legacy
Account), each run red first.

### 2026-12-24 — API_GUIDE.md checked against the code again (docs only)
**What:** Every route under `/api/` was listed from Django's URL resolver
(with each view's methods, authentication and permission) and compared with
API_GUIDE.md. Every route is documented, with the right method and role;
none is documented that is gone. The entries changed since the last check
(3be6d31) were read against their views and tests, and these places fixed:
- **Conventions:** a new "Compressed answers (gzip)" section (performance
  ticket 08: when an answer is gzipped, `Vary`, the session-cookie and HTML
  exceptions, `API_GZIP=off`); the rate-limit table now says which routes
  count `login_account` and `code_account`, and lists the Farmer V2 scopes.
- **Ratings Due:** `POST listings/` and `PATCH listings/{id}/` list
  `403 ratings_pending`; `PATCH listings/{id}/pricing/` and
  `PATCH listings/{id}/calendar/` list it too and say they ask it before
  reading the body or finding the Listing (the "after field validation" rule
  does not hold there).
- **Farmer orders:** `arrived/` checks the Order's status before the photo
  token; the Preorder 80% cap counts Preorders Accepted or further on, not
  only Accepted ones (also in the v3 intro).
- **Staff administration:** `issue-code/` "not eligible" also covers a
  deleted Account; `verify/` and `document-requests/` answer `404` for a
  deleted Account; `mark-mailed/`'s `404` body.
- **Buyer and Mover:** `v2/reapply/` keeps the replaced documents' rows but
  removes their files from storage, and its `409` rule is stated as the code
  has it; the `listings/` feed leaves out deleted Listings and deleted growth
  photos; `v2/register/` can answer "Document storage is unavailable. Try
  again."; `verify-code/` refuses deleted and verified Accounts and sends
  `map_pin.missing`; a v3 Order's `fulfilment` changes on the switch to Buyer
  Pickup; `payment_overdue_at` is cleared when Staff settle a problem above
  0; the lapse note after a switch to Buyer Pickup.
**Why:** many tickets changed routes in the last days, each updating the
guide for its own change; nobody had checked the whole guide since
2026-12-20.
**Migrations:** none.
**API impact:** none (docs only).
**Config/ops:** none.
**Files:** API_GUIDE.md, docs/CHANGELOG.md.

### 2026-12-24 — SMS `ON`, an honest `STOCK` reply, `ORDERS` pages (architecture ticket 12)
**What:** Three SMS follow-ups from architecture tickets 08 and 10.
`ON <listing>` puts a Listing the Farmer took off sale back on sale:
`confirm.on` ("FTH: Put Listing 12 Tomato back on sale? Buyers can order
it then. Reply YES 4821 within 10 min to confirm. Not you? Ignore this."),
then `done.on` ("FTH: Listing 12 Tomato is on sale again: 80kg at
P45.00/kg."); `reply.on_already` with no code for one already on sale;
`usage.on` for `HELP ON` and a wrong `ON`. It runs `listings.change` with
`PUT_ON_SALE`, the same `ListingChange(is_active=True)` as the app's
`PATCH listings/<id>/` `{"is_active": true}`, so it waits while Ratings Due
(`rating.first`, before the code and at `YES`), needs the Farm's map pin
(`reply.farm_no_pin`), and a deleted Listing never comes back
(`reply.listing_unknown`). `done.off` and `reply.off_already` now say
"To sell it again, send ON 12 or put it on sale in the app." (was "… in
the app or send LIST for a new Listing."). `STOCK` on a Listing that is
off sale saves the stock and replies `done.stock_hidden` ("FTH: Stock
saved: Listing 12 Tomato has 80kg. It is still off sale; to sell it, send
ON 12.") instead of "now has 80kg for sale"; `PRICE`'s reply never said
"for sale" and is unchanged. `ORDERS <page>` shows page 2, 3… in the same
order with as many a Text as page 1; every page but the last ends "More:
ORDERS <n+1>" (was "More in the app."); new `orders.page_more`,
`orders.page_last`, `orders.page_none` ("FTH: No page 4: your Orders end
on page 3. Send ORDERS for the newest."). `ORDERS` with anything but a
page number now gets the `ORDERS` help (extra words were ignored before).
`reply.help` lists `ON` after `OFF` (156 characters); `usage.orders` adds
"ORDERS 2 for more.". GLOSSARY: New Commitment and Ratings Due name
putting a Listing back on sale and `ON`.
**Why:** An SMS-only Farmer could take a Listing down by text but not put
it back, was told a hidden Listing's stock was "for sale", and was sent to
the app for Orders that didn't fit one Text (ARCHITECTURE §20 item 43,
architecture spec follow-ups).
**Migrations:** none.
**API impact:** none (SMS only; the app's `PATCH listings/<id>/` is
unchanged).
**Config/ops:** none.
**Files:** farmers/sms_commands.py, shared/sms_parser.py,
shared/sms_catalogue.py, farmers/sms_ratings.py (docstring),
farmers/test_sms_put_back.py (new), farmers/test_sms_orders.py,
farmers/test_sms_take_down.py, shared/test_sms_parser.py,
shared/test_sms_catalogue.py; API_GUIDE.md, docs/ARCHITECTURE.md (§9, §12,
§20 item 43), dashboard/ADMIN_GUIDE.md, GLOSSARY.md, docs/adr/0008.

### 2026-12-24 — Mover `trips/` without per-Trip queries (performance ticket 11)
**What:** `GET /api/movers/trips/` loads its Trips through the new
`movers.operations.with_trip_data`: whether each Trip has Deliveries is an
`Exists` annotation, and every listed Trip's manifests (with each Order's
terms, in drop-off order) come in one prefetch. `trip_data` uses them when
present and asks the database itself otherwise, so the planning,
reordering and status answers are unchanged. The manifest order lives in
one place, `stop_manifests`. New `movers/test_trip_list_answers.py`: on v1
Trips Planned (with the Mover's ETA), In transit and Completed, an old Trip
with no Driver and no stops, v3 Trips with suggested and Mover's stop
orders in every state, a released Delivery, a removed Trip and the rival
Mover's Trip, each listed Trip answers exactly as it does alone; with
`FTH_TRIPS_SNAPSHOT=<file>` every answer met (lists, pages and the routes
that built them) is written once and compared after; and the query count
doesn't grow with the Trips.
**Why:** The performance survey (§1.7): 2 queries per Trip, for every Trip
the Mover ever had (nothing is deleted). Measured in the test database
through the test client, 39 Trips: 81 → 4 queries, median 73 → 10 ms;
`?limit=20`: 40 → 11 ms; 13 Trips: 29 → 4 queries. The before and after
snapshots are identical.
**Migrations:** none.
**API impact:** none; the answers are byte for byte the same.
**Config/ops:** none.
**Files:** movers/operations.py, movers/test_trip_list_answers.py;
docs/ARCHITECTURE.md (Trips).

### 2026-12-24 — Unblocking and leaving a Trip keep their history; deleted Accounts leave every Staff list (soft deletes ticket 02)
**What:** Unblocking (`DELETE conversations/<id>/block/`) copies the
person's `MESSAGE_BLOCKS` row to the new `MESSAGE_BLOCK_HISTORY`
(`MessageBlockHistory`: blocker, blocked, `blocked_at`, `unblocked_at`) in
the same transaction before removing it. A Delivery leaving its Trip
(`movers/trips.py` `leave_trip`, on every release) copies its
`TRIP_MANIFESTS` row to the new `TRIP_MANIFEST_HISTORY`
(`TripManifestHistory`: the row's id, Trip, Order, drop-off and pickup
places and minutes, `added_at`, `left_at`, and `why`: `given_back`,
`no_show` or `order_ended`), likewise. `TRIP_MANIFESTS` gets `added_at`,
set when a Trip is planned. The live tables still mean "blocked now" and
"on the Trip now": no query that reads them changed, and blocking again or
putting a Delivery on a new Trip after it left works as before. Staff
lists and counts: the Buyers and Movers lists, their searches and chips,
and the Reports cards (Buyers, Movers, Vehicles) now leave out deleted
Accounts and removed Businesses, as the Farmers ones already did
(`dashboard/services.py` `buyer_businesses()`, `mover_companies()`); a
Business or Mover with no Account on record stays.
**Why:** The owner's rule (2026-12-24): nothing a person gave us is erased.
Soft deletes ticket 01 found these two removals and the Staff counts that
could still include a deleted Account.
**Migrations:** api.0034_message_block_history (new table),
logistics.0020_trip_manifest_history (new table, one nullable column on
`TRIP_MANIFESTS`; nothing existing changes).
**API impact:** none: every status and body is as before.
**Config/ops:** none.
**Files:** shared/conversations.py, shared/models.py, movers/trips.py,
movers/models.py, movers/deliveries.py, movers/releases.py,
dashboard/services.py, dashboard/views.py; tests
shared/test_message_block_history.py, movers/test_trip_history.py,
dashboard/test_deleted_accounts_staff.py, dashboard/tests.py (a mock now
patches `buyer_businesses`), shared/test_no_hard_deletes.py (the two
entries say "live link only; history kept in ..."); docs/ARCHITECTURE.md
(§6, §9, §11, §12, §13, §17, §20 item 46).

### 2026-12-24 — API answers gzipped for clients that ask (performance ticket 08)
**What:** New `shared.middleware.ApiGZipMiddleware`, second in
`MIDDLEWARE`: a JSON answer under `/api/` of at least 1 KB, whole (not
streamed or a file) and not already encoded is gzipped when the request
sends `Accept-Encoding: gzip` (q > 0) and no session cookie, with
`Content-Encoding: gzip`, the new `Content-Length`, a weakened strong
`ETag`, and `Vary: Accept-Encoding` on every answer it could have
compressed. Never HTML (CSRF tokens, BREACH), never pages outside `/api/`,
never the session-authenticated Staff routes under `/api/farmers/admin/`.
New setting `API_GZIP` (default on). New `shared/test_api_gzip.py`: the
same bytes after decompression through the whole stack, the headers, no
gzip without the header (or with `q=0`), HTML, streamed, file, small,
already-encoded and session-cookie answers untouched, portal and Staff
pages untouched, the Xendit webhook and SMS inbound answering as before.
**Why:** The performance survey (§3.2): answers were 16–29× bigger than
needed on mobile networks. Measured on the demo database through the WSGI
handler: Farmer `notifications/` (3,561 items) 543,780 → 22,368 bytes
(24×), 57.5 → 57.7 ms (no measurable cost); `v3/orders/` 1,554 → 723
bytes; under 1 KB (`unread-count/`) unchanged.
**Migrations:** none.
**API impact:** none without `Accept-Encoding: gzip`; with it, smaller
answers that HTTP clients decompress themselves. An app that sets
`Accept-Encoding` by hand must decompress (farmers/MOBILE_API_CHANGELOG.md,
"Smaller answers when the app asks for gzip").
**Config/ops:** optional `API_GZIP` (`off` turns it off without a code
change). The survey's check of whether Render's edge compresses is no
longer needed.
**Files:** shared/middleware.py, fth_backend/settings.py,
shared/test_api_gzip.py; docs/ARCHITECTURE.md (§3),
farmers/MOBILE_API_CHANGELOG.md.

### 2026-12-24 — Database connections kept open between requests (performance ticket 07)
**What:** `CONN_MAX_AGE` comes from the new `DB_CONN_MAX_AGE` (default 60
seconds) and `CONN_HEALTH_CHECKS` is on, for `DATABASE_URL` and the local
`POSTGRES_*` settings alike. A worker reuses its connection for the next
request instead of opening one each time; a connection the database dropped
is replaced at the start of the next request. A value that is not a whole
number of seconds stops startup. New `shared/test_database_connections.py`
runs each setting in a fresh process and serves three requests through
Django's WSGI handler against the test database: the same PostgreSQL
backend serves all three with the default, none is held with `0`, and the
answers are identical.
**Why:** The performance survey (§3.1): every request opened a new
connection. Measured through the WSGI handler on a local demo database
(median of 35): `GET /` 28.7 → 0.4 ms, Farmer `notifications/unread-count/`
39.1 → 2.5 ms. On Render the database is on another host, so the saving per
request is larger.
**Migrations:** none.
**API impact:** none.
**Config/ops:** new optional `DB_CONN_MAX_AGE` (`0` undoes this without a
deploy of code). Connections held: workers × threads, twice during a
deploy, plus the cron jobs; keep it under the PostgreSQL plan's limit
(ARCHITECTURE §3 "Database connections"). The gunicorn start command is
unchanged (ticket 09).
**Files:** fth_backend/settings.py, render.yaml (comment),
shared/test_database_connections.py; docs/ARCHITECTURE.md (§3).

### 2026-12-24 — Two indexes for the chat and inbox polls, built without blocking writes (performance ticket 06)
**What:** `conversation_thread_idx` on `CONVERSATION_MESSAGES
(conversation_id, id)` and `notification_newest_idx` on `NOTIFICATIONS
(user_id, created_at DESC, notification_id DESC)`, declared on the models'
`Meta.indexes` and built with `AddIndexConcurrently` in a non-atomic
migration, so messages and notifications keep being written while they
build. Answers are unchanged (new `shared/test_indexes.py` checks the
answers, both indexes' columns and validity, and that a thread's latest
message and an inbox page plan through them).
**Why:** The performance survey (`.scratch/performance/survey.md` §2):
`notifications/?limit=20` sorted the whole inbox for every page, and the
conversation list's latest-message query walked the primary key.
Measured on a demo database with 11,840 messages and 9,764 notifications
(3,561 for one Farmer): `?limit=20` 1.10 → 0.02 ms, `?limit=20&offset=1000`
1.21 → 0.22 ms; the build took under 2 s for the whole `migrate`.
**Migrations:** api.0033_performance_indexes (`atomic = False`; two
`CREATE INDEX CONCURRENTLY`; reverse drops them concurrently).
**API impact:** none.
**Config/ops:** none. If a build fails halfway, drop the INVALID index
(`DROP INDEX CONCURRENTLY IF EXISTS <name>;`) and deploy again
(ARCHITECTURE §17).
**Files:** shared/models.py, shared/migrations/0033_performance_indexes.py,
shared/test_indexes.py; docs/ARCHITECTURE.md (§12, §17).

### 2026-12-24 — Shipping Orders' Business addresses loaded with them (performance tickets 03 + 04)
**What:** `movers/consolidation_groups.shipping_terms()` now loads its
Buyers' Business addresses in the same request through ticket 03's
`with_business_addresses`, so the Farmer's `v3/orders/` and
`notifications/` no longer look one up per shipping Order. The query-count
test in `businesses/test_order_list_answers.py` now counts every query
(it left the address lookups out while ticket 03 was on its own branch);
it went red (49 vs 23 queries on the Farmer side after two more rounds of
Orders) and is green with the change. The same test's lookup of a
notification whose `order_id` is `true` no longer takes it for Order 1, which
failed on a fresh test database.
**Why:** joins tickets 03 and 04, which were built side by side.
**Answers:** unchanged.

### 2026-12-24 — Buyer v3/orders without per-Order lookups (performance ticket 05)
**What:** The Buyer's `v3/orders/` and `notifications/` look up, once per
page: the live Payments (`payments.service.live_payments`, the same
pending-or-succeeded, newest-first rule as `live_payment`, now
`live_payments_where`), the Movers and their Ratings (`order_flow.Carriers`,
from ticket 04), and what `consolidated_with` reads
(`movers/consolidation_groups.Consolidated`: the active Deliveries, one
query for the sizes of their chosen groups, and `consolidated_counts()` only
when an Order on the page is still an Open Delivery). The Available Actions
come from the same `facts_by_order` Facts as before. The query test of
`businesses/test_order_list_answers.py` now covers the Buyer's routes too
(red before: 46 → 110 queries after two more rounds of Orders), and the
recorded answers are identical.
Measured on the test fixture with 72 Buyer Orders: 342 queries / 382 ms →
89 / 137 ms (72 of the 89 are the Open Deliveries' Business addresses,
ticket 03); a Buyer with no open Order, 24 Orders: 206 / 258 ms → 17 / 19 ms.
**Why:** Owner, 2026-12-24: make the backend faster, least risky first
(survey 1.5).
**Migrations:** none
**API impact:** none; every answer is the same.
**Config/ops:** none
**Files:** businesses/orders_v3.py, movers/consolidation_groups.py,
payments/service.py, businesses/test_order_list_answers.py

### 2026-12-24 — Farmer v3/orders: shared-pickup candidates built once per request (performance ticket 04)
**What:** The Farmer's `v3/orders/` and `notifications/` (whose `order` is
the same projection) no longer re-run the shipping-Orders query and rebuild
every Candidate for each Order. `movers/consolidation_groups.ShippingOrders`
loads `shipping_terms()` once for the Pickup Dates within reach of the
page's Orders, builds each Candidate at most once and filters in memory
(same ±2 days, the Order itself and its own Farm left out); the rule stays
`movers.consolidation.pooling_partners`. `pooling_for(terms, shipping=None)`
and `pooling_matches(terms)` use it for one Order. The `mover` on each
Order (and its Rating) comes from `order_flow.Carriers(page)`, one query
for the page's active Deliveries and one `summaries()` for their Movers.
New safety net `businesses/test_order_list_answers.py`: on a rich fixture
(three Farmers, four Buyers, every Order state, pooling and Consolidation
Groups, Payments in each state), each listed Order equals its own page and
each notification's `order` its list row, and the query count does not grow
with the Orders; `FTH_ANSWERS_SNAPSHOT=<file>` records every answer and
compares it byte for byte (checked before and after this change). The
Order-state builders of `test_order_fixtures.py` moved into
`OrderStatesMixin` to share them.
Measured on the test fixture with 80 Farmer Orders (Windows, local
Postgres): 2,454 queries / 3.6 s → 121 queries / 184 ms; 104 of the 121 are
Business address lookups that ticket 03 looks up once.
**Why:** Owner, 2026-12-24: make the backend faster, least risky first.
The cost grew with own Orders × all shipping Orders (survey 1.4).
**Migrations:** none
**API impact:** none; every answer is the same.
**Config/ops:** none
**Files:** movers/consolidation_groups.py, farmers/orders_v3.py,
businesses/order_flow.py, businesses/test_order_list_answers.py,
businesses/test_order_fixtures.py

### 2026-12-24 — Business addresses looked up once per list (performance ticket 03)
**What:** `businesses/delivery_fees.with_business_addresses(queryset)`
loads the Businesses of every row's Buyer in one prefetch;
`business_address(buyer)` reads it when present and otherwise asks as
before (same signature, same answer: the first non-deleted Business with
an address). `movers/open_deliveries.open_deliveries()` and
`deliveries_of()` use it, which reaches `open-deliveries/` (162 rows:
170 → 7 queries, 199 → 64 ms), `open-deliveries/groups/` (346 → 7),
`v3/deliveries/` (254 → 5), the Mover's `notifications/` (463 → 6) and the
Buyer's `consolidated_with` counts (Buyer `notifications/?limit=20`
193 → 30). Every answer is unchanged (94 polled routes compared byte for
byte on a seeded demo database).
**Why:** owner, 2026-12-24: make the backend faster, least risky first
(`.scratch/performance/`).
**Migrations:** none
**API impact:** none.
**Config/ops:** none
**Files:** `businesses/delivery_fees.py`, `movers/open_deliveries.py`; test
`movers/test_business_addresses.py`.

### 2026-12-24 — The conversation list's latest messages in one cheap query (performance ticket 02)
**What:** `shared/conversations.last_messages` finds each conversation's
latest message id with one grouped `MAX(id)` subquery over the page,
instead of a correlated subquery that walked every message of every
thread. Same rows (an unsent message still counts as the latest), same
answers byte for byte on every route. The query takes about 2 ms for a
big account's 28 conversations (3.2 s in the survey).
**Why:** owner, 2026-12-24: make the backend faster, least risky first
(`.scratch/performance/`).
**Migrations:** none
**API impact:** none.
**Config/ops:** none
**Files:** `shared/conversations.py`; test `shared/test_conversation_latest.py`.

### 2026-12-24 — Enumerated values remembered per process (performance ticket 01)
**What:** `shared/registration.resolve_enum_order_id` remembers the values
it has found, per process, and finds the ordering column (`order_id` where
the legacy column exists, else `ordering`) once instead of trying
`order_id`, failing and rolling back on every lookup. Values not found are
looked up each time. `clear_enum_cache()` forgets them; it runs when an
`EnumeratedValue` is saved or deleted through Django and after migrating.
Every answer is unchanged (94 polled routes compared byte for byte on a
seeded demo database). The lookup ran on every authenticated request (6
round trips and a Postgres ERROR line each) and 170 times per conversation
list: Farmer `conversations/` 437 → 97 statements, every other
authenticated route 2 fewer.
**Why:** owner, 2026-12-24: make the backend faster, least risky first
(`.scratch/performance/`).
**Migrations:** none
**API impact:** none.
**Config/ops:** an enumerated value changed straight in the database (not
through Django) is seen after the next deploy or restart.
**Files:** `shared/registration.py`; tests `shared/test_enum_lookup.py`,
`shared/test_conversation_world.py`.

### 2026-12-24 — Every delete of user data is a soft delete (soft deletes ticket 01)
**What:** The owner's rule: nothing a person gave us is erased. Staff
"Delete Farmer" (`dashboard_user_delete`) now sets `USERS.deleted_at` and
keeps every row instead of erasing the Account; the Staff audit entry is
unchanged and the box says "Marks the Account deleted … Nothing is
erased". A deleted Farmer can't sign in, leaves the Staff Farmers list and
count (`farmer_users()`), their page and the delete route answer 404, no
code is issued for their Code Requests (`refuses_deleted_accounts` for
every kind), and their Listings leave both Buyer feeds, so a proposal on one
answers 400 "Listing is not available." (`available_listings`,
`orderable_listings`). A Listing expense line (`DELETE
listings/<id>/expenses/<id>/`) and a crop growth photo (`DELETE
v2/crops/<id>/stage-photos/<id>/`) get `deleted_at` and are kept, the photo's
file too; they leave the lists, the `pricing/` and `EXP` totals, the
10-per-stage limit, the Buyer feeds and the Staff Farmer page and photo
link (`not_deleted()` on both managers). Replacing or removing a Crop's or a
Farm's main photo keeps the old file and records it in the new
`PAST_PHOTOS` (`PastPhoto`: owner, Farm or Crop, key, replaced/removed,
`ended_at`). New guard `shared/test_no_hard_deletes.py`: every `.delete(` and
`delete_object(` left in code is listed with why, so a new one fails a test.
**Why:** The owner, 2026-12-24: "we never delete anything. Everything is
just a soft delete and we use the data they provide us to give them
statistics and information on how to do their job better."
**Migrations:** farmers.0028_soft_deletes (two nullable `deleted_at`
columns, the new `PAST_PHOTOS` table; nothing existing changes).
**API impact:** none for the apps: every status, body and message is as
before (farmers/MOBILE_API_CHANGELOG.md, "Every delete is a soft delete").
Buyers no longer see a Farmer Staff deleted.
**Config/ops:** none. Left as they were: `purge_rejected_documents`, the
Staff settings tables, tokens, push devices, unblocking, a Trip's manifest
and the seed, demo and mock-Buyer tools (ARCHITECTURE §20 item 46).
**Files:** dashboard/farmer_views.py, dashboard/services.py,
dashboard/views.py, dashboard/templates/dashboard/farmer_detail.html,
farmers/models.py, farmers/photos_v2.py, farmers/marketplace.py,
farmers/sms_commands.py, businesses/commerce.py, businesses/order_flow.py,
shared/code_requests.py; tests farmers/test_soft_deletes.py, farmers/tests.py,
dashboard/test_soft_delete_farmer.py, shared/test_no_hard_deletes.py;
docs API_GUIDE.md, dashboard/ADMIN_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md,
docs/ARCHITECTURE.md (§6, §9, §13, §17, §20 item 46).

### 2026-12-23 — A Farmer's profile for Buyers; codes beside the words the app matches (mobile-app-asks tickets 03, 04)
**What:** Ticket 03: new `GET /api/businesses/farmers/<farmer_id>/`
(`businesses/farmer_profile.py`, `FarmerProfileView`) for a signed-in
Buyer, by the feed's `farmer_id`: `farmer_id`, `name` (the Farmer's Party
name, short form: first and last name, else their first Farm's name),
`verified` (always true), `farms` (name, barangay, town, province only),
`farmer_rating` (the feed's summary) and `listings` (the Farmer's
orderable Listings, each exactly the `v3/listings/` item). 404 "Farmer not
found." unless the id is an active, Verified Farmer's (`active_user`).
Never a phone, email, street, house number, map pin or GPS value. Ticket
04: a string `code` beside eight phrases the mobile app matches, words
and statuses unchanged: `verification_required` and `wrong_role_login`
(Farmer login), `cannot_log_in_here` (Buyer and Mover Manager login),
`map_pin_missing`, `map_pin_invalid`, `no_road_route`,
`road_distance_unavailable` (the Delivery Fee refusals of the quote,
`v3/orders/` and each batch item) and `request_key_reused` (`v3/orders/`,
each batch item, `v2/orders/`). `RoutingError` and `DeliveryFeeError`
carry a `code`; `OrderFlowError` gained an optional `code`, which
`flow_error_body` puts beside the field's list or `detail`. The words are
module constants (`farmers/views.py`, `shared/account_api.py`,
`shared/routing.py`, `businesses/order_core.py`), and a guard test fails if
any phrase is reworded. The Farmer portal's `flatten` and the Buyer
selection's per-item `said` now leave a string `code` out, as the Buyer
portal's `flatten` already did. A top entry in the mobile changelog sums up
what changed since build v27's snapshot (`a2da918`).
**Why:** the mobile team's guide (2026-12-23): the app builds the Farmer's
page from the feed because the profile route did not exist, and it decides
what to do by finding words in error messages, so rewording any of them
would silently change the app.
**Migrations:** none.
**API impact:** add-only. A new route; a `code` added to the eight answers.
The batch test that compared a reused key's item body exactly now expects
the `code` too. Mobile apps: read `code` instead of the words (see
farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** none.
**Files:** businesses/farmer_profile.py (new), businesses/api_urls.py,
businesses/order_core.py, businesses/order_flow.py, businesses/orders_v3.py,
businesses/commerce.py, businesses/delivery_fees.py, shared/routing.py,
shared/account_api.py, farmers/views.py, farmers/static/farmers/portal.js,
businesses/static/businesses/dashboard.js,
businesses/test_farmer_profile.py (new),
businesses/test_word_matched_codes.py (new), businesses/test_orders_batch.py,
businesses/test_buyer_basket.js, farmers/test_portal_refresh.js;
API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md (§4, §5,
§6, §10, §20 item 44).

### 2026-12-23 — Delete a Listing; the Listings list carries each calendar (mobile-app asks tickets 01, 02)
**What:** `DELETE /api/farmers/listings/<id>/` answers `204` and soft-deletes one
of the Farmer's Listings (nothing is erased), through the Listing module's new
`delete` (`farmers/listings.py`): `take_down`, then the new
`MarketplaceListing.deleted_at`, in one transaction. Like taking down it is
not a New Commitment, so it never waits for Ratings Due. `owned_listings()`
leaves deleted Listings out, so `GET listings/`, every Farmer route of the
Listing (`PATCH`, `calendar/`, `expenses/`, `pricing/`), a second `DELETE`,
the SMS Commands and the analytics' active Listings treat it as gone (the
same `404` as `PATCH`, `listing_not_found`); `orderable_listings()` and
`available_listings()` leave it out explicitly. Its Orders carry on as after
taking it down and still name it. The Staff Listings page shows it as
**Deleted** (not active in the filter). Each item of `GET listings/` gains
`calendar`, exactly the body of `GET listings/<id>/calendar/` (`null` only for
a calendar of another Crop, which that route answers with a 400), with no
query per Listing: the calendar is `select_related` and the Crop Stage
orderings are read once per page (`ListingCalendarSerializer` takes
`stage_orderings` from its context).
**Why:** the mobile app's "Remove listing" got `405`; Farmer Home, Expenses
and the sales report called `listings/<id>/calendar/` once per Listing every
10 minutes (the mobile team's backend guide, 2026-12-23).
**Migrations:** farmers.0027_listing_deleted_at (adds `deleted_at`, nullable,
and the constraint `listing_deleted_is_inactive`: a deleted Listing has
`is_active` 0).
**API impact:** add-only. New `DELETE listings/<id>/`; new `calendar` on each
`GET listings/` item. Mobile apps: point "Remove listing" at the DELETE and
drop the per-Listing calendar calls (farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** run `migrate` on deploy.
**Files:** farmers/listings.py, farmers/marketplace.py, farmers/models.py,
farmers/migrations/0027_listing_deleted_at.py, businesses/order_flow.py,
businesses/commerce.py, dashboard/monitoring.py,
dashboard/templates/dashboard/monitoring_listings.html,
farmers/test_listings.py, farmers/test_listing_delete.py (new),
farmers/test_listing_list_calendar.py (new),
dashboard/test_monitoring_pages.py; API_GUIDE.md, dashboard/ADMIN_GUIDE.md,
docs/user-flows/02-farmer-farms-crops-listings.mmd,
farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md (§5, §9, §13, §17,
§20 items 42 and 44).

### 2026-12-22 — Take a Listing down by text: OFF (architecture ticket 08)
**What:** New SMS Command `OFF <listing>` (e.g. `OFF 12`): an SMS-only
Farmer takes one of their Listings off sale, confirmed with a Confirmation
Code, through the Listing module's `take_down` (the same change as the
app's `PATCH listings/<id>/` `{"is_active": false}`). Another Farmer's or
an unknown Listing gets `reply.listing_unknown` and no code; a Listing
already off sale gets `reply.off_already` and no code. Taking down is never
a New Commitment, so `OFF` and its `YES` work while Ratings are Due (Q20).
The replies say the Listing goes back on sale in the app, or `LIST` makes a
new one: no SMS Command shows a hidden Listing again (`STOCK` and `PRICE`
leave it hidden). `HELP` lists `OFF` (153 characters, still one Text) and
`HELP OFF` explains it. The parser's `SUGGEST` grammar became
`listing_only("usage.suggest")`, shared with `OFF`. New catalogue messages
`usage.off`, `confirm.off`, `done.off`, `reply.off_already`; `reply.help`
gains `OFF`.
**Why:** an SMS-only Farmer could not take a Listing down without the app
(spec Q32: a follow-up ticket; the owner asked for it).
**Migrations:** none.
**API impact:** none (HTTP). SMS: a new command and the `HELP` text gains
`OFF`. Mobile apps: nothing to do.
**Config/ops:** none.
**Files:** farmers/sms_commands.py (`off_command`, `do_off`),
shared/sms_parser.py, shared/sms_catalogue.py, farmers/test_sms_take_down.py
(new), shared/test_sms_parser.py, shared/test_sms_catalogue.py; API_GUIDE.md,
dashboard/ADMIN_GUIDE.md, docs/ARCHITECTURE.md (§9, §12, §20 item 43),
docs/adr/0008-two-way-sms-through-one-port.md (command words).

### 2026-12-22 — One list of who gets told what (architecture ticket 06)
**What:** New `businesses/order_notices.py`: one table, `EVENTS`, says for
each Order event (`OrderEvent`, 27 of them) who is told (Buyer, Farmer,
Mover), under which notification kind, and which Text each party is sent;
`SMS_KINDS` keeps the defaults. The Order code only names the event and
hands over who and the facts of the moment (`tell(OrderEvent.X, terms,
buyer=…, farmer=…, mover=…, **facts)`): the lifecycle's endings and steps,
the payment window, Problems, releases and unchosen Deliveries, choosing a
Delivery, the shared pickup nudge and the Ratings. The in-app titles and
bodies moved, word for word, into the message catalogue
(`shared/sms_catalogue.IN_APP`, `notice.<event>.<party>.title/.body` and
`notice.part.*`, English only; `render_in_app()`); push shows them as
before. Each value is worked out at the moment of the event, and the Text's
values travel with the notification (`notify(..., text=(id, values))`), so
`SmsChannel` no longer re-reads the Order after commit and
`shared/sms_notifications.py` imports nothing from `businesses`
(`order_values` moved to `order_notices` for the SMS Command replies;
`order_core.notify_order` and `shared_pickup.suggestion_text` are gone).
Seven Order kinds get Texts: `order.lapsed` (Buyer, Farmer),
`order.problem` (Farmer, Mover), `order.problem_settled` (all three),
`order.unpaid` (all three), `delivery.released` (Buyer, Farmer),
`delivery.unchosen` (Buyer, Farmer; the Farmer also when the Buyer switches
to Buyer Pickup) and `preorder.short` (Buyer, Farmer), with 16 new
catalogue messages, each one Text with the longest values. Off by default
for app users except `delivery.unchosen` for Buyers; SMS-only Farmers get
them all. A short Preorder's Buyer is now told in the app too
(`preorder.short`, `{"order_id", "version": 3}`). New
`businesses/test_order_notices.py` (the table test and four end-to-end
tests); `order_notices` joins `test_import_order`'s layers.
**Why:** 33 `notify_order` and about 20 `notify` calls composed English
inline in 10 modules; SMS was a second table that re-read the Order after
commit through `shared → businesses` imports; seven Order events texted
nobody, not even SMS-only Farmers (ARCHITECTURE §20 item 7; architecture
review candidate F, Q33–Q37).
**Migrations:** none (SMS defaults are not stored: `kinds` null means the
role's defaults).
**API impact:** add-only. `sms-settings/` offers the seven kinds (with
`delivery.unchosen` in Buyers' `default_kinds`); Buyers get `preorder.short`.
Every existing notification's title, body and `data`, and every existing
Text, are unchanged. Mobile apps: see farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** none.
**Files:** `businesses/order_notices.py`, `shared/sms_catalogue.py`,
`shared/sms_notifications.py`, `shared/notifications.py`,
`businesses/order_flow.py`, `businesses/payment_window.py`,
`businesses/problems.py`, `businesses/ratings.py`,
`businesses/ratings_due.py`, `businesses/order_core.py`,
`movers/releases.py`, `movers/open_deliveries.py`,
`farmers/shared_pickup.py`, `farmers/sms_commands.py`,
`farmers/sms_ratings.py`.

### 2026-12-22 — Listings: app and SMS share the rules (architecture ticket 05)
**What:** New Listing module `farmers/listings.py`: `post` (a `NewListing`
on an `ExistingCrop` or a `NewCrop`), `change` (a `ListingChange`),
`take_down` (`TAKE_DOWN`, never asks the New Commitment gate) and
`check_post`/`check_change` (every rule, nothing written). Every rule lives
there, in order: no negative price or stock; the gate; only the Farmer's own
active Farm, Crop or Listing and a crop type they see; a listable crop type
(`refuse_unlistable`, was `marketplace.refuse_unsupported`); one map-pin
rule, a visible Listing needs a pinned Farm and a hidden one may wait
(`refuse_unpinned`). It refuses with `ListingRefused(code, field,
message)`: `price_negative`, `stock_negative`, `farm_not_found`,
`crop_not_found`, `crop_type_not_found`, `listing_not_found`,
`crop_has_no_type`, `crop_type_waiting`, `crop_type_rejected`,
`crop_type_not_supported`, `category_retired`, `farm_no_pin`. Each action
takes `now` once. Adding stock calls `order_flow.enter_stock`, imported at
the top (it was imported inside `update_listing`), so Preorders take their
share first; `farmers.listings` joins the layers of `test_import_order.py`.
`farmers/marketplace.py` is the HTTP adapter: `CropListingInput` and
`CropListingUpdate` read the JSON only (the `min_value=0` on price and stock
moved into the module), and `http_error()` answers the old 404 `detail` or
400 field error. `farmers/sms_commands.py` is the SMS adapter: it no longer
validates with the API serializers, checks the map pin itself (`has_pin`),
or re-wraps the crop type check (`unsupported`, `listing_input` gone);
`listing_refused()` texts the catalogue reply. `owned_listings` and
`copy_calendar` moved to the module (`marketplace` imports them). No SMS
take-down command (ticket 08). New tests `farmers/test_listings.py` (one per
rule and code, no API client) and `farmers/test_listing_refusals.py` (each
refusal over HTTP and by text, written before the module against the old
code).
**Why:** `create_listing`/`update_listing` raised DRF errors and `Http404`,
so the SMS side pre-validated with the API serializers, translated DRF
exceptions, kept its own pin check and re-wrapped the crop type check
(architecture review candidate E; decisions Q28–Q32).
**Migrations:** none
**API impact:** none to statuses, bodies or messages; the codes are
internal (documented in API_GUIDE "Listing refusals"). One refusal is
answered at a time: a negative price or stock is reported only once the rest
of the body is well formed (before, DRF listed it beside other field
errors). By text, a Farm's pin lost between `LIST` and `YES` now gets
`reply.farm_no_pin` instead of `reply.not_done` with the API message. See
`farmers/MOBILE_API_CHANGELOG.md`.
**Config/ops:** none
**Files:** `farmers/listings.py`, `farmers/marketplace.py`,
`farmers/sms_commands.py`, `businesses/test_import_order.py`,
`farmers/test_listings.py`, `farmers/test_listing_refusals.py`,
`businesses/new_commitments.py` and `shared/map_pins.py` (docstrings),
API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md (§7 map
pins, §9 Listing, §10 New Commitments and Preorders, §12 SMS, §20 item 42).

### 2026-12-22 — One Trip module plans a Trip and follows its Deliveries (architecture ticket 04)
**What:** new `movers/trips.py`, the **Trip module**: `plan_trip` (v3) and
`plan_v1_trip` (v1) each ask the New Commitment gate (`PLAN_TRIP`) and lock
the Carrier (`lock_carrier`, moved here from `operations.py`; `CarrierBusy`
is gone), check the Deliveries, hold the load to `vehicle_fit.fits` (the one
weight rule, at or under the cap) and save the Trip and its manifests, in one
transaction at the action's `now`. With `optimize`, `plan_trip` then asks for
the Suggested Stop Order (ADR 0007, unchanged). How a Trip follows its
Deliveries (`advance_trip`, `advance_trip_of`, `leave_trip`,
`mark_released`) moved into it from `movers/trip_progress.py`, which is
gone (callers import `movers.trips`). `TripsV3View` (`POST v3/trips/`) and
the v1 `TripsView` (`POST trips/`) are thin fronts: read the request into a
`TripPlan`, take `now`, render the answer. Refusals are
`TripRefused(code, message, status, field)`: `over_weight`,
`not_your_delivery`, `already_on_trip` (400 on `order_ids`),
`carrier_not_yours` (404) and `carrier_busy` (409), with each route's old
English. The Mover and Buyer portals' `portal.flatten` leaves a string
`code` out of the error words they show. New `movers/test_trips.py` (the
module without HTTP: planning, each refusal, a load exactly at the cap and
one kg over, for v3 and v1; one HTTP test per route).
**Why:** Trip planning lived in two view bodies with their own weight
checks, and `vehicle_fit.fits` claimed to be "the same test a Trip passes"
without either calling it; Trip rules could be tested only over HTTP
(architecture review candidate D, decisions Q24–Q27).
**Migrations:** none.
**API impact:** add-only: every refusal of `POST trips/` and
`POST v3/trips/` gains `code`. Status codes, messages, the planned Trip's
body and notifications are unchanged (`carrier_not_yours` stays 404, as
today). The v1 route stays (retiring it is ticket 09). Mobile apps: see
farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** none.

### 2026-12-21 — One place moves an Order from step to step (architecture ticket 03)
**What:** `businesses/order_flow.py` is the **Order lifecycle**: it makes
every Order Status change, and only its `_record()` writes
`ORDER_STATUS_CHANGES` (`order_core.record` is gone; 14 call sites in 6
modules before). `cancel` (from `cancellation.py`, which keeps `Requester`),
`close_unpaid` (from `payment_window.py`), `complete` and
`collect_buyer_pickup` (from `completion.py`, which keeps `who_carried` and
`farmer_and_carrier`), the lapse (`lapse_uncollected`, from `lapses.py`) and
the unchosen Delivery's cancels and switch (`cancel_unanswered_offer`,
`choose_after_unchosen`, from `movers/releases.py`) moved into it, with no
re-exports; the sweeps, Staff pages, views and SMS Commands only say who,
which Order and what. Every ending (withdraw, cancel, lapse, close as Unpaid,
unanswered, unchosen) states an `Ending` and runs one checklist, `_end`: give
back stock, free the Delivery, record the status and its cause, Strike if
due, audit, notices. The Buyer's switch to Buyer Pickup writes a history
entry (`ORDER_STATUS_CHANGES.kind` `switched_to_buyer_pickup`, by the Buyer,
note "No Mover chose the Delivery"), shown in the portals' timeline and the
Staff Order page. `mark_picked_up`/`mark_arrived` advance the Delivery's Trip
in the same transaction (`movers.trip_progress.advance_trip_of`), wherever
it is marked from; `movers/trips_v3.py` no longer calls `advance_trip`. Each
operation takes `now` once and hands it to the Order policy, the New
Commitment gate, Strikes, Trip progress, the audit and every timestamp it
sets. New `businesses/test_order_lifecycle.py` drives each ending, the switch
and the Trip advances at a stated time; some tests that moved rows back now
state the time instead. `businesses/orders_v3.py`'s last function-level
import is gone.
**Why:** `order_flow.py` claimed every status change went through it, but
`record()` was called from six modules, six endings hand-rolled the same tail
in slightly different orders, the switch left no history, and Trip progress
was stitched into two views (ARCHITECTURE §20 item 15; architecture review
candidate B).
**Migrations:** `businesses.0035_order_history_kind_and_strike_times`
(`ORDER_STATUS_CHANGES.kind`, default `status`, check constraint
`order_status_change_kind_valid`; `BUYER_STRIKES.created_at` defaults to the
clock instead of `auto_now_add`, no schema change);
`logistics.0019_strike_given_at_the_action_time` (`STRIKES.created_at`
likewise).
**API impact:** add-only: each v3 Order `history` item gains `type`
(`status`, or `switched_to_buyer_pickup` for the new entry). Messages, status
codes, notifications and SMS replies unchanged. Mobile apps: see
farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** none.

### 2026-12-21 — One check for New Commitments (architecture ticket 02)
**What:** New `businesses/new_commitments.py`, the **New Commitment** gate
(GLOSSARY). Each New Commitment's operation asks `gate(user, commitment)`
inside its own transaction: `order_flow.propose` and the older
`commerce.OrdersView` (`PROPOSE_ORDER`), `farmers.marketplace.create_listing`
(`POST_LISTING`), `update_listing`, `ListingPricingView` and
`ListingCalendarView` (`CHANGE_LISTING`), `movers.open_deliveries.choose`
(`CHOOSE_DELIVERY`), `consolidation_groups.choose_group` (`CHOOSE_GROUP`), and
both Trip planners (`PLAN_TRIP`). It refuses with one domain refusal,
`NewCommitmentRefused(code, message, orders)`, for Ratings Due
(`ratings_due`), and for a Buyer's proposal also an overdue Payment
(`payment_overdue`) or an Unpaid block (`unpaid_block`), in that order.
Taking a Listing down is a rule of `update_listing` (`takes_down_only`) and
never asks. Adapters only translate: `businesses/new_commitment_api.py` is
DRF's `EXCEPTION_HANDLER` (403 `ratings_pending` as before; 409 with the same
message plus `code`), the batch reports a block on each item with its code,
and `farmers/sms_ratings.command_refused` texts the rate prompt (the Listing
commands also ask before sending a code, `refuse_if_waiting`). The Order
policy's held `choose`/`add_to_trip` now show the gate's reason
(`Viewer.waits`, set by `mover_viewer`). Removed: `businesses/ratings_gate.py`
(`NoRatingsDue` on 11 views, `ratings_due_passes`), `sms_ratings.new_business`
and `refuse_while_due`. `in_awaiting_status`, `awaiting_payment` and
`unpaid_blocks` moved to `order_core` (still importable from `order_flow`);
`has_overdue_payment`/`has_unpaid_block` to the gate. The gate joins the
import layers. Smaller behaviour points: the older `orders/` and `v2/orders/`
now also wait for an overdue Payment or Unpaid block; Ratings Due is now
answered after field validation and after an idempotent replay (a replayed
proposal returns its Order); a take-down passes in any form of false.
**Why:** "May this Account make a New Commitment?" was split between a view
permission on 11 views, a wrapper round 6 SMS handlers, two checks inside
`propose` and a hook on one view, so a new endpoint or SMS command was
ungated unless someone remembered (ARCHITECTURE §20 items 38–39).
**Migrations:** none.
**API impact:** add-only refusals: `code` (`payment_overdue`, `unpaid_block`)
on the Buyer's two 409s, same status and message; `403 ratings_pending`
unchanged. v1/v2 Order proposals gain those two 409s. SMS replies unchanged.
Mobile apps: see farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** `REST_FRAMEWORK["EXCEPTION_HANDLER"]` set in settings; no env
vars.
**Files:** businesses/new_commitments.py, new_commitment_api.py,
test_new_commitments.py (new); businesses/ratings_gate.py (removed);
businesses/order_core.py, order_flow.py, order_policy.py, orders_v3.py,
commerce.py, ratings_due.py, test_ratings_due.py, test_order_policy.py,
test_order_fixtures.py, test_import_order.py; farmers/marketplace.py,
sms_commands.py, sms_ratings.py, test_sms_ratings.py; movers/open_deliveries.py,
consolidation_groups.py, trips_v3.py, operations.py; fth_backend/settings.py;
tools/demo/test_seed.py; API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md,
docs/ARCHITECTURE.md, docs/adr/0008-two-way-sms-through-one-port.md.

### 2026-12-21 — One Strike module; Movers can ask for a Strike Review (architecture ticket 07)
**What:** `businesses/strikes.py` is now the one Strike module (decisions
Q38–Q40): it gives (`strike_buyer`, `strike_mover`), counts (`counting`,
`count_for`, `struck_people`; removed Strikes never count), reads
(`history`, `on_order`, `recent`, `order_ids`), removes and reviews
(`ask_for_review`, `decide_review`, `open_reviews`, `decided_reviews`)
Strikes for both parties (`BUYER`, `MOVER`), and holds each Strike's
`next_step` (Mover reasons added) and the Strike notices.
`businesses/strike_review.py` only re-exports the words the Order endings
import. Both tables stay: `STRIKES` gains `removed_at`/`removed_by` and
`Strike.objects.counting()`, and a `STRIKE_REVIEWS` row points at a Buyer's
Strike (`strike`) or a Mover's (`mover_strike`, new), exactly one (check
constraint). Movers see why each Strike was given, what to do now, and ask
for one review per Strike within 30 days on their Profile, like Buyers.
Staff decide Movers' reviews on the same Strike Reviews page (and on the
Mover's own Staff page, beside the Strike), audited
`MOVER_STRIKE_REMOVED_AFTER_REVIEW` / `MOVER_STRIKE_KEPT_AFTER_REVIEW`; the
Mover Manager gets `strike.reviewed` in the app and by email. A Staff
no-show now also tells the Mover (`strike.recorded`, with the next step and
the review offer), as Buyers are told of Strikes Staff give. The Marketplace
Orders page, the Order page, the Buyer's and Mover's Staff pages and the
audit log read both parties' Strikes through the module; Mover Strike counts
leave out removed ones and removed ones are marked. No once-only fix was
needed for Mover Strikes (Q39). Buyer behaviour is unchanged.
**Why:** GLOSSARY has one **Strike**, but Buyer and Mover Strikes were two
unrelated code paths, and Movers had no Strike Review (§20 item 18).
**Migrations:** logistics.0018_strike_removal,
businesses.0034_strike_reviews_for_movers.
**API impact:** add-only. Mover `GET strikes/` items gain `next_step`,
`removed`, `review`, `can_ask_review`, `review_until` (`count` leaves out
removed ones); new `POST /api/movers/strikes/{strike_id}/review/`; new
notification kind `strike.recorded`; `strike.reviewed` also goes to Mover
Managers. See farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** none (`businesses.review_strikes` now also decides Movers'
reviews).
**Files:** businesses/strikes.py, businesses/strike_review.py,
businesses/standing.py, businesses/models.py, movers/models.py,
movers/strikes.py, movers/api_urls.py, movers/releases.py,
movers/static/movers/dashboard.js, movers/static/movers/mover_look.css,
movers/templates/movers/dashboard.html, shared/notifications.py,
dashboard/strike_reviews.py, dashboard/account_pages.py,
dashboard/marketplace_orders.py, dashboard/marketplace_order_views.py,
dashboard/audit_entries.py, dashboard/attention.py, dashboard templates
(strike_reviews, _strike_review_decision, _strike_review_who, mover_detail,
marketplace_orders, marketplace_order_detail), businesses/test_strike_module.py,
movers/test_strike_review.py, movers/test_dashboard.js, movers/test_web.py.

### 2026-12-21 — SMS ORDERS names each Order's next commands (architecture ticket 10)
**What:** The `ORDERS` reply now ends each Order the Farmer can act on by
text with the SMS Commands they can send for it now, taken from their
Available Actions (`businesses/order_policy.py`): a proposed Order
`12 Okra 5.5kg P38.00: ACCEPT 12 MM/DD or DECLINE 12` (the word "new" goes,
the commands say it), an accepted Buyer Pickup or Order the Farmer delivers
`… pickup 12/24: PICKED 12`. A Mover's Order, where the Farmer has no
action, is listed as before. `arrived` and `photo` have no SMS Command and
are never named. The reply is still one Text: when the Orders don't all fit,
as many as fit are shown with their commands, and the count; the commands
are never cut or dropped to fit more Orders. `HELP ORDERS` says the reply
names what you can reply. New catalogue messages `orders.item_proposed_next`,
`orders.item_accepted_next`, `orders.step_accept`, `orders.step_decline`,
`orders.step_picked`, `orders.steps_or`.
**Why:** An SMS-only Farmer reading their Orders had to remember the right
command and its form for each; the server already knows what each Order
allows (spec Q10).
**Migrations:** none.
**API impact:** none (HTTP); the SMS `ORDERS` reply text changes, still one
Text and no extra SMS cost. Mobile apps: nothing to do.
**Config/ops:** none.
**Files:** farmers/sms_commands.py (`NEXT_STEPS`, `next_steps`,
`order_item`, `orders`), shared/sms_catalogue.py, farmers/test_sms_orders.py,
shared/test_sms_catalogue.py; API_GUIDE.md, docs/ARCHITECTURE.md.

### 2026-12-21 — Available Actions: one Order policy for every party (architecture ticket 01)
**What:** New `businesses/order_policy.py` says, for an Order's terms, the
viewer (Buyer, Farmer, Mover, Staff) and `now`, which **Available Actions**
the viewer has, each with whether it is available now (else a `reason`:
`payment_in_progress`, `ratings_due`), its `deadline` (pay by, free withdraw
or give-back until, collect by, choice open until) and its `consequence`
("Withdrawing from … gives you a Strike."). An action that can't be taken at
all is left out. Every v3 transition (accept, decline, withdraw, pay, report
a problem, settle, close as Unpaid, lift the block, cancel, collect, picked
up, arrived, choose, add to a Trip, give back, record a no-show, the
unchosen choice) now refuses through the same rule (`require`), with the
messages and status codes it always had. Every Order projection carries the
list as `actions`: the Buyer's and Farmer's v3 Orders, the Mover's Open,
grouped and chosen Deliveries, and the Staff Order page, whose Cancel and
Close as Unpaid buttons now stay on the page, disabled with the reason, while
the Buyer's Payment is in progress. The portal JavaScript draws only what it
is sent: `orders_v3.js` lost `owes`, `canReport`, `overdue`'s own rule,
`collectBy`, `buyerActions`, `farmerActions`, `moverActions`; the Mover page
lost `lateToGiveBack`. A held action is a disabled button with the server's
reason. The portal no longer offers Report a problem while a Payment is in
progress (the server always refused it). `businesses/test_order_fixtures.py`
generates `shared/test_data/orders_v3.json` from the real projections, and
the JS tests read their Orders' actions from it. The Order policy joins the
one-way import layers (`test_import_order.py`).
Smaller behaviour points: `pay/` now treats any succeeded Payment as "already
paid", and refuses an Arrived Order never asked to pay (a pre-ticket-40
Order) with the existing "paid once it has arrived" message; the Trip
planner's refusal of an Order that isn't the Mover's to plan is the existing
400 `order_ids` message, checked under row locks.
**Why:** The same rule lived in three places (server checks, portal JS,
Staff template flags) and had drifted: the portal offered Report a problem
during a Payment the server refused, and the Staff page drew Cancel and
Close as Unpaid from flags of its own that didn't know about a Payment in
progress, so Staff learnt of it only from the refusal.
**Migrations:** none.
**API impact:** add-only. New `actions` field on Buyer v3 Order responses
with the Buyer-only fields, every Farmer v3 Order response and every Mover
Delivery (see API_GUIDE.md, "`actions`: the viewer's Available Actions").
`withdraw_free_until`, `unchosen_choice_open`, `unchosen_choice_until` and
`pay_by` stay, marked "use `actions` instead". v1/v2, routes, status codes,
messages and SMS replies unchanged. Mobile apps: optional, see
farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** none. `FTH_WRITE_ORDER_FIXTURES=1` (tests only) rewrites the
JS test fixtures.
**Files:** businesses/order_policy.py (new), businesses/test_order_policy.py,
businesses/test_available_actions_api.py, businesses/test_order_fixtures.py,
shared/test_data/ (new); businesses/order_flow.py, problems.py,
payment_window.py, cancellation.py, completion.py, arrival_photos.py,
orders_v3.py; farmers/orders_v3.py; movers/open_deliveries.py,
consolidation_groups.py, releases.py, trips_v3.py; payments/service.py;
dashboard/marketplace_order_views.py, marketplace_orders.py, the Staff Order
template and orders_money.css; shared/static/shared/orders_v3.js,
orders_list.js; businesses/ and movers/ dashboard.js; the JS tests;
API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, dashboard/ADMIN_GUIDE.md,
docs/ARCHITECTURE.md.

### 2026-12-21 — One Code Request workflow (architecture ticket 11)
**What:** A pure restructuring, with no change for Account holders, Staff,
the API or the database. Staff's Code Request steps (review, issue and
reissue, mark mailed, verify by hand), the 14-day code lifetime, the
encrypted code copy and showing it again, and the code letter now run in one
module, `shared/code_requests.py`, for Farmers (`FARMER_CODE_REQUESTS`) and
for Buyers and Mover Managers (`ACCOUNT_CODE_REQUESTS`). Both tables stay; a
*kind* (`FARMERS`, `BUSINESSES`, `MOVERS`) is the one interface over them and
holds what differs (Farmer purpose, Farmer admin events, pending document
requests, audit tables and messages). `farmers/workflows.py` and
`shared/code_workflows.py` keep their function names as one-line entry
points; their error classes are now the module's
(`CodeRequestConflict`, `CodeRequestValidationError`).
`dashboard/issued_codes.py` moved into the module; the Code Requests queue
(`dashboard/verification_views.py`) and Show code / Download letter
(`dashboard/code_views.py`) no longer branch on the model. Every step locks
the Account, then the request. ADR 0001 and ADR 0011 are unchanged.
**Why:** The two workflows were near-copies, so ticket 45 had to change both.
**Migrations:** none. **API impact:** none. **Config/ops:** none.
**Files:** shared/code_requests.py (new), shared/test_code_requests.py (new),
farmers/workflows.py, shared/code_workflows.py, farmers/verification.py,
farmers/views.py, farmers/profile_v2.py, dashboard/verification_views.py,
dashboard/code_views.py, dashboard/views.py, dashboard/account_views.py,
dashboard/issued_codes.py (removed),
shared/management/commands/run_daily_maintenance.py, farmers/tests.py (its
mock-based audit tests stub the new module), dashboard/test_issued_codes.py
(imports), dashboard/test_verification_requests.py (purpose and search
test), docs/ARCHITECTURE.md, CODEBASE_GUIDE.md.

### 2026-12-21 — Architecture deepening planned (no code change)
**What:** The owner walked through the seven candidates of the 2026-12-21
architecture review (A–G) and decided each one; the decisions are in
`.scratch/architecture-deepening/spec.md`, with tickets 01–07 (one per
candidate) and 08–11 (possible follow-ups). GLOSSARY gains **Available
Action** and **New Commitment** (which replaces "new business": a
**Business** is a Buyer's company), and **Strike Review** now covers
Movers (ticket 07, not built yet).
**Migrations:** none. **API impact:** none yet. **Config/ops:** none.
**Files:** GLOSSARY.md, docs/ARCHITECTURE.md (§20 pointer),
.scratch/architecture-deepening/.

### 2026-12-21 — A deleted Order can't be chosen as an Open Delivery
**What:** `choose()` in movers/open_deliveries.py refuses an Order Staff
deleted with the same 404 "This is not an Open Delivery." as any Order that
is not open; choosing a Consolidation Group goes through it too. The list
(`open_deliveries()`) already hid deleted Orders, but a Mover with an old
screen, or a direct call by id, could still choose one.
**Why:** found in the 2026-12-21 architecture review (candidate B); the owner
asked for it as a small fix before the larger work.
**Migrations:** none. **API impact:** none (same 404). **Config/ops:** none.
**Files:** movers/open_deliveries.py, movers/test_open_deliveries.py.

### 2026-12-21 — The portals and Staff dashboard work on a phone (capstone ticket 49)
**What:** The owner could not scroll the menu that the phone's More tab
(the three dots, bottom right) opens. The panel (`.fth-more`) was fixed
above the tab bar with no `max-height` or `overflow`, so the Staff
dashboard's 18 items ran off the top of the screen. A touch on the panel
scrolled the page behind it instead, so the first items could never be
reached. The panel is now at most as tall as the screen above the tab bar
(`100dvh`, `100vh` fallback). It scrolls by itself, and
`overscroll-behavior: contain` keeps the page behind still. A phone audit
of every page and dialog of the three portals and the Staff dashboard (at
360×640, 390×844 and 740×360, with touch) found and fixed these too:
- On a phone, an item reached with Tab could be hidden under the sticky top
  bar or the tab bar (WCAG 2.4.11). `<html>` now has scroll padding below
  900 px.
- In the Farmer's Crop calendar, the Start and End dates stuck 45 px out of
  the dialog at 360 px. They now stack below 520 px.
- The Buyer's "Marketplace" tab read "Marketplac / e" at 360 px. Tab labels
  now get the tab's full width and use `hyphens: auto`.
- Right after Staff issue a Verification Code, the Download letter button
  squeezed the "Mail this Verification Code" words to one word a line. The
  button now sits under the words. Approve, Issue code, Show code and
  Download letter were tried on a phone and work.
- On a phone held sideways, the Staff Columns menu ran under the tab bar.
  `columns.js` now keeps it between the two bars.
- Dialogs are at most `100dvh - 32px` tall. Badges have a 14 px radius, so
  a badge that wraps is a rounded box, not a stadium. The registration map
  is at most 60% of the screen's height, so there is page left to scroll
  past it on a phone held sideways.
- On the development-only Fake GCash Payouts page, the Waiting table stuck
  out, so a phone zoomed the whole page out to 588 px. Each table now
  scrolls sideways in its own box.
No other page scrolls sideways on a phone. The Ratings Due dialog with an
Order to rate and the Mover's map-pin banner were checked too and fit. The
findings left as they are, and why, are in
`.scratch/capstone-scope/issues/49-phone-layout-fixes.md`.
**Why:** Owner, 2026-12-21: on their phone the More menu could not be scrolled.
**Migrations:** none
**API impact:** none
**Config/ops:** none. The browser check has 26 flows now; five of them are
phone checks with touch (`tools/demo/flows.py`, flows 9–12).
**Files:** shared/static/shared/look.css, shared/static/shared/account.css,
farmers/static/farmers/farmer_look.css, dashboard/static/dashboard/accounts.css,
dashboard/static/dashboard/columns.js,
payments/templates/payments/fake_gcash_payouts.html, shared/test_look.js,
dashboard/test_staff.js, tools/demo/flows.py (and the flow counts in
tools/demo/cli.py, tools/demo/README.md, README.md, .github/workflows/ci.yml)

### 2026-12-20 — API_GUIDE.md corrected against the code
**What:** API_GUIDE.md checked line by line against the views, serializers,
rule modules and url confs, and 60 places where it disagreed with the code
fixed. The code was not changed. The kinds of fixes:
- **Missing endpoints and fields:** `POST /api/businesses/strikes/{id}/review/`
  (Strike Review) and the review fields on `GET strikes/` (`next_step`,
  `removed`, `review`, `can_ask_review`, `review_until`); the `strike.reviewed`
  notification kind; the notification object's `order`; `buyer_name`,
  `farm_area`, `farmer_name`, `farmer_first_name` and `freshness` on v3
  Orders; the Chosen Delivery's name fields; the `sms_inbound_ip` rate limit;
  the routes mounted under every role prefix; the missing Staff dashboard
  pages (Show code and letter, map pins, Farmer registration, crop types and
  names, Reference Prices, weight thresholds, monitoring, Strike Reviews,
  Ratings); the Fake GCash pages, marked local development only (they need
  `DEBUG`, so they never run on Render).
- **Out-of-date messages:** the no-pin Delivery Fee messages (and the order of
  the checks), the Mover no-pin filter message, the `body_type` caveat, the
  `issue-code/` "returned only here" wording (Staff can show a code again,
  ADR 0011), and the Known quirk claiming the Farmer and Buyer portals have no
  v3 screens.
- **Incomplete error lists:** `403 ratings_pending` on `POST v3/orders/`,
  `batch/`, `choose/`, `groups/choose/`, `trips/` and `v3/trips/`; exact `404`
  bodies; `pay/` repeat rules and its extra `503`s; ratings, map pin, SMS,
  conversation, address-check, crop type proposal, vehicle and Driver
  messages; string (not list) error bodies.
- **Wrong types and examples:** rating averages and kg are JSON numbers;
  proposal timestamps are UTC (`Z`); catalogue city names ("City of San
  Fernando").
- **Behaviour details:** who gets `order.cancelled`, `order.picked_up`,
  `order.problem_settled`, `delivery.unchosen` and `trip.*` (v1 Trips only);
  the webhook's `flagged` cases; removed Strikes not counted in
  `buyer_record`; push data and device limits; Payout number repeats;
  refresh-token revocation (no simplejwt blacklist app).
- **Ratings Due skip dialog** (capstone ticket 47): the advice for apps now
  matches the web portals: "A skip is final. You can't rate Order #12
  later.", Rate now and Skip as equal buttons, and after "Later" the screen
  reopens only when a new Order becomes due.
CODEBASE_GUIDE.md no longer says the Farmer and Buyer portals lack v3 screens.
**Why:** the owner approved correcting the public API docs (2026-12-20); apps
built from the old text would have mishandled these cases.
**Migrations:** none.
**API impact:** none (docs only). What apps must act on:
farmers/MOBILE_API_CHANGELOG.md, "Corrections to API_GUIDE.md".
**Config/ops:** none.
**Files:** API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, CODEBASE_GUIDE.md,
docs/CHANGELOG.md.

### 2026-12-20 — Register without a map pin when the map won't load (capstone ticket 48)
**What:** every registration path that asks for a map pin accepts none when
the request says so: Farmer V1 and V2 (`personal_no_pin`, `farm_no_pin`),
Buyer and Mover V1 and V2 and the Farmer web `address-check/` (`no_pin`
inside the address). The barangay, town, province and postal code are still
checked; a pin with the flag, or no pin without it, is refused. The pin can
be added later by the Account holder (`GET/POST {role}/map-pins/`, and an
"Add your map pin" banner in the three portals) or by Staff on the Farmer,
Buyer, Mover and Code Request pages (`/dashboard/map-pins/<address_id>/`,
reason required, audited as `MAP_PIN_ADDED`); the pin must lie in the
address's own barangay. Until then only what needs a distance waits, with
messages that say how to fix it: a Farm can't be listed (API and SMS
`LIST`), no Delivery Fee is quoted to or from an address without a pin
(Buyer Pickup works), and a Mover's distance filters are refused (Open
Deliveries still list). Reminders: one `map_pin.missing` notification when
the Account is Verified (texted to SMS-only Farmers when a Farm needs it),
the portal banner, and a Staff "No map pin" marker in Verification Requests
and on the Account pages. The portal registration forms offer the skip
after 10 seconds without a map or on a map error, and always through
"Can't use the map?"; the Region III picker now fills its lists without a
map.
**Why:** the owner: "Allow registration without a map pin when the map
won't load." A Farmer on weak data was left typing coordinates.
**Migrations:** none (`gps_coordinates` is already nullable; a skipped pin is
stored as `""`).
**API impact:** new optional flags and `map-pins/` endpoints, new 400s on
listing, Delivery quotes and Mover distance filters for addresses without a
pin, new notification kind `map_pin.missing`. Mobile action:
farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** none.
**Files:** shared/map_pins.py, shared/map_pin_api.py, dashboard/map_pins.py,
farmers/serializers.py, farmers/registration.py, farmers/web_views.py,
shared/serializers.py, farmers/marketplace.py, farmers/sms_commands.py,
businesses/delivery_fees.py, movers/open_delivery_filters.py,
shared/code_workflows.py, shared/notifications.py,
shared/sms_notifications.py, shared/sms_catalogue.py,
dashboard/region3.py, dashboard/static/dashboard/region3_picker.js,
shared/static/shared/pin_skip.js, shared/static/shared/map_pin.js, the
registration, portal and Staff templates.

### 2026-12-20 — Portal fixes from the UI/UX research (capstone ticket 47)
**What:**
- Field borders darkened to `#7d8696` (`--fth-grey-line`), 3:1 against
  white and every page tint (WCAG 1.4.11).
- The Verification Code field takes a pasted code: `maxlength` is
  `CODE_INPUT_MAX_LENGTH`, `one-time-code`, capitals, no spellcheck, a hint
  ("for example ABCD-EFGH. Spaces and dashes are fine.").
- Registration says what to do in each error ("Enter your mobile number,
  like 0917 123 4567.") and lists them under "There is a problem" at the
  top, each a link to its field, focused on Next or Send; the page title
  starts "Error: ".
- Examples moved from placeholders to hints on every portal and Staff page.
- No `type="number"`: number fields are text fields with `inputmode` and
  `data-min`/`data-max`/`data-places`, checked as one types with plain
  messages ("Enter the number without commas, like 1200.").
- Date of birth is Day, Month and Year, sent as the same ISO date.
- The Ratings Due skip question is neutral: "A skip is final. You can't
  rate Order #12 later.", with Skip and Rate now as equal buttons.
- Staff: no dialog on edits they can undo (crop types, crop names,
  Reference Prices, calendar seasons, weight thresholds, Produce
  Categories); destructive actions keep one. Deleting a Farmer means
  typing the username (or name), checked again by the server.
- Staff: "Account history" on the Farmer, Buyer, Mover and both Code
  Request pages, from the audit log, newest first, for Staff who may read
  the audit log.
- "Contact Farm to Home" ends every portal page and registration page.
**Why:** the UI/UX research (WCAG 2.2, GOV.UK, MoJ, Carbon, FTC/OECD
neutral choices) found these gaps.
**Migrations:** none
**API impact:** none. The Staff Farmer delete form now needs
`confirm_name`; without it the delete is refused.
**Config/ops:** none
**Files:** `shared/static/shared/{look.css,look.js,registration.js,ratings_due.js,account.css}`,
`shared/templates/shared/{_code_input.html,frame.html,registration/*}`,
`shared/templatetags/look.py`, `dashboard/{farmer_views.py,timeline.py,templatetags/staff_timeline.py}`,
`dashboard/templates/dashboard/{farmer_detail.html,_account_timeline.html,…}`,
portal dashboards and registration templates; tests
`shared/test_portal_forms.py`, `shared/test_number_fields.js`,
`dashboard/test_staff_confirmations.py`, `dashboard/test_account_timeline.py`.

### 2026-12-20 — Printable code letter; Staff can see a code again (capstone ticket 45, ADR 0011)
**What:** issuing a Verification Code now offers **Download letter (PDF)**:
one Letter ("short bond") page for a #10 window envelope, folded in three,
with a green "Farm to Home" wordmark and drawn leaf, the Account holder's name
and home address in the window, date issued, Code Request number and role,
the code in two groups of four, valid until (Manila date), how to use it
(portal sign-in; `VERIFY <code>` by text for an SMS-only Farmer; account
recovery for a recovery code), safety lines and the help lines that are set.
Built by `shared/code_letter.py` from plain values, on demand, never stored.
Owner decision the same day: Staff who may issue codes can see a code again
while it works. Issuing keeps the code encrypted (Fernet, `shared/code_vault.py`)
in `USERS.verification_code_copy`; redeeming still checks the hash. The copy
is wiped whenever the code is cleared (`User.save()`: redeemed, recovery used,
verified by hand, new Code Request, phone changed), replaced on reissue, never
shown after expiry and wiped by `run_daily_maintenance`. The Code Requests
list and each request's page show a working code as ••••-•••• with **Show
code** and **Download letter (PDF)** (`POST /dashboard/code-requests/<kind>/<id>/show-code/`
and `…/letter/`, issuers only, CSRF, `no-store`), each audited as
`CODE_REVEALED` / `CODE_LETTER_DOWNLOADED` without the code. Without
`CODE_ENCRYPTION_KEY` nothing is kept: the code is shown once with its letter
embedded in that page, and the page says so. The Farmer Code Request page is
now `never_cache`; the copy is hidden in Django admin.
**Why:** owner request: an official-looking printable letter for each new
code, and being able to see a code more than once (lost page, reprint).
**Migrations:** api.0032_user_verification_code_copy
**API impact:** none (dashboard only).
**Config/ops:** new `CODE_ENCRYPTION_KEY` (secret, optional; make one with
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`),
`CODE_LETTER_CONTACT_PHONE`, `CODE_LETTER_CONTACT_EMAIL` (default to
`CONTACT_PHONE` / `CONTACT_EMAIL`) and `CODE_LETTER_CONTACT_ADDRESS`. New
dependency `reportlab==5.1.3` (with Pillow). `run_daily_maintenance` also
wipes expired code copies.
**Files:** shared/code_letter.py, shared/code_vault.py, shared/models.py,
farmers/workflows.py, shared/code_workflows.py, dashboard/code_views.py,
dashboard/issued_codes.py, dashboard/views.py, dashboard/account_views.py,
dashboard/verification_views.py, dashboard templates, run_daily_maintenance,
docs/adr/0011-issued-codes-kept-encrypted-to-show-again.md.

### 2026-12-20 — The house number and street are optional (capstone ticket 46)
**What:** every registration path accepts an address with no house number
or street (left out, blank or spaces): Farmer V1 and V2, Buyer and Mover V1
and V2, Staff's Register a Farmer and the local simulator; so does a Farm
added (`farms/`, `v2/farms/`) or edited (`PATCH farms/{id}/`). The
barangay, town, province, postal code and (where required before) the
confirmed map pin are still required. `dashboard.region3.validate_address`
no longer needs `street_address` (`OPTIONAL_ADDRESS_FIELDS`). The stored
`street_address` comes from the new `shared.registration.street_line()`:
the house number and street joined with a space, the one that was sent, or
`""` (never `null`) when neither was. The web registration forms, the add
a Farm form and the Register a Farmer page drop `required` and label both
fields "(optional)". Shown addresses join only the parts that are set:
`fthFormat.place()` now also skips parts that are only spaces, a new Staff
filter `{{ address|place }}` (`staff_look`, same samples as format.js in
`shared/format_samples.json`) writes the Farmer page's home and Farm
addresses without a leading comma, and the Account address block leaves out
the street line instead of showing "-".
**Why:** the owner: "The house number and street should not be required
fields in registration." Many rural addresses have neither; the map pin
places the address and sets road distances.
**Migrations:** none (`ADDRESSES.street_address` is already nullable;
blanks are stored as `""`).
**API impact:** the fields above become optional; nothing removed. Mobile
action: farmers/MOBILE_API_CHANGELOG.md (stop requiring them; join address
parts that are set).
**Config/ops:** none.
**Files:** dashboard/region3.py, shared/registration.py,
shared/serializers.py, farmers/registration.py, farmers/registration_v2.py,
farmers/serializers.py, farmers/photos_v2.py, farmers/marketplace.py,
dashboard/assisted_registration.py, dashboard/templatetags/staff_look.py,
shared/templates/shared/registration/_address.html,
farmers/templates/farmers/registration_preview.html,
dashboard/templates/dashboard/farmer_detail.html,
dashboard/templates/dashboard/_account_address.html,
dashboard/templates/dashboard/simulator.html, shared/static/shared/format.js,
shared/format_samples.json, and tests.

### 2026-12-20 — Region III Crop Types seeded automatically (capstone ticket 44)
**What:** a data migration adds the 128 Region III Crop Types (PSA
2023–2025 production; research `.scratch/capstone-scope/region-iii-crop-types.md`)
on every `migrate`, so a fresh or wiped database has them: vegetable 74,
fruit 42, legume 7, grain 3 and nut 2. It adds the Produce Category `nut`
"Nuts" (Cashew, Pili Nut) if there is none. A Crop Type is added only if
no Crop Type has its name (case and spaces ignored); an existing one keeps
its name and category and gets a shelf life only if it had none. 31 have a
shelf life; the owner's decisions are applied (Pechay 2 days; Taro, Mature
Coconut, Duhat, Asparagus, Radish, Spinach, Baby Corn, Basil, Lime, Banana
and Pineapple blank for Staff). 131 local names become Crop Aliases for
SMS ("kamatis", "saging", "talbos ng kamote"), skipping any that is a Crop
Type's name or already an alias. Reverse removes nothing. The SQL review
file matches the decisions, says the migration applies it, adds the Nuts
category if missing and now fills only empty shelf lives.
**Why:** the owner asked for as many Region III crop types as possible in
the seed, applied automatically and after every wipe.
**Migrations:** farmers.0026_region_iii_crop_types (data only).
**API impact:** no endpoint or field changed. `GET /api/farmers/crop-types/`
returns the 128 on a fresh database, and `v3/produce-categories/` lists
Nuts: apps must read the categories, never hard-code them
(farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** none; the next deploy's `migrate` applies it.
**Files:** farmers/migrations/0026_region_iii_crop_types.py,
farmers/test_region_iii_crop_seed.py,
database_migrations/region_iii_crop_types_review_seed.sql, tests that
assumed no Crop Types (below), docs/ARCHITECTURE.md (§9, §12 SMS, §17,
§20 item 40), GLOSSARY.md, dashboard/ADMIN_GUIDE.md, API_GUIDE.md,
farmers/MOBILE_API_CHANGELOG.md.
**Tests changed:** tests whose expectation needed an empty Crop Type
table now start with `without_seeded_crop_types()` (farmers/test_crop_types.py:
removes Crop Types no Crop uses, rolled back with the test): the Crop types
and Crop names pages and the suggested shelf life rows (they list every
row or count them), the Farmer `crop-types/` lists, the 0016 and 0024
migration tests, the SMS `LIST` tests (a seeded Basil or "kamatis" was
found first) and the Buyer browse filters (a seeded Basil was reused).
`v3/produce-categories/`'s expected list gains Nuts.

### 2026-12-20 — Farmers propose new Crop Types, Staff decide (capstone ticket 43)
**What:** a Farmer proposes a crop type (a name and an active Produce
Category); it is a **Proposed Crop Type** until Staff approve it, reject it
with a reason, or match it to an existing crop type. Refused when the name
is already a crop type the Farmer sees or a Crop Alias (case and outer
spaces ignored), with that crop type returned; at most 5 waiting per
Farmer. While waiting only its proposer sees it: they may add a Crop of it
(new `POST crops/`, no Listing), keep that Crop's calendar (new
`crops/{id}/calendar/`) and photos; `POST listings/` and SMS `LIST` refuse
it until approved, and a rejected one for ever (the Crop's type may be
changed with new `PATCH crops/{id}/` while never listed). Staff decide on
the Crop types page (`farmers.manage_crop_types`), audited as
`CROP_TYPE_APPROVED` / `_REJECTED` / `_MATCHED`; matching moves the
Farmer's Crops and adds the proposed name as a Crop Alias unless it
clashes. The Farmer is notified (`crop_type.approved`, `.rejected`,
`.matched`; SMS kinds, on for SMS-only Farmers). Every `CropType` query was
audited: `CropType.objects.approved()` for Buyers, filters and Staff
pages, `.visible_to(farmer)` for the Farmer API and SMS lookup.
**Why:** the owner wants Farmers to add crop types, verified by Staff.
**Migrations:** `farmers.0025_crop_type_proposals` (after
`farmers.0024_produce_categories` and `api.0031_sms_setting_rating_texted_on`):
adds `proposal_status` (default and database default `approved`, so every
existing crop type stays as it was), `proposed_by`, `proposed_name`,
`proposed_at`, `decided_by`, `decided_at`, `rejection_reason`, `matched_to`
to `CROP_TYPES`.
**API impact:** new `GET`/`POST crop-types/proposals/`, `POST crops/`,
`PATCH crops/{id}/`, `GET`/`PATCH crops/{id}/calendar/`; `GET
crop-types/` items gain `proposal_status`; new listing refusals and
notification kinds. Mobile action: farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** none; no new permission.
**Files:** farmers/crop_type_proposals.py, farmers/crop_type_proposals_api.py,
farmers/models.py, farmers/marketplace.py, farmers/sms_commands.py,
dashboard/crop_types.py, dashboard/templates/dashboard/crop_types.html,
dashboard/crop_names.py, dashboard/filters.py, dashboard/monitoring.py,
dashboard/reference_prices.py, dashboard/regional_calendar.py,
businesses/listing_filters.py, shared/notifications.py,
shared/sms_notifications.py, shared/sms_catalogue.py,
shared/management/commands/seed_farms.py.

### 2026-12-20 — How to wipe the server database (docs)
**What:** docs/ARCHITECTURE.md §17 gives the three Shell commands that wipe
the server database and rebuild it (the original SQL schema, then
`migrate`, then a superuser), tested on a scratch database. Also fixes the
latest businesses migration (`0033_rating_moderation`).
**API impact:** none.

### 2026-12-20 — A skip is final (capstone tickets 37, 40, 41)
**What:** a **No opinion** answer (a skip) can no longer be changed, even
before it is revealed: `PUT ratings/orders/{id}/{rated}/` answers 409, the
Rating's `can_change` and the person's `can_answer` are false, and `RATE`
after `SKIP` replies that a skip is final, without a Confirmation Code.
**Why:** owner decision R19: skipping is final for that Order.
**API impact:** 409 on changing a No opinion answer.

### 2026-12-20 — Rating and skipping by text (capstone ticket 41)
**What:** SMS-only Farmers rate and skip by text. New SMS Commands, each
confirmed with a Confirmation Code: `RATE <order> <stars>` (the Buyer),
`RATE <order> MOVER <stars>` (the Mover), `SKIP <order>` and `SKIP ALL`,
whose code texts are the "Are you sure?" step ("Ratings help everyone on
Farm to Home and we really appreciate them. Reply YES 4821 within 10 min to
skip Order 12 anyway."). They call `ratings.answer` and
`ratings_due.skip`, as the API does. While a Farmer has Ratings Due, `LIST`,
`STOCK`, `PRICE` and `YES` for their codes reply with the rate prompt
instead and change nothing; every other command, `YES` for an Order under
way included, runs as usual. The `order.rate_requested` and `rating.due`
texts say how to rate by text. A new "Ratings Due texts" sweep in
`process_order_deadlines` texts each SMS-only Farmer with Ratings Due once
a day from 08:00 Manila, listing the Orders; nobody gets more than one
Ratings Due text a Manila day (`SmsSetting.rating_texted_on`, claimed by
the daily text and by `SmsChannel` for `rating.due`). `reply.help` was
reworded shorter ("Send HELP and one, e.g. HELP RATE") so one Text lists
RATE and SKIP too; `HELP RATE` and `HELP SKIP` explain them.
**Why:** owner grilling R10, R21 and the gentler SMS version; tickets 37
and 40 left SMS-only Farmers texted to rate with no way to do it by text,
and SMS Commands ungated.
**Migrations:** api.0031_sms_setting_rating_texted_on (adds
`SMS_SETTINGS.rating_texted_on`, nullable date).
**API impact:** none to endpoints. SMS Commands and texts above.
MOBILE_API_CHANGELOG notes no app change is required.
**Config/ops:** none new: the existing `process_order_deadlines` cron job
now runs nine sweeps (it says `All 9 deadline sweeps ran.`).
**Files:** farmers/sms_commands.py, farmers/sms_ratings.py (new),
shared/sms_parser.py, shared/sms_catalogue.py, shared/sms_notifications.py,
shared/models.py, businesses/ratings_due.py,
businesses/management/commands/process_order_deadlines.py,
farmers/test_sms_ratings.py (new), and the tests of the changed texts and
sweep count.

### 2026-12-20 — `cryptography` in requirements.txt for push (capstone ticket 35)
**What:** `cryptography==51.0.1` added to requirements.txt, so the FCM
adapter can sign its token and push starts as soon as the Firebase service
account is set on Render (ticket 38). ADR 0010 amended.
**Why:** owner's decision, 2026-12-20.
**API impact:** none. **Config/ops:** the next deploy installs one more
package. CI now runs the FCM adapter tests instead of skipping them.

### 2026-12-20 — Ratings Due: rate or skip first (capstone ticket 40)
**What:** from day 3 after an Order's completion (Manila days) until the
person has answered everyone they rate on it, or the 7 days end
(`window_closes_at`), the person has Ratings Due. Actions that start new
business answer `403 ratings_pending` with the Orders to rate: posting and
editing Listings (taking one down still works), proposing Orders (v1, v2, v3
and batch), choosing Deliveries and Consolidation Groups, and planning new
Trips. One DRF permission, `NoRatingsDue`, on those views only; everything
under way, payments, Payouts, Problems, reviews, messages and giving Ratings
pass. New `GET ratings/due/`, `POST ratings/due/orders/<id>/skip/` and
`POST ratings/due/skip-all/` for every role: a skip answers everyone not yet
answered with "No opinion" and is final. A rating screen opens first in each
portal when the person has Ratings Due, with "Are you sure?" before either
skip (Rate now is the main button). The deadlines job sends `rating.due` on
day 3 from 08:00 Manila, once per person and Order (a Farmer SMS kind, on by
default). Staff are never Accounts and never have Ratings Due.
**Why:** owner grilling R14, R17-R20, R22, R23 and the rate-to-continue
request; research in `.scratch/capstone-scope/rating-gate-research.md` (a
soft gate, never a full lock).
**Migrations:** none.
**API impact:** new endpoints and `403 ratings_pending` above; new
notification kind `rating.due`; the Farmer's default SMS kinds add it.
Mobile apps must show the rating screen on opening and sign-in, handle
`ratings_pending`, and never show the store review prompt near rating
(MOBILE_API_CHANGELOG).
**Config/ops:** none new: `process_order_deadlines` (the existing
15-minute cron job) gains the "Ratings Due reminders" sweep.
**Files:** businesses/ratings_due.py, businesses/ratings_due_api.py,
businesses/ratings_gate.py, businesses/ratings_api.py, the gated views in
businesses/commerce.py, businesses/orders_v3.py, farmers/marketplace.py,
movers/open_deliveries.py, movers/consolidation_groups.py,
movers/trips_v3.py, movers/operations.py,
businesses/management/commands/process_order_deadlines.py,
shared/notifications.py, shared/sms_notifications.py, shared/sms_catalogue.py,
shared/templates/shared/ratings_due.html, shared/static/shared/ratings_due.js,
shared/static/shared/ratings.css, the three portal dashboards,
businesses/test_ratings_due.py, shared/test_ratings_due.js.

### 2026-12-20 — Staff moderate Rating comments and Rating Reviews (capstone ticket 39)
**What:** every Rating comment waits for Staff with the new
`businesses.moderate_ratings` permission (in no group) before anyone but its
writer sees it; the stars count as soon as the Rating is revealed. Staff
approve it (shown to the person rated and beside the average) or reject it
with a reason (abusive, personal details, not about this Order, other with a
note). The writer sees "Not shown" and the reason, is told
(`rating.comment_not_shown`), and may rewrite it within the 7 days; it waits
again. The person rated may ask for one Rating Review per revealed Rating,
with a reason; Staff remove its stars (they leave every average), its
comment or both, or keep it with a note, and the person is told
(`rating.reviewed`). A new Staff **Ratings** page (`/dashboard/ratings/`,
laid out like Strike Reviews) lists waiting comments, open Rating Reviews,
people whose average is below 2.5 across 5 or more revealed Ratings
(information only) and recent decisions; Needs attention counts all three.
Every approval, rejection and review decision is audited. The Staff account
pages show reject reasons, removed stars and reviews. The portals' Ratings
panel shows comment states, a "Comments not shown" list with Rewrite, and
"Ask for a review".
**Why:** owner grilling R5-R7, R9, R11, R15.
**Migrations:** businesses.0033_rating_moderation (depends on
api.0028_conversation_message_unsent_at, businesses.0032_ratings and the
user model)
**API impact:** new `GET ratings/given/`, `PUT ratings/given/<id>/comment/`,
`POST ratings/received/<id>/review/` under `/api/farmers/`,
`/api/businesses/` and `/api/movers/`; new fields on My Rating objects and
`received/` items; `comment_state` may be `removed`; new notification kinds
`rating.comment_not_shown` and `rating.reviewed` (app only). Mobile apps
must show "Not shown", Rewrite and "Ask for a review" (MOBILE_API_CHANGELOG).
**Config/ops:** grant `businesses.moderate_ratings` to the Staff who check
Ratings (Django admin → user → User permissions); until someone has it no
comment is shown to anyone but its writer.
**Files:** businesses/rating_moderation.py,
businesses/rating_moderation_api.py, businesses/ratings.py,
businesses/ratings_api.py, businesses/models.py,
dashboard/rating_moderation.py, dashboard/attention.py, dashboard/frame.py,
dashboard/urls.py, dashboard/templates/dashboard/rating_moderation.html,
`_rating_comment_decision.html`, `_rating_review_decision.html`,
`_ratings.html`, shared/notifications.py, shared/static/shared/ratings.js,
ratings.css, shared/templates/shared/ratings.html, the three portal
dashboards (notification routes), businesses/test_rating_moderation.py,
shared/test_ratings.js.

### 2026-12-20 — Push notifications to phones (capstone ticket 35)
**What:** every notification is also pushed to the phones the Account
registered, through one push port (`shared/push.py`, ADR 0010) with a
`fake` provider and an FCM HTTP v1 adapter (`shared/fcm.py`, `urllib`, the
service account's JWT signed with `cryptography`). New channel
`shared.push.PushChannel` in the default `NOTIFICATION_CHANNELS`. Phones
register their FCM token with `POST {role}/devices/` and remove it with
`DELETE {role}/devices/`; one row per token, moved to the last Account that
registered it, at most 10 per Account; a token FCM says is no longer valid
is deleted. Per-Account switch `{role}/push-settings/`, on by default.
Without the owner's Firebase service account (ticket 38), or without the
`cryptography` library, push is off and logged, never an error.
**Why:** frontend team request C1: phones ring while the app is closed.
**Migrations:** api.0030_push_devices_and_settings (depends on
api.0029_sms_tester)
**API impact:** new `devices/` (POST, DELETE) and `push-settings/` (GET,
PUT, PATCH) under `/api/farmers/`, `/api/businesses/` and `/api/movers/`.
Mobile apps must add FCM, register the token after sign-in and remove it on
sign-out (MOBILE_API_CHANGELOG).
**Config/ops:** new env vars `PUSH_PROVIDER` (default `fcm` in production,
`fake` with DEBUG and in tests), `FCM_SERVICE_ACCOUNT_JSON` or
`FCM_SERVICE_ACCOUNT_FILE` (secret; ticket 38). Push also needs
`cryptography` added to requirements.txt (ticket 38). Nothing to do until
then: push stays off.
**Files:** shared/push.py, shared/fake_push.py, shared/fcm.py,
shared/push_api.py, shared/models.py, fth_backend/settings.py, the three
api_urls, render.yaml (comment), docs/adr/0010-push-notifications-through-one-port.md,
shared/test_push.py, shared/test_fcm.py.

### 2026-12-20 — Staff SMS tester while the fake provider is on (capstone ticket 29)
**What:** the **SMS tester** Staff page (`/dashboard/sms-tester/`, menu
group Accounts) and its JSON endpoints (`send/`, `texts/`): while
`SMS_PROVIDER=fake`, with `DEBUG` on or off, Staff with the new
permission `api.test_sms` (in no group) text the server as any phone,
handled exactly like the inbound webhook (`provider.parse_inbound`, then
`shared.sms_inbound.receive`), and read the latest Texts with Confirmation
Codes in full. The fake provider now also keeps the full text of every
Text it "sends" in `FAKE_SMS_TEXTS` (`FakeSmsText`, kept a day), which only
the tester and the DEBUG-only Fake SMS page read, so codes show across
gunicorn workers and cron processes; `SMS_MESSAGES` still masks every
code. The Fake SMS page reads that table instead of the in-process
`OUTBOX` and stays for local use. Every use is audited
(`SMS_TESTER_TEXTED` with the phone, `SMS_TESTER_READ`), never the text
or code. With a real provider, or SMS off, the tester and its menu item
are gone (404). ADR 0008 amended.
**Why:** the owner chooses the SMS provider later (grilling Q9); until
then the Render server is for testing only and Staff need to try two-way
SMS there (Q13, Q14).
**Migrations:** `api.0029_sms_tester` (the `FAKE_SMS_TEXTS` table; the
`test_sms` permission on `SmsMessage`), after `api.0028`.
**API impact:** Staff-only dashboard routes; no mobile-app change.
**Config/ops:** for test servers only: anyone granted `api.test_sms` can
act as any Farmer by text (README, ADMIN_GUIDE). Grant it in Django admin.
**Files:** `dashboard/sms_tester.py`, `dashboard/templates/dashboard/sms_tester.html`,
`dashboard/frame.py`, `dashboard/urls.py`, `shared/fake_sms.py`,
`shared/fake_sms_views.py`, `shared/models.py`, tests in
`dashboard/test_sms_tester.py` and `shared/test_sms.py`.

### 2026-12-20 — Ratings after delivery (capstone ticket 37)
**What:** after a v3 Order is Completed, each party rates the others within
7 Manila days (rate by the completion day plus 7): Buyer and Farmer rate
each other, and each rates the Mover, and it them, when a Mover carried the
Order. 1 to 5 stars with an optional comment (500 characters), or "No
opinion". A Rating stays hidden until both people answered each other or
the window closes, can be changed until then, and is fixed after. Comments
wait for Staff approval (ticket 39) and until then are shown to their
writer only. Averages of revealed Ratings with stars show from 3: on Buyer
v3 Listings (`farmer_rating`), the Farmer's v3 Orders (`buyer_rating`), Open
Deliveries (`buyer_rating`, `farmer_rating`) and a chosen Mover
(`mover.rating`). Each Rating keeps what its Order was about (the Trip's
Driver and Vehicle; the Farm, crop, Freshness at pickup and Pickup Date; the
drop-off, Pickup Date and paying on time) for the person rated and Staff
only. Completing an Order sends `order.rate_requested` to each party; it is
a Farmer SMS kind, on by default. A Ratings panel on each portal's Profile;
a Ratings list on the Staff Buyer, Farmer and Mover pages. A Rating never
makes a Strike, blocks anyone or changes an Order or Payout.
**Why:** frontend team request C3; owner grilling R1-R8, R12, R13, R16.
**Migrations:** businesses.0032_ratings (depends on api.0027_sms_only_accounts,
businesses.0031_order_open_to_shared_pickup)
**API impact:** new `ratings/to-give/`, `ratings/orders/<id>/`,
`PUT ratings/orders/<id>/<rated>/`, `ratings/received/`, `ratings/summary/`
under `/api/farmers/`, `/api/businesses/` and `/api/movers/`; new fields
above; new notification kind `order.rate_requested`; the Farmer's default
SMS kinds add it. Mobile apps must add the rating screens and must never
show the store review prompt near them (MOBILE_API_CHANGELOG).
**Config/ops:** none.
**Files:** businesses/ratings.py, businesses/ratings_api.py,
businesses/models.py, businesses/completion.py, businesses/order_flow.py,
businesses/orders_v3.py, farmers/orders_v3.py, movers/open_deliveries.py,
shared/notifications.py, shared/sms_notifications.py, shared/sms_catalogue.py,
shared/templates/shared/ratings.html, shared/static/shared/ratings.js,
dashboard/templates/dashboard/_ratings.html, the three api_urls and portal
dashboards, businesses/test_ratings.py, shared/test_ratings.js.

### 2026-12-20 — Shared pickup: the nudge and SHARE by text (capstone ticket 28)
**What:** the Shared pickup panel says "Orders open to shared pickup are
shown to Movers first, so yours may be picked up sooner." (never a
promise). After a Farmer accepts an Order a Mover carries, the Farmer of
that Order and of each nearby Open Delivery it now pools with gets
`order.shared_pickup_suggested` once per Order, unless they already said
yes (counts only, never which Farms; texted to SMS-only Farmers with "Reply
SHARE <order>"). New SMS Commands `SHARE <order>` and `NOSHARE <order>`,
each confirmed with a Confirmation Code, set the same flag as `PUT
v3/orders/<id>/shared-pickup/` through one rule
(`farmers/shared_pickup.set_shared_pickup`); the API's 409 cases are
replies. HELP lists them.
**Why:** grilling Q7, Q11, Q12: Farmers should learn, honestly, that saying
yes helps, and SMS-only Farmers need a way to say it.
**Migrations:** none
**API impact:** new notification kind `order.shared_pickup_suggested` and
SMS kind for Farmers; panel copy for the mobile app. See
farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** none
**Files:** farmers/shared_pickup.py, farmers/apps.py, farmers/orders_v3.py,
farmers/sms_commands.py, farmers/static/farmers/orders_web.js,
movers/consolidation_groups.py, shared/notifications.py,
shared/sms_catalogue.py, shared/sms_parser.py, shared/sms_notifications.py

### 2026-12-20 — SMS-only Farmers get every Order text (capstone ticket 27)
**What:** an SMS-only Account (a Farmer Staff registered for a keypad phone,
ticket 19) has every Farmer SMS kind on by default: proposed, withdrawn,
cancelled, chosen by a Mover, picked up, completed and Payout sent, plus
any kind added for Farmers later. Farmers with the app keep the two
defaults (`order.proposed`, `payout.sent`): defaults are now kept per role
(`SmsKind.defaults`). Farmers also get `order.picked_up` in the app when a
Mover picks their Order up, and may have it texted. The SMS setting stays
editable.
**Why:** grilling Q5: a Farmer with no app hears of its Orders only by
text.
**Migrations:** none (SMS-only Accounts keep `kinds` null, so they get the
new defaults at once).
**API impact:** Farmers get `order.picked_up`; `sms-settings/` offers it to
Farmers, and an SMS-only Account's `default_kinds` list every Farmer kind.
See farmers/MOBILE_API_CHANGELOG.md; no app change needed.
**Config/ops:** none
**Files:** shared/sms_notifications.py, shared/sms_settings_api.py,
businesses/order_flow.py, shared/test_sms_only_texts.py

### 2026-12-20 — Movers see which Orders fit their Vehicles (capstone ticket 34)
**What:** Open Deliveries (`GET /api/movers/open-deliveries/`), each
Consolidation Group (on its total kg) and each Delivery inside a group carry
`fits_vehicles`: the caller's Vehicles the load fits (at or under the weight
cap, as for a Trip), smallest cap first, with vehicle id, name, plate, cap
and the load's kg; removed Vehicles are left out. New Open Delivery filter
`fits_my_vehicles` (API, Mover portal "Vehicle fit", saved filters); with no
Vehicle it is a 400 with a message. A saved `fits_my_vehicles` also limits
`load.ready` to Ready Loads whose total fits one Vehicle. The Mover portal
says "Fits your Isuzu Elf: 820 kg of 1,000 kg" on groups and the open Open
Delivery, and the Vehicle form (and registration) says the Mover Manager
sets the cap and that it shows which Orders fit. New rule module
`movers/vehicle_fit.py`.
**Why:** frontend team request B4 and owner decision W1: the Mover Manager's
Vehicle caps, not a per-company "% load before dispatch", help Movers choose
Orders. Staff's Weight Threshold (ticket 11) is unchanged.
**Migrations:** none (saved filters are JSON on `MOVERS.open_delivery_filters`)
**API impact:** additive fields and filter; mobile app change needed: drop
its own per-company %, read `fits_vehicles` and `threshold_kg`, offer the
filter, add the Vehicle form copy (farmers/MOBILE_API_CHANGELOG.md)
**Config/ops:** none
**Files:** movers/vehicle_fit.py, movers/open_delivery_filters.py,
movers/open_deliveries.py, movers/consolidation_groups.py,
movers/ready_loads.py, movers/static/movers/dashboard.js,
movers/templates/movers/dashboard.html, movers/templates/movers/register.html,
movers/test_vehicle_fit.py, movers/test_open_delivery_filters.py,
movers/test_web.py, movers/test_dashboard.js

### 2026-12-20 — Suggested shelf life for Staff, with its source (capstone ticket 24)
**What:** the Crop types page shows, under each crop type's shelf life and
in its edit form, a suggested shelf life from a table kept in the code
(`farmers/shelf_life_reference.py`): room-temperature (no cold chain)
figures from primary sources, each with its temperature, conditions,
citation, URL and date checked. The range is in whole days, rounded down,
and its low end is marked the safer choice. Crops with only cold-storage
figures show "No room-temperature figure found" and those figures labelled
"In cold storage (…)", with no number suggested. Crop types match by name or
Crop Alias, case ignored. Nothing is filled in for Staff; no service is
called. New glossary term: Suggested shelf life.
**Why:** owner's grilling Q1 and Q15–Q18: Staff want a number with its
reason and source, without AI or a live service.
**Migrations:** none
**API impact:** none (Staff page only).
**Config/ops:** none.
**Files:** farmers/shelf_life_reference.py, dashboard/crop_types.py,
dashboard/templates/dashboard/crop_types.html,
dashboard/templates/dashboard/_shelf_life_suggestion.html,
dashboard/static/dashboard/orders_money.css, dashboard/ADMIN_GUIDE.md,
GLOSSARY.md.

### 2026-12-20 — Staff keep the Produce Categories (capstone ticket 25)
**What:** Produce Categories become a table (`PRODUCE_CATEGORIES`) instead
of ticket 05's four fixed choices. Fruit, vegetable, grain and legume are
seeded; `CROP_TYPES.category` is now a foreign key to the category's key
(same column, same values), and crop types named onion, garlic, ginger or
mushroom become vegetables. On the Crop types page Staff add, rename,
retire, bring back and (while no crop type uses it) delete a category, all
audited. A retired category takes no new Listings (Farmer API and SMS
`LIST`), is no longer offered for a crop type and can't be filtered by;
Listings already up stay. `GET crop-types/` and Buyer v3 Listings add
`category_name`; the Buyer `category` filter takes any active category; new
`GET /api/businesses/v3/produce-categories/`. The Farmer web Add crop picker
groups by the category names it is sent, and the Buyer web Marketplace
fills its Category filter from `v3/produce-categories/`.
**Why:** owner's grilling Q3 and Q10: Staff must be able to add categories,
and onion, garlic, ginger and mushroom are vegetables.
**Migrations:** farmers.0024_produce_categories (depends on
farmers.0023_grant_staff_monitoring_permission): creates the table, seeds
the four, drops the check `crop_type_category_supported`, alters
`CROP_TYPES.category` to the foreign key and moves the named crop types to
vegetable. Reversible: going back empties any other category into
`unmapped_category`.
**API impact:** yes, the mobile apps must stop hard-coding the four
categories; see farmers/MOBILE_API_CHANGELOG.md. `category` stays the key.
**Config/ops:** none. Permission is the page's, `farmers.manage_crop_types`.
**Files:** farmers/models.py, farmers/produce_categories.py,
farmers/marketplace.py, farmers/sms_commands.py,
farmers/static/farmers/farm_crops.js, dashboard/crop_types.py and its
templates, businesses/listing_filters.py, businesses/orders_v3.py,
businesses/api_urls.py, businesses/web_urls.py,
businesses/static/businesses/dashboard.js,
database_migrations/region_iii_crop_types_review_seed.sql.

### 2026-12-20 — Unsend a chat message (capstone ticket 36)
**What:** `DELETE {role}/conversations/{id}/messages/{message_id}/` lets the
sender unsend a message within `MESSAGE_UNSEND_MINUTES` (default 15) of
sending it, under every role's prefix (Farmer, Buyer, Mover). 403 for the
other person, 409 after the limit, 200 again for one already unsent. The
message gets `unsent_at` and is kept: both people get it with `unsent: true`,
an empty `body` and no `images`, its image route answers 404, and the
conversation list's `last_message` has `unsent` and no text. Message objects
add `unsent`, `unsent_at` and `unsend_until`. Staff's message report page
still shows the text and images, marked "Unsent by the sender", so a
reported message keeps its copy. The web portals' Messages offer Unsend
under one's own message until `unsend_until` (asked in the shared confirm)
and show "Message unsent". Rules in `shared/unsend.py`.
**Why:** frontend team request C2.
**Migrations:** api.0028_conversation_message_unsent_at
**API impact:** new endpoint and new message fields, additive; mobile apps
should add Unsend and show unsent messages (farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** optional `MESSAGE_UNSEND_MINUTES` (default `15`).
**Files:** shared/unsend.py, shared/conversations.py,
shared/conversation_urls.py, shared/models.py, fth_backend/settings.py,
dashboard/templates/dashboard/message_report_detail.html,
shared/static/shared/messages.{js,css}, shared/test_unsend.py,
shared/test_messages.js, API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md,
docs/ARCHITECTURE.md, GLOSSARY.md.

### 2026-12-20 — Farmer analytics count sales on the day they complete (capstone ticket 26)
**What:** in `GET /api/farmers/analytics/`, `kg_sold` and `revenue` count
each Completed Order in the range and month of its `completed_at` (Manila
days; the proposal day for an Order completed before `completed_at` was
recorded). Order counts, `orders_by_status` and `estimated_revenue` stay on
the proposal day. The answer adds `counted_on`, naming the date each figure
uses, and the "Your sales" card's hint says the same.
**Why:** an Order proposed in October and completed in January is a
January sale (owner, grilling Q2).
**Migrations:** none
**API impact:** changed figures and a new `counted_on` field; mobile apps
with an Analytics screen should say which day each figure counts on
(farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** none
**Files:** farmers/analytics.py, farmers/templates/farmers/dashboard.html,
farmers/static/farmers/analytics_web.js (comment), farmers/test_analytics.py,
farmers/test_registration_web.py.

### 2026-12-20 — Freshness names the last good day (capstone ticket 23)
**What:** every Freshness object adds `good_until`, the last good day (the
harvest's Philippine day plus the shelf life, less one): a 7-day harvest
from Dec 18 is good until Dec 24 and Past on Dec 25. The rule is unchanged
(7 days on sale), and so are `expires_at`, `level` and `days_left`.
`best_before` (the day after) stays, deprecated. Every portal says "Fresh ·
good until Thu, Dec 24" or "Past · was good until Thu, Dec 24"
(`fthFormat.freshness`); the Staff Listings page says "Fresh · good until
Thu, Dec 24 (3 days left)", and the Crop types page and the Admin guide
explain the last good day. No screen says "best before".
`farmers.freshness.best_before_for` is now `expires_at_for` (the old name
is kept).
**Why:** a "best before" day that was already the first day a harvest is
gone read as one more day on sale (owner, grilling Q1).
**Migrations:** none
**API impact:** additive: `good_until` on Farmer Listings, Buyer
`v3/listings/`, v3 Orders and Mover Deliveries. Mobile apps should show it
and stop reading `best_before` (farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** none
**Files:** farmers/freshness.py, shared/static/shared/format.js,
farmers/static/farmers/farm_crops.js, dashboard/monitoring.py,
dashboard/templates/dashboard/crop_types.html, dashboard/ADMIN_GUIDE.md,
farmers/models.py (comment), tests in farmers, businesses, dashboard and
shared.

### 2026-12-20 — Reference Prices per crop type for the price screen (capstone ticket 33)
**What:** each `GET /api/farmers/crop-types/` item adds `reference_price`
(all crop types' latest prices in one query), and new
`GET /api/farmers/crop-types/{id}/reference-price/` gives a crop type's
latest Reference Price; both use the same object as `listings/{id}/pricing/`
(ticket 03), or `null`. The Farms page's Add crop dialog shows the chosen
crop type's Reference Price under the crop picker.
**Why:** the app's price screen needs the Reference Price before a Listing
exists (frontend team request B3).
**Migrations:** none
**API impact:** new endpoint and a new field on `crop-types/`; mobile-app
change optional (show it on the new Listing's price screen).
**Config/ops:** none
**Files:** farmers/reference_prices.py, farmers/marketplace.py,
farmers/api_urls.py, farmers/static/farmers/farms_web.js,
farmers/templates/farmers/dashboard.html, farmers/test_reference_prices.py,
farmers/test_crop_types.py, farmers/test_farms_page.js

### 2026-12-20 — Editing a Farm's address keeps its crop calendars' pickup address (capstone ticket 30)
**What:** `PATCH /api/farmers/farms/{id}/` with an `address` now moves every
crop calendar of the Farm whose pickup address was the Farm's old address to
the new one, in the same transaction; a calendar with a pickup address of its
own is left alone. The address row is changed where it is when nothing else
references it; when something does (an Order's reservation, another Farm),
the Farm gets a new row and the old one stays. New management command
`repair_calendar_pickup_addresses [--dry-run|--apply]` moves calendars left
on an old Farm address before the fix, printing counts only and writing a
`CALENDAR_PICKUP_ADDRESS_REPAIRED` audit entry per calendar.
**Why:** the edit made a new address while the calendars kept the old one,
which may have no map pin, so ordering failed with "no map pin" even after
the Farmer added the pin (frontend team request A3).
**Migrations:** none
**API impact:** behaviour fix only; request and response unchanged. No
mobile-app change.
**Config/ops:** once after deploying, run
`python manage.py repair_calendar_pickup_addresses --dry-run`, then
`--apply` (ARCHITECTURE §20 item 28).
**Files:** farmers/farm_addresses.py, farmers/marketplace.py,
farmers/management/commands/repair_calendar_pickup_addresses.py,
farmers/test_farm_address_edit.py, farmers/test_marketplace.py,
dashboard/test_region3.py

### 2026-12-20 — Road distances between stops for the Mover app (capstone ticket 32)
**What:** `POST /api/movers/v3/road-matrix/` takes 2 to 25 stops (latitude,
longitude) and answers the road km and driving minutes between every pair
from `shared/routing.travel_matrix` (OpenRouteService, then OSRM), cached 7
days, with `estimate: true` and the OpenStreetMap attribution. `null` where
no road joins two stops; 503 when no router answers, never a straight-line
guess. Movers only, throttled per Mover Manager (`road_matrix`, 60/hour).
**Why:** frontend team request B7: the Mover app plans routes from
straight-line distance × a road factor.
**Migrations:** none
**API impact:** new endpoint, additive; optional app change
(farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** optional `THROTTLE_ROAD_MATRIX` (default `60/hour`).
**Files:** movers/road_matrix.py, movers/api_urls.py, shared/throttles.py,
fth_backend/settings.py, movers/test_road_matrix.py, API_GUIDE.md,
farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md.

### 2026-12-20 — The Mover app saves its own stop order on a Trip (capstone ticket 31)
**What:** `PUT /api/movers/v3/trips/{id}/stops/` saves the Mover's own pickup
order (`pickup_order_ids`, required) and drop-off order (`order_ids`,
optional) on a Planned v3 Trip of theirs. Each list must hold every Order on
the Trip once (400), the Trip must be Planned (409), and another Mover's Trip
is 404. A changed order drops any Suggested Stop Order and its minutes; the
order already stored changes nothing. Trip objects add `stop_order_source`
(`"suggested"` or `"mover"`), and `pickup_order_ids` is set for a Mover's
own pickup order too. A Delivery leaving a Trip now keeps the Mover's own
pickup order (only a suggestion is cleared). "Suggest stop order" still
replaces it, only when asked.
**Why:** frontend team request B6: the Mover app plans its own Farm
collection order and had nowhere to save it.
**Migrations:** none (whose order it is comes from `route_suggested_at`).
**API impact:** new endpoint and a new trip field, additive; optional app
change (farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** none
**Files:** movers/route_suggestion.py, movers/trips_v3.py, movers/operations.py,
movers/api_urls.py, movers/test_trip_stop_order.py, API_GUIDE.md,
farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, GLOSSARY.md.

### 2026-12-20 — The Fake SMS page shows texted Confirmation Codes (capstone ticket 16)
**What:** the development-only Fake SMS page shows each text the fake provider
sent as it was sent, Confirmation Code included, from the provider's
in-process record. `SMS_MESSAGES` still never stores a code (`YES ****`).
Texts sent before the server restarted show as logged.
**Why:** with the code masked, a demo could not reply `YES` to finish an SMS
Command.
**Migrations:** none
**API impact:** none (development page only; 404 unless DEBUG and the fake
provider).
**Config/ops:** none
**Files:** shared/fake_sms_views.py, shared/templates/shared/fake_sms.html,
shared/test_sms.py, API_GUIDE.md.

### 2026-12-20 — Staff monitoring of Listings and groups (capstone ticket 14)
**What:** two read-only Staff pages. **Listings** (`/dashboard/listings/`,
menu Produce): every Listing with Farm and Farmer, crop, stock, price,
Freshness, Preorder room and active or not, filtered by state, crop type,
province and search, 50 a page. **Consolidation**
(`/dashboard/consolidation/`, menu Orders): the Consolidation Groups
suggested now with Ready Load status and their Deliveries, then the groups
Movers chose that are still under way. New permission
`farmers.view_marketplace_monitoring`, granted to the Auditor and Support
editor groups.
**Why:** paper Objective Admin 2.
**Migrations:** farmers.0022_staff_monitoring_permission,
farmers.0023_grant_staff_monitoring_permission
**API impact:** none.
**Config/ops:** Staff in Auditor or Support editor see two new menu items.
**Files:** dashboard/monitoring.py, dashboard/templates/dashboard/
monitoring_listings.html, monitoring_consolidation.html,
_monitoring_deliveries.html, dashboard/urls.py, dashboard/frame.py,
farmers/models.py; tests dashboard/test_monitoring_pages.py,
dashboard/test_staff_access.py; dashboard/ADMIN_GUIDE.md,
docs/ARCHITECTURE.md

### 2026-12-20 — Group pooling for Farmers (capstone ticket 12)
**What:** a Farmer's Accepted, Mover-carried v3 Order adds `pooling`: how
many other Farms in the same town ship to the same drop-off area within one
window (3 days, or the shorter shelf life), their total kg and the date
span, as counts only (never names, Farms or places), or `null`. The Farmer
can say they are open to a shared pickup
(`PUT /api/farmers/v3/orders/{id}/shared-pickup/`, `open_to_shared_pickup`);
Consolidation Groups with such an Order are listed first and say so. The
Farmer portal's open Order shows a "Shared pickup" panel with the line and
the toggle.
**Why:** paper Objective Farmer 6 (group pooling).
**Migrations:** businesses.0031_order_open_to_shared_pickup
**API impact:** additive Farmer Order fields, one new Farmer endpoint, an
additive group field (see farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** none.
**Files:** businesses/models.py, movers/consolidation.py,
movers/consolidation_groups.py, farmers/orders_v3.py, farmers/api_urls.py,
farmers/static/farmers/orders_web.js, farmer_look.css; tests
movers/test_consolidation.py, farmers/test_group_pooling.py,
farmers/test_farmer_dashboard.js; API_GUIDE.md, docs/ARCHITECTURE.md,
GLOSSARY.md (Shared pickup)

### 2026-12-20 — Weight thresholds and Ready Loads (capstone ticket 11)
**What:** Staff set weight thresholds on a new page, Weight thresholds (menu
Orders, permission `logistics.manage_weight_thresholds`): the kg at which a
Consolidation Group is worth dispatching, per destination province, with a
default of 1,000 kg. Changes are confirmed and audited
(`WEIGHT_THRESHOLD_CREATED`, `_UPDATED`, `_DELETED`). Each group from
`GET /api/movers/open-deliveries/groups/` adds `threshold_kg`, `ready` and
`kg_to_threshold`. A group at or over its threshold is a Ready Load: Movers
whose saved Open Delivery filters it matches get one `load.ready`
notification per group (again only if the group's Orders change), sent after
a Farmer accepts a Mover-carried Order, a Delivery is given back, or Staff
change a threshold. The Mover portal marks Ready Loads and says how many kg
the others need; they can still be chosen.
**Why:** paper Objectives Logistics 3 (scheduled trucking with weight
thresholds) and Admin 3.
**Migrations:** logistics.0017_weight_thresholds_and_ready_loads (seeds the
1,000 kg default)
**API impact:** additive fields on the groups list; new notification kind
`load.ready` (see farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** grant `logistics.manage_weight_thresholds` to the Staff who
tune Ready Loads; review the 1,000 kg default.
**Files:** movers/models.py, movers/consolidation.py,
movers/consolidation_groups.py, movers/ready_loads.py, movers/releases.py,
businesses/order_flow.py, businesses/order_signals.py, movers/apps.py,
shared/notifications.py,
dashboard/weight_thresholds.py, dashboard/templates/dashboard/weight_thresholds.html,
dashboard/urls.py, dashboard/frame.py, dashboard/audit_entries.py,
movers/static/movers/dashboard.js, mover_look.css,
movers/templates/movers/dashboard.html, shared/static/shared/notifications.js;
tests movers/test_consolidation.py, movers/test_ready_loads.py,
dashboard/test_weight_thresholds_page.py, movers/test_dashboard.js;
API_GUIDE.md, docs/ARCHITECTURE.md, GLOSSARY.md (Weight Threshold, Ready
Load), dashboard/ADMIN_GUIDE.md

### 2026-12-20 — Consolidation Groups (capstone ticket 10)
**What:** Farm to Home suggests Consolidation Groups of Open Deliveries and
Movers choose them. `GET /api/movers/open-deliveries/groups/` lists groups of
two or more Open Deliveries with the same drop-off area (town and province,
or the same Business), pickups in one province, and Pickup Dates within 3
days or the shortest shelf life among their Crops if shorter, with total kg,
total Delivery Fees, areas, date span and `window_days`. Worked out from the
current Open Deliveries on every request, never stored. `POST
.../groups/choose/` with `order_ids` chooses them all or none (409 names the
Orders another Mover took first; 400 when they don't make one group), each
through the single `choose()`, and marks them with one
`DELIVERIES.chosen_group`. Buyer v3 Orders add `consolidated_with` (a
count). The Mover portal shows "Suggested group" cards with "Choose all"
above the single Open Deliveries; the Buyer's Order shows "Travels with N
other Orders to your area". Pickup Dates, Strikes and single choosing are
unchanged.
**Why:** paper Objectives Bulk Buyer 5 and Logistics 3; owner's decision
that consolidation is suggested, not imposed (spec Decisions).
**Migrations:** logistics.0016_delivery_chosen_as_a_group
**API impact:** two new Mover endpoints; additive `consolidated_with` on the
Buyer's v3 Order (see farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** none.
**Files:** movers/consolidation.py (the rule), movers/consolidation_groups.py,
movers/open_deliveries.py, movers/models.py, movers/api_urls.py,
businesses/orders_v3.py, movers/static/movers/dashboard.js,
mover_look.css, movers/templates/movers/dashboard.html,
shared/static/shared/orders_v3.js; tests movers/test_consolidation.py,
movers/test_consolidation_groups.py, movers/test_dashboard.js,
shared/test_orders_v3.js; docs/adr/0009, API_GUIDE.md, docs/ARCHITECTURE.md,
GLOSSARY.md (Consolidation Group)

### 2026-12-20 — SMS LIST refuses produce Farm to Home does not sell (capstone tickets 05, 17)
**What:** `LIST <crop> …` by text now replies "Not done: <crop> can't be
listed: Farm to Home sells fresh fruits, vegetables, grains and legumes only."
for a crop type with no category, before any Confirmation Code is sent. A
category removed between the code and `YES` gets the same reply. Before, the
merged code refused it only after `YES`, as "Something went wrong".
**Why:** ticket 05's supported-category rule reached SMS when tickets 05 and
17 were merged; the SMS Command had to turn it into a reply.
**Migrations:** none
**API impact:** none (SMS replies only).
**Config/ops:** none
**Files:** farmers/sms_commands.py, farmers/test_sms_listings.py.

### 2026-12-20 — Staff-assisted registration accepts neighbouring areas (capstone tickets 19, 22)
**What:** the Staff **Register a Farmer** page skips the Region III catalogue
check that Farmer V2 registration makes. Merging tickets 19 and 22 had made it
inherit the check (and need both map pins).
**Why:** ticket 22: a Farmer from a neighbouring area the catalogue does not
cover cannot register alone; Staff-assisted registration is their way in
(Delimitation 1), with Staff confirming the area.
**Migrations:** none
**API impact:** none (Staff page only).
**Config/ops:** none
**Files:** farmers/assisted_registration.py,
dashboard/test_assisted_registration.py, dashboard/ADMIN_GUIDE.md.

### 2026-12-20 — Buyer browse filters (capstone ticket 06)
**What:** `GET /api/businesses/v3/listings/` takes filters, checked by
`businesses/listing_filters.py`: `category` (fruit, vegetable, grain,
legume), `crop_type_id`, `province` and `municipality_city` (Region III
catalogue names, case ignored, matched on where the produce is collected, as
`farm_area`), `kind` (`available` or `preorder`), `min_kg` (stock, or for a
Preorder Listing the Preorder kg still open), `max_price` (Listing price per
kg), `harvest_from`/`harvest_to` (Preorder Listings whose harvesting window
overlaps the range; Listings with stock are left out) and `freshness`
(`fresh` only: the current harvest's estimated level), plus `sort`
(`price`, `-price`, `newest`, `harvest`: ready soonest). Filters combine
with AND; an empty value counts as not sent; a value that names nothing (an
unknown category, crop type, province or town, a town outside the province
asked for, `harvest_to` before `harvest_from`, harvest dates with
`kind=available`) is a 400 naming the parameter, never an empty list.
Pagination counts and pages the filtered list. Each item adds
`crop_type_id` and `category`. The Buyer web Marketplace sends them: search,
Crop, In stock or Preorder and Sort always shown, the rest (Category,
Province, Town or city, Farm, At least kg, Price per kg up to, Harvest from
and to, Fresh only, labelled an estimate) behind "Filters" with a count,
Apply and Clear all; a refused filter shows next to the filters. Search and
Farm still narrow in the browser.
**Why:** the paper's Bulk Buyer 2 (find produce by category, place, amount,
price, harvest and freshness).
**Migrations:** none.
**API impact:** additive; no mobile change needed. See
farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** none. `min_kg` (Preorder room) and `freshness` are worked
out in Python after the database filters, like Open Delivery's straight-line
km.
**Files:** businesses/listing_filters.py, businesses/orders_v3.py,
businesses/web_views.py, businesses/web_urls.py,
businesses/templates/businesses/dashboard.html,
businesses/static/businesses/dashboard.js,
businesses/static/businesses/buyer_look.css,
businesses/test_browse_filters.py, businesses/test_buyer_dashboard.js.

### 2026-12-20 — Staff-assisted registration and SMS VERIFY (capstone ticket 19)
**What:** a Staff dashboard page, **Register a Farmer**
(`/dashboard/register-farmer/`, permission `farmers.register_farmers`, in no
group), takes V2 registration's fields and the five documents (stored in R2
by the server) and makes an **SMS-only** Account: `SMS_SETTINGS.sms_only`
and `enabled` on, a random password nobody sees, a username made from the
phone when Staff leave it empty. The audit log's `CREATE` entry names the
Staff member (`registered_by: "Staff"`, `sms_only: true`). Review and the
mailed code are unchanged. The Farmer texts `VERIFY <code>` from the
registered phone; it runs `farmers/verification.verify_farmer_code`, now
shared with `POST /api/farmers/verify-code/`, under the same `code_account`
limit per phone, audited `SMS_VERIFY`.
**Why:** the paper's Farmer 1 and Admin 1: Farmers without smartphones.
**Migrations:** api.0027_sms_only_accounts, farmers.0021_staff_registers_farmers
**API impact:** none; `verify-code/` answers as before.

### 2026-12-20 — SMS Orders (capstone ticket 18)
**What:** Farmers can text `ACCEPT <order> <pickup date>` (`12/24` or
`2026-12-24`, Philippine time; a month/day takes the year nearest today),
`DECLINE <order> [reason]` and `PICKED <order>`, each confirmed with a
Confirmation Code and carried out by `businesses/order_flow.py` as in the
Farmer API. `ARRIVED` answers that Arrived needs the app (a photo). The
picked-up rule is now one service, `farmers/orders_v3.farmer_picked_up`,
used by `POST v3/orders/<id>/picked-up/` and `PICKED`; the past-date rule is
`order_flow.check_pickup_date`, used by `accept()` and `ACCEPT`.
**Why:** the paper's Objective 2: answering proposals by text.
**Migrations:** none
**API impact:** none. `picked-up/` answers as before.

### 2026-12-20 — SMS Listings, stock and expenses (capstone ticket 17)
**What:** Farmers can text `LIST <crop> <kg> <price> [F<farm>]`,
`STOCK <listing> <kg>`, `PRICE <listing> <price>`, `EXP <listing> <amount>
<what for>` (each confirmed with a Confirmation Code) and `SUGGEST <listing>`
(read-only, an estimate). The commands call the same services as the Farmer
API, now extracted in `farmers/marketplace.py`: `create_listing`,
`update_listing` and `add_expense`, and validate with the API's serializers.
Crops match a crop type's name or a Crop Alias that Staff keep on the new
**Crop names** dashboard page (`/dashboard/crop-names/`, permission
`farmers.manage_crop_aliases`, audited `CROP_ALIAS_ADDED`/`_REMOVED`).
**Why:** the paper's Objective 2: Listings and expenses by text.
**Migrations:** farmers.0020_crop_aliases
**API impact:** none; the Farmer Listing endpoints behave as before.

### 2026-12-20 — Inbound SMS, sender by phone, Confirmation Codes (capstone ticket 16)
**What:** `POST /api/sms/inbound/` receives texts from the SMS provider:
believed only with `X-SMS-Token` = `SMS_INBOUND_TOKEN` (constant time),
throttled per IP and per phone, handled once per provider message id, and
answered the same whoever sent it. The sender is the Account Verified with a
Verified phone matching the number; an unknown number gets one help text a
day. The SMS Command parser (`shared/sms_parser.py`) ignores case, extra
spaces and an optional leading `SMS_KEYWORD` (default `FTH`). Farmers can
send `HELP [command]`, `ORDERS` and `YES <code>`; Confirmation Codes
(`shared/sms_confirmations.py`) are 4 digits, 10 minutes, one use, same
phone, stored as a digest, and three wrong codes cancel them. Every inbound
text is audited (`SMS_COMMAND`, `SMS_FROM_UNKNOWN_NUMBER`, `SMS_THROTTLED`)
without the phone. The Fake SMS page can text the server as any phone.
**Why:** the paper's Objective 2: two-way SMS for Farmers on keypad phones.
**Migrations:** api.0026_sms_confirmations_and_inbound_ids
**API impact:** new `POST /api/sms/inbound/` (for the provider). No app change.
**Config/ops:** new `SMS_INBOUND_TOKEN`, `SMS_KEYWORD`, `SMS_TEXTS_PER_HOUR`,
`THROTTLE_SMS_INBOUND_IP`.
**Files:** shared/sms_inbound.py, shared/sms_parser.py,
shared/sms_confirmations.py, farmers/sms_commands.py, shared/sms_catalogue.py,
shared/fake_sms.py, shared/fake_sms_views.py, shared/models.py

### 2026-12-20 — SMS port and SMS notifications (capstone ticket 15, ADR 0008)
**What:** every SMS goes through one port, `shared/sms.py` (`send_message`),
with the provider chosen by `SMS_PROVIDER`: `fake` records texts and sends
nothing (the default with DEBUG on and in tests), empty turns SMS off (the
production default until ticket 20; skipped and logged, never an error).
Every text comes from one Message Catalogue (`shared/sms_catalogue.py`),
keyed by message id, English only for now; a new language is a new dict
there. Texts are at most 160 characters of plain ASCII: values are made
ASCII, free text is cut to fit, numbers never. A new notification channel,
`SmsChannel`, texts an Account's Verified phone the notification kinds it
chose (defaults per role: Order proposed, accepted, picked up, payment
requested, Payout sent), after commit; a failure is logged. Each Account has
an SMS Setting (on/off, language, kinds), off by default, in a new
`{role}/sms-settings/` endpoint and a "Text messages" panel on each portal's
Profile. Every text is logged in `SMS_MESSAGES`; the Fake SMS page
(`/api/sms/fake/`, DEBUG only) lists them. `payout.sent` notifications carry
`payout_id`. ADR 0008 records the SMS design.
**Why:** the paper's Objective 2: Farmers on keypad phones get Order updates
by text.
**Migrations:** api.0025_sms_messages_and_settings
**API impact:** new `GET/PUT/PATCH /api/{farmers,businesses,movers}/sms-settings/`;
`payout.sent` `data` adds `payout_id`. Additive; no app change needed.
**Config/ops:** new `SMS_PROVIDER` (leave empty in production for now);
`NOTIFICATION_CHANNELS` default adds `shared.sms_notifications.SmsChannel`.
**Files:** shared/sms.py, shared/fake_sms.py, shared/fake_sms_views.py,
shared/sms_catalogue.py, shared/sms_notifications.py,
shared/sms_settings_api.py, shared/models.py, portal templates,
docs/adr/0008-two-way-sms-through-one-port.md

### 2026-12-20 — Regional crop calendar (capstone ticket 08)
**What:** Staff keep a Regional Crop Calendar per crop type
(`/dashboard/crop-types/<id>/calendar/`, opened by the Calendar button on
Crop types, permission `farmers.manage_crop_types`): seasons by area, with
harvest months, optional planting and availability months, a note and a
source. Add, edit and delete are confirmed and audited
(`REGIONAL_SEASON_CREATED`, `_UPDATED`, `_DELETED`). New
`GET /api/farmers/crop-types/{id}/calendar/` gives the seasons with
ready-made sentences and a disclaimer; the Farms page shows them in the crop
calendar dialog. Buyer v3 Listings add `regional_season` on Preorder
Listings, shown on the Buyer's Preorder card. Informational only: a Farmer's
own calendar is unchanged and nothing is checked against it.
**Why:** paper Objectives Farmer 1 and Admin 3; production risk (Chapter II).
**Migrations:** farmers.0019_regional_crop_calendar
**API impact:** new Farmer endpoint; additive `regional_season` on
`GET /api/businesses/v3/listings/` (see farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** none. Staff enter the seasons; none are seeded.
**Files:** farmers/models.py, farmers/regional_calendar.py,
farmers/marketplace.py, farmers/api_urls.py, businesses/orders_v3.py,
dashboard/regional_calendar.py, dashboard/templates/dashboard/regional_calendar.html,
_regional_season_fields.html, crop_types.html, dashboard/urls.py,
farmers/templates/farmers/dashboard.html, farmers/static/farmers/farm_crops.js,
farms_web.js, farmer_look.css, businesses/static/businesses/dashboard.js; tests
farmers/test_regional_calendar.py, dashboard/test_regional_calendar_page.py,
farmers/test_farms_page.js, businesses/test_buyer_dashboard.js; API_GUIDE.md,
docs/ARCHITECTURE.md, GLOSSARY.md (Regional Crop Calendar),
dashboard/ADMIN_GUIDE.md

### 2026-12-20 — DA Reference Prices (capstone ticket 03)
**What:** Staff record Reference Prices per crop type on a new page,
Reference Prices (menu Produce, permission `farmers.manage_reference_prices`):
a low and high price per kg, the market or area, the date observed and the
source (for example DA Bantay Presyo, entered by hand). They can edit and
retire them; nothing is deleted, and replaced or retired prices are listed
under History. Each change is audited (`REFERENCE_PRICE_CREATED`, `_UPDATED`,
`_RETIRED`). The Farmer's pricing response adds `reference_price`
`{low, high, market, observed_on, source, is_old}` (or `null`): the latest one
for the Crop's type, old once observed more than 14 days ago. The Farms page
shows it beside the suggestion and in the Listing's form, "A reference, not a
set price."
**Why:** paper Objectives Farmer 4 and Admin 3; Farm to Home does not set or
enforce prices (Price Act, paper Chapter II).
**Migrations:** farmers.0018_reference_prices
**API impact:** additive `reference_price` on `GET`/`PATCH
/api/farmers/listings/{id}/pricing/` (see farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** new optional `REFERENCE_PRICE_OLD_AFTER_DAYS` (default 14).
Grant `farmers.manage_reference_prices` to the Staff who enter prices.
**Files:** farmers/models.py, farmers/reference_prices.py,
farmers/marketplace.py, fth_backend/settings.py, dashboard/reference_prices.py,
dashboard/templates/dashboard/reference_prices.html,
_reference_price_fields.html, dashboard/frame.py, dashboard/urls.py,
farmers/static/farmers/farm_crops.js, farms_web.js, farmer_look.css; tests
farmers/test_reference_prices.py, dashboard/test_reference_prices_page.py,
farmers/test_farms_page.js; API_GUIDE.md, docs/ARCHITECTURE.md, GLOSSARY.md
(Reference Price), dashboard/ADMIN_GUIDE.md

### 2026-12-20 — Shelf life and Freshness (capstone ticket 01)
**What:** Staff set each crop type's shelf life in days on the Crop types
page (blank: no Freshness; audited with the other crop-type fields). A
harvest starts when the Farmer enters stock for a Crop that has none, or
reports the Crop Stage harvesting or ready for delivery; it is set once per
harvest, and stock entered after the last harvest's stock ran out starts a
new one (`CROPS.stock_entered_at`). `expires_at` is 00:00 in Manila on the
best-before day (harvest day + shelf life). A `freshness` object
`{harvested_at, best_before, days_left, level}` (`fresh`, `use_soon` in the
last third of the shelf life, `past`) is on the Farmer's Listings, the
Buyer's `v3/listings/`, v3 Orders (Buyer and Farmer) and the Mover's Open and
chosen Deliveries. An Order keeps the Freshness of the harvest its stock was
held from (`ORDER_TERMS.harvested_at` / `expires_at`). Past-best-before Crops
stay out of `v3/listings/` as before. The Buyer's Listing cards, the
Farmer's Crop cards and every Order's details show it with "An estimate from
the harvest date and the crop's shelf life, not proof of quality."
**Why:** paper Objectives Farmer 5 and Buyer 4, Admin 3 (shelf-life values);
Delimitation 6 (estimates are labelled).
**Migrations:** farmers.0017_crop_stock_entered_at,
businesses.0030_order_freshness_of_held_stock
**API impact:** additive `freshness` field on the objects above (see
farmers/MOBILE_API_CHANGELOG.md). Apps must show the estimate wording.
**Config/ops:** set shelf lives on the Crop types page; crop types with none
show no Freshness. Crops harvested before this change have no harvest time
until their next harvest entry.
**Files:** farmers/freshness.py, farmers/models.py, farmers/marketplace.py,
businesses/models.py, businesses/order_flow.py, businesses/orders_v3.py,
movers/open_deliveries.py, dashboard/crop_types.py and templates,
shared/static/shared/format.js, orders_v3.js,
businesses/static/businesses/dashboard.js, buyer_look.css,
farmers/static/farmers/farm_crops.js, farms_web.js, farmer_look.css; tests
farmers/test_freshness.py, test_harvest_freshness.py,
businesses/test_freshness_v3.py, dashboard/test_produce_pages.py and the JS
tests; API_GUIDE.md, docs/ARCHITECTURE.md, GLOSSARY.md (Freshness)

### 2026-12-20 — Supported produce categories (capstone ticket 05)
**What:** `CROP_TYPES.category` is one of `fruit`, `vegetable`, `grain` or
`legume`, or empty (database check `crop_type_category_supported`), per the
paper's Delimitation 3. A data migration maps the old free-text values
(Fruit, Vegetable(s), Root Crop → vegetable, Grain, Cereal, Legume, Pulse;
case ignored) and keeps what it cannot map (Spice, Mushroom in the Region III
review seed) in `unmapped_category`, prints it, and leaves the category
empty. `GET crop-types/` returns `category` and lists only crop types with
one; `POST listings/` refuses a crop type with none. A new Staff page,
Crop types (menu Produce, permission `farmers.manage_crop_types`), lists
crop types, names those needing a category, and edits or adds them,
audited `CROP_TYPE_CREATED` / `CROP_TYPE_UPDATED`. The Farmer web portal's
Add crop picker groups crop types by category.
**Why:** the paper supports fresh fruits and vegetables, grains and legumes
only; the category was free text that nothing checked.
**Migrations:** farmers.0016_crop_type_categories
**API impact:** `GET /api/farmers/crop-types/` adds `category` and leaves
out crop types with none; `POST /api/farmers/listings/` can answer `400`
"<name> can't be listed: Farm to Home sells fresh fruits, vegetables, grains
and legumes only." Mobile app: group the picker by category (see
farmers/MOBILE_API_CHANGELOG.md).
**Config/ops:** after deploying, open Crop types and choose a category for
each crop type the notice names; grant `farmers.manage_crop_types` to the
Staff who keep crop types. The SQL seeds use the new category values.
**Files:** farmers/models.py, farmers/migrations/0016_crop_type_categories.py,
farmers/marketplace.py, farmers/test_crop_types.py, dashboard/crop_types.py,
dashboard/templates/dashboard/crop_types.html, _crop_type_fields.html,
dashboard/frame.py, dashboard/urls.py, dashboard/test_produce_pages.py,
farmers/static/farmers/farm_crops.js, farms_web.js, test_farms_page.js,
database_migrations/*seed*.sql, tools/demo/seed.py, API_GUIDE.md,
farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, GLOSSARY.md,
dashboard/ADMIN_GUIDE.md

### 2026-12-20 — Propose to several Farms at once (capstone ticket 07)
**What:** `POST /api/businesses/v3/orders/batch/` takes 1 to 20 items, each
the body of `POST v3/orders/` with its own idempotency key, and proposes one
v3 Order per item in one transaction: all or nothing, with each item's error
reported in its place (status: the failed items' common status, else 400).
Every single-proposal rule applies, the Overdue and Unpaid blocks included;
replaying the same items returns the same Orders. The Buyer web Propose
dialog gets "Add to selection"; "Your selection" on the Marketplace quotes
each item, shows the total and proposes them all, keeping the body for
Retry when the outcome is unknown. The Order model does not change.
**Why:** the paper's Bulk Buyer 2 (selection from one or more Farmers).
**Migrations:** none
**API impact:** new endpoint; Buyer apps may add a selection
(MOBILE_API_CHANGELOG). `flow_error_body()` now builds single-proposal
errors too (same shapes as before).
**Config/ops:** none
**Files:** businesses/orders_v3.py, businesses/api_urls.py,
businesses/test_orders_batch.py, businesses/static/businesses/dashboard.js,
businesses/templates/businesses/dashboard.html,
businesses/static/businesses/buyer_look.css, businesses/test_buyer_basket.js,
API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md

### 2026-12-20 — Farmer analytics (capstone ticket 04)
**What:** `GET /api/farmers/analytics/?from=&to=` (default the last 90
Philippine days, at most 366) gives the Farmer's active Listings and, over
their v3 Orders proposed in the range (deleted ones left out): Orders by
status, kg sold and revenue from Completed Orders (produce at the Agreed
Price less the Farmer's Problem shortfall: the Payout amount), estimated
revenue from Accepted, Picked Up and Arrived Orders, and the same for
Preorders; in total, per Crop and per month. Rounded half-up per Order. The
Farmer web Home gets "Your sales": totals, a revenue column per month, the
months as a table, and a table per Crop.
**Why:** the paper's Farmer 8 (basic analytics).
**Migrations:** none
**API impact:** new read-only endpoint; mobile app may add an Analytics
screen (MOBILE_API_CHANGELOG).
**Config/ops:** none
**Files:** farmers/analytics.py, farmers/api_urls.py, farmers/test_analytics.py,
farmers/static/farmers/analytics_web.js, farmers/test_farmer_analytics.js,
farmers/templates/farmers/dashboard.html, farmers/static/farmers/farmer_look.css,
farmers/test_registration_web.py, API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md,
docs/ARCHITECTURE.md

### 2026-12-20 — Farmer registration checks Region III addresses (capstone ticket 22)
**What:** `POST /api/farmers/v2/register/` checks the residence and the Farm
address with `check_address`, as `v2/farms/` and Buyer and Mover V2
registration do: the province, city or municipality and barangay are in the
Region III catalogue, the map pin is inside Region III and in that barangay,
and the postal code fits the city. Errors are keyed `personal_address` and
`farm_address` (both reported together) and are checked before the uploads
are read. Both addresses are built by `residence_address()` /
`farm_address()` in farmers/registration.py, which V1 also uses, so the
checked address is the stored one. V1 `register/` stays unchecked.
**Why:** the paper's Delimitation 1 (Region III and neighbouring areas only);
Farmer V2 registration was the one way in that skipped the check.
**Migrations:** none
**API impact:** `v2/register/` can now answer 400 with `personal_address` /
`farm_address`; both pins are needed. Mobile app: use the Region III pickers
and pin for both addresses (MOBILE_API_CHANGELOG). The Farmer web
registration already checked the addresses first and shows these errors at
each address's pin.
**Config/ops:** none
**Files:** farmers/registration.py, farmers/registration_v2.py,
farmers/test_registration_v2_region.py, farmers/test_registration_v2_rules.py,
shared/test_registration.js, API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md,
docs/ARCHITECTURE.md

### 2026-12-20 — Suggested Stop Order for v3 Trips (capstone ticket 13, ADR 0007)
**What:** the server can suggest a Planned v3 Trip's stop order: every pickup
first, ending at the Farm nearest the drop-offs, then the drop-offs in order
of travel time. `shared/routing.travel_matrix` asks OpenRouteService
`matrix`, else OSRM `table` (same sources and order as road distance; at most
100 places; cached 7 days; never guessed). `movers/stop_order.py` (pure)
chains nearest neighbours and improves with 2-opt and single-stop moves from
several starts, deterministically. `movers/route_suggestion.py` stores
`pickup_sequence`, `dropoff_sequence`, `pickup_minutes`, `dropoff_minutes`
on the manifests and `route_km`, `route_minutes`, `route_suggested_at` on the
Trip; a Delivery leaving the Trip clears it. After the first pickup, stop ETAs
follow the route. When no router answers, the Mover's order is kept and the
answer says why. The Mover's Trip card gains "Suggest stop order", the pickup
order and the route's km and time, labelled a suggestion. The demo stand-in
answers matrix requests.
**Why:** the paper's Logistics 4 objective (multi-stop route optimization).
**Migrations:** logistics.0015_suggested_stop_order
**API impact:** `POST /api/movers/v3/trips/` takes `optimize`; new
`POST /api/movers/v3/trips/{id}/optimize/`; both add `optimized` and
`optimize_detail`. Trip objects add `pickup_order_ids`, `route` and
`stops[].pickup_sequence`. Mobile app: optional.
**Config/ops:** optional `OPENROUTESERVICE_MATRIX_URL` (defaults to
OpenRouteService's own). Nothing to set otherwise.
**Files:** shared/routing.py, movers/stop_order.py, movers/route_suggestion.py,
movers/trips_v3.py, movers/operations.py, movers/trip_progress.py,
movers/models.py, movers/api_urls.py, movers/static/movers/fleet.js,
movers/static/movers/dashboard.js, fth_backend/settings.py,
tools/demo/serve.py, tools/demo/safety.py, docs/adr/0007, tests.

### 2026-12-20 — ETA from road travel time (capstone ticket 02)
**What:** road routing returns the travel time with the distance
(`shared/routing.road_route` → `RoadRoute(distance_km, travel_minutes)`:
OpenRouteService `summary.duration`, OSRM `routes[0].duration`, whole minutes
rounded up; the 7-day cache keeps both). The time is stored as
`ORDER_TERMS.travel_minutes` with `distance_km` at proposal and fixed with
it. v3 Orders (Buyer and Farmer) and the Mover's Open and chosen Deliveries
gain `travel_minutes` and `eta` (`businesses/eta.py`): Accepted → "arrives the
same day" as the Pickup Date, with no clock time; Picked Up →
`picked_up_at + travel_minutes`; `null` otherwise or without a travel time.
Trips gain `stops` (each drop-off with its ETA) and `eta_is_estimate`; a Trip
with no typed ETA defaults to the last stop's clock-time ETA. The portals
show an "ETA" row on every Order and stop, always labelled "estimate"
(`ordersV3.etaText`, `fthFormat.duration`). The demo's road stand-in answers
a duration (40 km/h on 1.3× the straight line).
**Why:** the paper's Farmer 5 and Bulk Buyer 4 objectives (an ETA), labelled
as an estimate per Delimitation 6.
**Migrations:** businesses.0029_order_travel_minutes
**API impact:** additive: `travel_minutes` on the quote, v3 Orders and
Deliveries; `eta` on v3 Orders and Deliveries; `stops` and `eta_is_estimate`
on Trips; a Trip's `eta` may now be the estimate. Mobile app: optional; label
the ETA an estimate.
**Config/ops:** none. Orders quoted before this change show no ETA.
**Files:** shared/routing.py, businesses/eta.py, businesses/delivery_fees.py,
businesses/order_flow.py, businesses/orders_v3.py, movers/operations.py,
movers/open_deliveries.py, movers/releases.py, shared/static/shared/format.js,
shared/static/shared/orders_v3.js, movers/static/movers/fleet.js,
movers/static/movers/dashboard.js, tools/demo/serve.py, tests.

### 2026-12-20 — Open Delivery filters and saved defaults (capstone ticket 09)
**What:** `GET /api/movers/open-deliveries/` takes filters, checked by
`movers/open_delivery_filters.py`: `max_km` (road distance),
`max_km_to_pickup` and `max_km_from_dropoff` (straight-line km from the
Mover's registered address to the pickup and drop-off map pins; a Delivery
without a pin at that end is left out), `pickup_from`/`pickup_to`,
`min_kg`/`max_kg`, `min_lead_days`/`max_lead_days` (days from today in
Manila to the Pickup Date) and `sort` (`pickup_date`, `fee`, `fee_per_km`,
`weight`, `distance`, `-` for descending). A refused filter is a 400 naming
it; a Mover whose address has no map pin is told why for the two
straight-line filters. `GET`/`PUT /api/movers/open-deliveries/filters/`
reads and replaces the Mover's saved defaults (`Mover.open_delivery_filters`).
The Mover web Open Deliveries page shows Sort and Pickup within, the rest
behind "Filters", with Apply, Save as my defaults and Clear all, and starts
from the saved defaults.
**Why:** the paper's Logistics 2 (Movers filter jobs by distance, date,
weight and lead time).
**Migrations:** logistics.0014_mover_saved_open_delivery_filters (adds
`MOVERS.open_delivery_filters`, JSON, default `{}`).
**API impact:** additive; no mobile change needed. See
farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** none. No router is asked for a filter: straight-line km are
worked out on the server (ADR 0003 still holds for fees).
**Files:** movers/open_delivery_filters.py, movers/open_deliveries.py,
movers/api_urls.py, movers/models.py, movers/templates/movers/dashboard.html,
movers/static/movers/dashboard.js, movers/static/movers/mover_look.css,
movers/test_open_delivery_filters.py, movers/test_straight_line.py,
movers/test_dashboard.js, movers/test_web.py.

### 2026-12-18 — OSRM is a second source of road distance (ADR 0006)
**What:** road distance comes from the sources in `ROUTING_PROVIDERS`, asked
in order: OpenRouteService (when `OPENROUTESERVICE_API_KEY` is set), then
OSRM at `OSRM_URL` (default the public server, router.project-osrm.org). A
source with no key or URL is skipped; one that is down or refusing is logged
as a warning and the next is asked. "No road route" from any source ends the
search. OSRM requests limit snapping to 350 m per pin, as OpenRouteService
does, so a pin far from a road is refused rather than routed from a distant
road. Distances are still never guessed.
**Why:** OpenRouteService was down, and with no key set no Delivery could be
quoted at all.
**Migrations:** none
**API impact:** none. The same 400 and 503 messages; Delivery quotes now work
without an OpenRouteService key. Distances from OSRM may differ by a few
percent from OpenRouteService's; an accepted Order keeps its stored distance.
**Config/ops:** new optional `ROUTING_PROVIDERS` (default
`openrouteservice,osrm`) and `OSRM_URL` (default the public OSRM server; empty
turns it off; empty under `manage.py test`). `OPENROUTESERVICE_API_KEY` is no
longer required. The demo sets `ROUTING_PROVIDERS=openrouteservice` so it never
asks a real router.
**Files:** shared/routing.py, shared/test_routing.py, fth_backend/settings.py,
tools/demo/safety.py, tools/demo/test_safety.py,
docs/adr/0006-osrm-as-a-second-road-distance-source.md, docs/adr/0003-…,
docs/ARCHITECTURE.md, docs/WALKTHROUGH.md, README.md, API_GUIDE.md,
dashboard/ADMIN_GUIDE.md, render.yaml

### 2026-12-18 — `fth-web-v3` is the server branch
**What:** branch `fth-web-v3`, created from `ui-refresh` at `e5e7b24`, holds
everything so far and is the branch the server deploys from. CI runs on its
pushes.
**Why:** the owner moves the server to one named branch, following
`fth-web` and `fth-web-v2`.
**Migrations:** none
**API impact:** none
**Config/ops:** point the Render services (or the Blueprint, when adopted)
at `fth-web-v3`.
**Files:** .github/workflows/ci.yml, docs/ARCHITECTURE.md

### 2026-12-18 — CI checks the working branch and the browser flows; the deploy as code (ops safety ticket 03)
**What:**
- CI also runs on pushes to `ui-refresh`.
- A second CI job, `browser-flows`, runs the demo browser check headless:
  PostgreSQL service, `tools/demo/requirements.txt`, Playwright Chromium
  (`--with-deps`), `npm ci`, `tools.demo reset`, `serve` in the background,
  a wait until the site answers, then the 21 flows. Failed flows' screenshots
  and the server log are uploaded as the `flow-failures` artifact.
- The flows wait for conditions instead of most fixed sleeps (network quiet
  after a page load, the Trip dialog closing, the Order's state in the API,
  the dialog text the check reads). What each flow checks is unchanged. The
  six sleeps after Staff form posts stay.
- `render.yaml`, a Render Blueprint: the web service (build: requirements,
  `collectstatic`, `npm ci`, `prepare_simulator_assets`; pre-deploy
  `migrate`; start `gunicorn fth_backend.wsgi:application`) and the two cron
  jobs (`process_order_deadlines` every 15 minutes, `run_daily_maintenance`
  daily). Every variable is `sync: false`; names, plans, regions,
  `PYTHON_VERSION` and the daily time are marked for the owner.
- `tools/test_deploy_config.py` checks both files.
**Why:** CI ignored the working branch and the browser flows ran only by hand;
the deploy existed only in Render's settings (ops safety review, 2026-12-18).
**Migrations:** none
**API impact:** none
**Config/ops:** render.yaml does nothing until the owner connects it as a
Blueprint; follow "Adopting the Blueprint" in ARCHITECTURE §3 so the existing
hand-made services are updated, not duplicated. `pyyaml` added to
`requirements-dev.txt` (for the test).
**Files:** `.github/workflows/ci.yml`, `render.yaml`, `tools/demo/flows.py`,
`tools/demo/browser.py`, `tools/test_deploy_config.py`,
`requirements-dev.txt`, `README.md`, `tools/demo/README.md`,
`docs/ARCHITECTURE.md`

### 2026-12-18 — Staff deny by default; a refresh token works once (ops-safety ticket 02)
**What:**
- Staff access is deny by default (owner's decision, 2026-12-18): an active
  Staff account that is not a superuser gets only the dashboard permissions its
  groups (or direct grants) give it. Before, Staff with no group had every
  permission. Superusers are unchanged. Such an account can still sign in; its
  Needs attention home says "You have no Staff permissions yet" and to ask an
  administrator, and its menu has only that page. Other Staff pages answer 403.
- New `python manage.py list_ungrouped_staff`: active, non-superuser Staff with
  no group and no direct permission.
- Refresh tokens: a new test refreshes with each role's token and then tries
  the old one; it was already refused (401) for Farmers, Buyers and Movers,
  through `FARMER_REVOKED_REFRESH_TOKENS`. The misleading
  `BLACKLIST_AFTER_ROTATION` setting (simplejwt's blacklist app is not
  installed, and only the Farmer refresh read it) is removed; the Farmer
  refresh now always retires the old token, like the other two roles.
**Why:** Architecture review of 2026-12-18 (risk register): a new Staff
account had full access, including Payouts and Marketplace Orders, until
someone remembered to put it in a group.
**Migrations:** none
**API impact:** none for the apps. Staff-session API routes refuse Staff with
no group (403).
**Config/ops:** before deploying, run `python manage.py list_ungrouped_staff`
in production and put every listed account in a group.
**Files:** dashboard/permissions.py, dashboard/attention.py,
dashboard/templates/dashboard/needs_attention.html,
dashboard/management/commands/list_ungrouped_staff.py,
dashboard/test_staff_access.py, shared/test_token_rotation.py,
farmers/serializers.py, fth_backend/settings.py, tools/demo/test_seed.py,
dashboard/ADMIN_GUIDE.md, docs/ARCHITECTURE.md, API_GUIDE.md,
CODEBASE_GUIDE.md, README.md

### 2026-12-18 — The deadline job fails safe and visibly; logging and a real health check (ops-safety ticket 01)
**What:**
- `process_order_deadlines` runs all seven sweeps even if one raises, logs
  each failure with its traceback, still prints the other sweeps' summary
  lines, and ends with `CommandError: N of 7 deadline sweeps failed: ...`
  (exit code 1) so Render marks the run failed. A clean run ends with
  `All 7 deadline sweeps ran.` Before, the first error stopped every later
  sweep (Payouts included) with nothing in the logs.
- `run_daily_maintenance` logs a failed step with its traceback (it already
  carried on and exited non-zero).
- `LOGGING`: one console handler to stderr; the app loggers and `django` at
  `LOG_LEVEL` (default INFO), other libraries at WARNING. Notification,
  gateway, Payout and storage failures, and Django's 500 tracebacks, now
  reach Render's logs (before, only WARNING and up reached stderr through
  Python's fallback, without logger names, and 500s not at all).
- Health check `GET /`: checks the database (`SELECT 1`) and the cache table;
  503 `{"message": "FTH API is unavailable."}` when either fails, the cause
  only in the log.
**Why:** Architecture review 2026-12-18, risk register 1 and 3: the system's
correctness depends on the 15-minute job, which stopped at its first error and
failed invisibly; there was no logging configuration or real health check.
**Migrations:** none
**API impact:** `GET /` can now return 503 (same JSON shape, a different
message). No mobile-app change.
**Config/ops:** new optional `LOG_LEVEL`. A failed deadline or maintenance run
now shows as failed in Render's cron history; its traceback is in the job's
logs. A health check on `/` (Render's, if pointed there) now fails when the database or cache table is down.
**Files:** businesses/management/commands/process_order_deadlines.py,
shared/management/commands/run_daily_maintenance.py, shared/views.py,
fth_backend/settings.py, businesses/test_deadline_sweeps.py,
shared/test_operations.py, shared/tests.py (health test moved),
dashboard/ADMIN_GUIDE.md.

### 2026-12-18 — Consistency gaps after the final check (UI refresh ticket 18)
**What:** The four portals read as one product.
- Colour by viewer (owner's decision): Arrived is green for the Mover and
  amber for the Buyer, Farmer and Staff; Closed as Unpaid is red for the
  Buyer and Staff, grey for the Farmer and Mover (Order view-model, so also
  Notifications and Trip stops; Staff already matched and is now tested).
- The Farmer's `tone-you` badges ("Accept or decline") are darker and
  outlined on white, so only "done" is a filled light green badge.
- Profiles: "Not set" for an empty value in every portal and on Staff pages
  (was "Not on file" / "Not given"); the Mover's Strikes are a badge and
  red-edged items like the Buyer's; Sign out is the same full-width button
  at the end of a phone's Profile and hidden on a computer (the Mover's
  showed twice); Farmer Profile has a lead and shows the phone number once.
- Farmer and Mover phones get the Buyer's bell with the unread count in the
  top bar (now drawn by the shared frame, `Frame.bell`).
- Staff sign-in has the show-password button.
- Staff tables centre cell text with their buttons; an Account page's fact
  card no longer draws a line under its last row; "Recent Buyer/Mover
  Strikes" fold away with a chevron like "How this works"; Order History
  shows nothing for an empty note and writes "Picked up" (also in the
  status badge and filter).
- Words: "Add to a Trip" on the button and the badge; "Older Deliveries".
- Mover Trip cards line up their facts with or without a Pickup Date; Farmer
  Home cards no longer stretch to their neighbour; Mover Vehicles/Drivers
  cards in a row and Marketplace cards are the same height, buttons at the
  foot (Growing photos now sit above the buttons).
- Follow-ups from tickets 19 and 20: `strike.reviewed` notifications show a
  flag icon; the history note "Collected by the Buyer" reads "Collected by
  Reyes Grocery" (or "You collected it" for the Buyer), also for stored
  notes; the Farmer's Payout line, accept wording and Order dialogs, and the
  Mover's Picked up / Arrived words name the Buyer and Farmer
  (`ordersV3.party`); on a phone an Order notification's text is cut to two
  lines and loses its chevron (its details say the rest).
**Why:** Ticket 18's screenshot pass found each of these making the portals
feel less like one product.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** shared/static/shared/{orders_v3.js,look.css,notifications.js,notifications.css},
shared/look.py, shared/templates/shared/{frame.html,_password_input.html},
businesses/, farmers/, movers/ portal templates, JS and CSS,
dashboard/marketplace_order_views.py, dashboard/templatetags/staff_look.py,
dashboard/templates/dashboard/*.html, dashboard/static/dashboard/*.css,
tools/demo/flows.py, tests alongside.

### 2026-12-18 — Real names and Order details in Notifications and Orders (UI refresh ticket 19)
**What:** Notifications and the Orders pages name people instead of roles.
A Farmer is "Ana Dela Cruz of Dela Cruz Farm" (or "Ana Dela Cruz" where the
Farm is named anyway), a Buyer their Business name, a Mover its name;
missing names fall back to the Farm, then the role word, never a username
(`businesses/party_names.py`). Every v3 Order notification text that spoke
of another party now names it, e.g. the Buyer's "Order #12 accepted" became
"Ana Dela Cruz of Dela Cruz Farm accepted your order of 20.00 kg of Tomato",
the Farmer's "New order proposal: 20.00 kg of Tomato" became "Reyes Grocery
proposed an order of 20.00 kg of Tomato", and the Mover's "The Buyer
withdrew…" became "Reyes Grocery withdrew their order of 5.00 kg of
Tomato". "New message from" names the sender the same way, no longer by
username. The notification API attaches the Order each notification is
about, as the reader's own Orders API shows it now (`order`), and the
Notifications page shows under it the Order's stage as a label and two
short lines: money and Pickup Date; Farm, place and travel. The Orders
pages name people in headlines ("Waiting for Ana"), next steps, "How it
travels", the Timeline ("Accepted · Ana Dela Cruz"; the reader's own steps
read "You") and the message buttons ("Message Ana").
**Why:** the owner wants the app to feel more human, especially for Buyers;
an old notification should show where its Order stands today.
**Migrations:** none.
**API impact:** additive, read-only fields. Notifications gain `order`
(object or null). v3 Orders (Buyer and Farmer) gain `farm_area`,
`farmer_name`, `farmer_first_name`; the Farmer's also `buyer_name`. The
Mover's `v3/deliveries/` items gain `farm_name`, `farmer_name`,
`farmer_first_name`, `buyer_name` (Open Deliveries name nobody). Mobile
apps that show notification text get the new wording with no change.
**Config/ops:** none.
**Files:** `businesses/party_names.py` (new), `shared/notification_api.py`,
`shared/notifications.py`, `businesses/{order_flow,completion,cancellation,lapses,problems,payment_window,orders_v3}.py`,
`farmers/orders_v3.py`, `movers/{open_deliveries,releases}.py`, the three
`api_urls.py`, `shared/static/shared/{orders_v3,notifications}.js`,
`notifications.css`, `orders_list.css` (the crop keeps 9rem beside a long
headline), the three portals' Orders scripts; tests
`businesses/test_party_names.py`, `shared/test_party_names.js`.

### 2026-12-18 — Strike next steps and Strike Reviews (UI refresh ticket 20)
**What:** Each Buyer Strike now says what to do next, per reason, on the
Buyer's Profile and at the end of the notification that gives it (late
payment, lapsed Buyer Pickup, Staff cancellation), with the offer of a
review; an Unpaid block says to contact Farm to Home (with `CONTACT_PHONE`
/ `CONTACT_EMAIL`). A Buyer may ask for one **Strike Review** per Strike,
within 30 days, with a reason (max 500 characters). Open reviews are a new
"Strike Reviews" queue on Needs attention, a new Staff page under Accounts,
and appear beside the Strike on the Buyer's Staff page. Staff with the new
`businesses.review_strikes` permission remove the Strike (it stops counting
everywhere: the Buyer's count, the Buyer's record Farmers and Movers see,
Staff counts; Staff still see it marked removed with who and when) or keep
it with a reply. Audited (`BUYER_STRIKE_REMOVED_AFTER_REVIEW` /
`BUYER_STRIKE_KEPT_AFTER_REVIEW`); the Buyer is notified in the app and by
email (`strike.reviewed`) and sees the state on the Strike. The demo seed
gives `demo_buyer2` a late-withdrawal Strike. Mover Strikes have no review
yet.
**Why:** Owner, 2026-12-18: a Buyer who gets a Strike should understand the
mistake and have a chance to right it.
**Migrations:** businesses.0028_strike_review (`BUYER_STRIKES.removed_at`,
`removed_by`; new `STRIKE_REVIEWS`; `review_strikes` permission).
**API impact:** `GET /api/businesses/strikes/` adds `next_step`, `removed`,
`review`, `can_ask_review`, `review_until` on each Strike and `next_step` on
each Unpaid block; `count` leaves out removed Strikes. New
`POST /api/businesses/strikes/<id>/review/` `{reason}` (201; 400 / 404 /
409 refusals). `buyer_record.strikes` leaves out removed Strikes.
**Config/ops:** give the Staff who judge Strikes `businesses.review_strikes`
(ungrouped Staff and superusers already have it).
**Files:** businesses/strike_review.py, businesses/standing.py,
businesses/models.py, businesses/buyer_record.py, businesses/payment_window.py,
businesses/lapses.py, businesses/cancellation.py, dashboard/strike_reviews.py,
dashboard/attention.py, dashboard/frame.py, dashboard/account_pages.py,
dashboard/audit_entries.py, dashboard/marketplace_orders.py, Staff and Buyer
templates, businesses/static/businesses/dashboard.js, tools/demo/seed.py.

### 2026-12-18 — Fingerprinted static files (UI refresh ticket 22)
**What:** Production static storage is now
`whitenoise.storage.CompressedManifestStaticFilesStorage` (was
`CompressedStaticFilesStorage`): `{% static %}` links `name.<hash>.js`,
which WhiteNoise serves `max-age=315360000, public, immutable`, so a deploy
can never leave a browser on an old script. In development
`whitenoise.runserver_nostatic` hands static files from runserver (and the
demo) to WhiteNoise, which sends `max-age=0` with DEBUG on, so the browser
revalidates every load. `manage.py test` keeps the plain storage (`TESTING`),
because the test runner forces DEBUG off and has no manifest.
**Why:** Static responses had only `Last-Modified`, no `Cache-Control`, and
names never changed, so browsers reused stale files heuristically. The
owner's browser kept the pre-refresh `farmers/login_web.js` and Farmer
sign-in failed with "Something went wrong reaching the server" before any
request reached the server. Every user would hit this after each deploy.
**Migrations:** none
**API impact:** none. Static URLs change on every deploy that changes a
file; the unhashed names still work (served with `max-age=60`).
**Config/ops:** `python manage.py collectstatic --noinput` in the Render
build is now **required** (it already ran there): without the manifest every
page returns a 500. It also fails the build if a CSS `url()` or
`sourceMappingURL` names a missing file.
**Files:** `fth_backend/settings.py`, `shared/test_static_files.py` (new),
`docs/ARCHITECTURE.md` (Deployment, "Static files"), `dashboard/ADMIN_GUIDE.md`.

### 2026-12-18 — The server's days are Manila days (UI refresh ticket 20)
**What:** `TIME_ZONE` is `Asia/Manila` (was UTC; `USE_TZ` stays on). Lapses
and Pickup Date checks now turn over at Manila midnight, not 08:00
Philippine time: "Pickup Date not in the past", the late-release and
late-withdrawal Strike cut-offs, the Pickup Date offer to the Buyer (no
Mover chose the Delivery), the uncollected Buyer Pickup lapse, and the
growth photo's "not in the future" check. Between 00:00 and 08:00 Manila the
Farms page's default photo date was refused and the unchosen-Delivery offer
came a day late; both now work. Times in notifications and Staff emails
(pay-by deadlines) are now Philippine time. The Mover's "Give back" Strike
warning and the Buyer Pickup "collect by" date after a late switch count
Manila days in the browser too. The demo's Orders take their Pickup Date
from the server's today (`timezone.localdate()`).
**Why:** every user is in the Philippines; UTC days broke two demo flows
every night (ARCHITECTURE §20 item 14).
**Migrations:** none (aware datetimes are stored in UTC either way).
**API impact:** serializer timestamps now end in `+08:00` instead of `Z`
(the same instant); values passed straight from the database still end in
`Z`. Clients must parse the offset, not slice the date from the string.
**Config/ops:** none.
**Files:** `fth_backend/settings.py`, `shared/static/shared/orders_v3.js`,
`movers/static/movers/dashboard.js`, `dashboard/templatetags/staff_dates.py`
(a naive datetime is still read as UTC), `tools/demo/orders.py`,
`shared/fake_page.js` (`now` pins a test page's clock); tests in
`farmers/test_photos_v2.py`, `movers/test_releases.py`,
`movers/test_dashboard.js`, `shared/test_orders_v3.js`.

### 2026-12-18 — Code review fixes on the UI refresh (UI refresh ticket 19)
**What:**
- **Words:** Staff's "Verify by hand" dialogs say "without a Verification
  Code", not "mailed code" (S1); the Buyers simulator is titled "Buyers"
  (P11). The unused `DASHBOARD_SECTIONS` is removed (nothing read it).
- **Format helper:** `fthFormat` gains `number`, `distance`, `today` (the
  Philippine calendar day), `longDate` and `place` (an address or area
  joined from the parts that are set). The hand-formatted km and Farm sizes,
  the Farmer's browser-zone "today" (Accept's Pickup Date limit, an
  expense's and a growth photo's default date), the Mover Home's own date
  and four area/address joins use them (S2, S3, S4, S7). `ordersV3.peso` and
  `ordersV3.kg` are gone; callers use `fthFormat` (S11). Farmer harvest
  dates read "Jan 10, 2027" (P10).
- **Order view-model:** an Accepted Buyer Pickup is the Buyer's move
  (bucket "you"), so Buyer Home's "Waiting on you" and the Orders page's
  "Needs you" filter agree (P9). Each action carries an icon (pay, accept,
  choose, picked up, arrived, message, report, withdraw and the rest),
  drawn on its button; the Marketplace Order button has one too (P2). The
  Farmer's Home lists, the Mover's Home, Trip dialog and Trip stops read the
  view-model instead of raw statuses (S6).
- **Buyer results next to the action (P1):** an Order action's result or
  error shows beside the Order's buttons (`list.notice`), Propose's and
  GCash's once the Orders page loads, a pending proposal's beside Retry, a
  Marketplace card's in the card (`fthOrdersList.noticeBox`); all closable.
  The banner is left for a view that fails to load.
- **Farmer:** `farmer_page.js` holds the banner, `failure`, `setResult` and
  `busy` the three Farmer scripts had each copied (S7). Arrived (take photo)
  shows "Sending the photo…" and holds the Order's other buttons (P5).
- **Mover:** an `order.completed` notification opens `#orders/<order_id>`;
  Mine, which lists only Deliveries still to carry, then says the Order was
  completed or ended and where its Delivery Fee shows (P12).
- **One close button style:** `.fth-close` in look.css for every banner and
  notice (S7).
- **Staff:** Reports counts the Vehicles the Movers list shows (not
  removed, of a Mover not removed) (P3). The Order page names who changed
  the status, who chose the Delivery and who recorded a Buyer Strike, linked
  (P4); All Orders also finds an Order by first or last name, Business or
  Mover name (P4). The Order page acts only on the Order in its URL and
  refuses a hidden `order_id` or Payment of another Order; the Orders page
  takes only Mark sorted out (P8). `QUEUES` and `STAFF_MENU` build `Queue`
  and `MenuItem` with keywords (S9).
- **Registration** uses the `{% dev_mode %}` gate for the testing note and
  PREVIEW instead of its own `testing` flag (S5).
- **Messages:** the conversation list fetches a page's latest messages in
  one query (`last_messages`), not one per conversation (S10).
- **Format parity:** `shared/format_samples.json` pins sample values that
  both `fthFormat` and the Staff filters (`|peso`, `|kg`, `|phone`, `|day`,
  `|when`) must give (S8).
- The spec records the additions beyond it (P6, P7).
**Why:** the code review of the `ui-refresh` branch.
**Migrations:** none
**API impact:** none (the conversation list's data is unchanged).
**Config/ops:** none
**Files:** `shared/static/shared/format.js`, `orders_v3.js`, `orders_list.js`,
`look.css`; `businesses/static/businesses/dashboard.js`;
`farmers/static/farmers/farmer_page.js` (new), `orders_web.js`,
`farms_web.js`, `dashboard_web.js`, `order_wording.js`; `movers/static/movers/dashboard.js`,
`fleet.js`; `dashboard/attention.py`, `frame.py`, `views.py`,
`marketplace_orders.py`, `marketplace_order_views.py`; `shared/conversations.py`,
`shared/account_pages.py`; tests alongside.

### 2026-12-18 — Old stylesheets retired; final check across every portal (UI refresh ticket 17)
**What:**
- **Deleted, after checking nothing loads them** (templates, JS, tests):
  `farmers/farmer_portal.css`, `businesses/buyer.css`, `movers/movers.css`,
  `shared/orders_v3.css`; the old Order card `ordersV3.card` in
  `orders_v3.js`; the unused `dashboard/_filter_hidden.html`; CSS rules no
  markup uses (`.btn-danger`, `.dialog-delete`, `.fth-reg-foot`,
  `svg.fth-icon.is-large`); 13 icons no page draws (`banknote`,
  `building-2`, `chevron-left`, `chevron-up`, `credit-card`, `download`,
  `hand-coins`, `id-card`, `layout-dashboard`, `lock`, `map`,
  `shield-check`, `undo-2`). The frame inlines every stored icon into every
  page, so unused ones only added weight. No prototype code had reached the
  branch.
- **Staff people links:** Buyers and Mover Managers on the Orders and Money
  pages link to their Business or Mover Account page (ticket 15) instead of
  a Code Request or a searched list.
- **Staff phone numbers** read "0917 111 2222" on every Staff page (Account,
  Code Request, Orders, Payouts, Payout numbers, lists) through the new
  `staff_look` filter `|phone`; `tel:` links keep the stored number.
- **Quality bar fixes from the screenshot pass:** Staff links in tables,
  facts and on their own line are 44 px targets; Reports totals and chips
  are 44 px; the Staff status chips wrap on a phone instead of scrolling
  sideways; Staff fields side by side (Settle the reported problem, Cancel,
  Rate Card) line up with hints under their inputs; the phone top bar's
  brand link is 44 px; the Buyer's notification count sits on the bell's
  corner; Farmer Home rows lay out like the Orders list rows.
- **Checked, no change needed:** the computer sidebar reaches the page
  bottom on every portal; the registration top bar stays at the top at a
  normal scroll on a phone (mid-page only in full-page screenshots).
- **Left for ticket 18** (`.scratch/ui-refresh/issues/18-…`): status tones
  that differ between portals, Profile and Staff consistency gaps, and the
  owner decisions they need.
- **Demo tool:** `screens` also captures All Orders, one Farmer, Buyer and
  Mover Account page and a Code Request.

**Why:** UI refresh ticket 17: every portal is on the shared look, so the
old styles go, and the whole site is held to the spec's quality bar.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** `dashboard/people.py`, `dashboard/templatetags/staff_look.py`,
`dashboard/templates/dashboard/*`, `dashboard/static/dashboard/{staff,accounts,orders_money}.css`,
`shared/static/shared/{look,account}.css`, `shared/static/shared/orders_v3.js`,
`shared/static/shared/icons/`, `farmers/static/farmers/farmer_look.css`,
`businesses/static/businesses/buyer_look.css`, `tools/demo/screens.py`,
`shared/test_old_styles.py`

### 2026-12-18 — Farmer Farms page: Crops and Listings on the shared look (UI refresh ticket 10)
**What:** The Farms page moves onto the shared look (ARCHITECTURE §14 "The
Farms page"), and the Farmer dashboard no longer loads `farmer_portal.css`
or `buyer.css`.

- **Crop cards:** one card per Crop, named by its crop type, showing its
  stock ("300 kg in stock"), a short crop calendar line and a "For sale"
  part. Each Listing there shows its name, price per kg, Listed or Hidden
  and who delivers, and "Edit" opens a form in place: name Buyers see,
  stock, price per kg, Listed, and who delivers delivered Orders (with the
  rule beside it). Only changed fields are sent, as before. Several
  Listings of one Crop share its card and its stock.
- **More:** each Crop card and Farm card keeps only its main actions; the
  rest is under "More": crop calendar, operating expenses, growth photos,
  add, change or remove the crop photo; edit the farm, add, change or
  remove the farm photo.
- **Suggested price:** one line ("Suggested ₱52.30 per kg: your costs per
  expected kg, plus your ₱5.00 markup.") with "Use ₱52.30", which fills
  the Listing's price; nothing is saved until Save. The markup moved into
  the Operating expenses dialog, and no "Saved" text shows before a save.
- **Add crop** asks for the stock, price per kg and Listed straight away
  (checked by `listing_sale.js`), then shows whether Buyers can see it.
- **Edit farm** (new): the farm's name and size (`PATCH farms/<id>/`).
- **Add farm** uses the registration's map pin (`_address.html`,
  `_pin.html`), with latitude and longitude behind "Enter coordinates
  instead".
- **Deletes:** removing a crop or farm photo, deleting a growth photo or an
  expense, and deleting a mock buyer ask in `fthLook.confirm` (red, naming
  the thing), never `window.confirm()`. "I'll deliver myself" is no longer a
  separate confirmed button; it is part of the Listing's form.
- **Crop calendar:** no "Delivery date" (the glossary's Pickup Date is set
  per Order); the calendar never sends `delivery_date`, so a stored value is
  kept. "Crop Stage" and "Expected harvest (kg)" with the 80% Preorder rule
  beside it.
- **Page:** a normal page (no scroll box), one line under the title, a
  closed "How this works"; "0 ha" reads "Size not set".
- **`listing_sale.check`** (additive): also checks the Listing's name and
  who delivers, when given.
- **Demo flows:** the Farmer flow opens the Crop card's "More" before
  Operating expenses and Growth photos.

**Why:** The audit found the Farms list scrolling inside its own box, five
or six equal buttons per crop card, Crop and Listing mixed up, a suggested
price that couldn't be applied and said "Saved" before any save, "Delivery
date" in the calendar, "0 ha", and native `confirm()` for deletes.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** `farmers/templates/farmers/dashboard.html`,
`farmers/static/farmers/farms_web.js` (new), `farm_crops.js` (new),
`dashboard_web.js`, `listing_sale.js`, `mock_buyers.js`, `farmer_look.css`,
`tools/demo/flows.py`; tests `farmers/test_farms_page.js`,
`test_farms_page.py`, `test_listing_sale.js`
### 2026-12-18 — Mover Trips, Vehicles, Drivers and Profile on the shared look (UI refresh ticket 12)
**What:** The rest of the Mover dashboard moves onto the shared look; the
page no longer loads `movers/movers.css`, `farmers/farmer_portal.css`,
`businesses/buyer.css` or `shared/orders_v3.css` (ticket 17 deletes them).
The Mover's styles are now in `movers/mover_look.css`.

- **Trips** read as run sheets: the Vehicle by plate (and model), the Driver
  with a tap-to-call number, the Pickup Date (the earliest of its stops), what
  it carries ("40 kg of 1,000 kg", in place of "load 2%"), the ETA, and its
  stops in drop-off order, each with crop, kg, "From → To" by area and its
  state, linking to the Delivery under Mine. Trips are under On the road,
  Planned and Completed headings, in that order. The OpenStreetMap credit
  shows once, under the list. A completed Trip whose Orders have left Mine
  still gives its weight, from its share of the Vehicle's cap. Older (v1)
  Trips keep Start Trip and Complete Trip.
- **Driver and Vehicle pickers** (the Trip dialog and Older deliveries) mark
  one on an active Trip ("Ana Cruz · on Trip #4"), can't pick it, and start
  on a free pair. When every Driver or Vehicle is busy, the form says so.
  The dialog loads Drivers, Vehicles and Trips afresh each time it opens.
- **Arrived (take photo)** shows "Sending the photo…" then "Marking it
  arrived…" on its button and holds the Delivery's other buttons until it is
  done, so a double tap sends once. Closing the camera without a photo now
  enables the button again.
- **Vehicles** and **Drivers** are lists with an add form in a card (fields
  16 px and 44 px tall; Refrigerated a real checkbox; "Model" in place of
  "Truck model"; the volume marked as for the Mover's records). A Vehicle or
  Driver on an active Trip shows "On Trip #N" and has no Remove; otherwise
  Remove is red and asks in a red dialog. A Driver's licence is flagged
  "Licence expired" (red) or "Expires soon" (within 30 days, amber). The add
  buttons are disabled while sending; results show next to the form.
- **Profile:** details, Payouts, the Payout number panel and Strikes in
  cards. A Failed Payout is explained above the list ("GCash could not send
  ₱554.20 for Order #2. Farm to Home Staff check failed Payouts and send them
  again. If your Payout number below is wrong, change it now."), as is one
  waiting for a Payout number. Each Payout's state is a badge.
- **Older deliveries** use the same list and form look; "reserved" reads
  "Needs a Trip".
- The page's error banner can be closed.
- **Additive changes to shared pieces:**
  - `fthOrdersList`: an action's `run` gets `progress(text)`. Calling it
    shows the text on the button and disables the open Order's other buttons
    until `run` ends. A disabled button ignores a click. Runs that don't call
    it behave as before.
  - `ordersV3.pickImage` resolves `null` when the file chooser is closed
    without a photo (the `cancel` event), so the asking button is enabled
    again.

**Why:** UI refresh ticket 12: Trips said "Vehicle: #2" and "load 2%" and
listed no stops, busy Drivers and Vehicles only surfaced as a 409, the photo
upload could be sent twice, Remove looked like any other button, and a failed
Payout showed as "On the way" with no explanation.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** `movers/templates/movers/dashboard.html`,
`movers/static/movers/dashboard.js`, `movers/static/movers/fleet.js` (new),
`movers/static/movers/mover_look.css` (new),
`shared/static/shared/orders_list.js`, `shared/static/shared/orders_v3.js`;
tests in `movers/test_fleet.js` (new), `movers/test_dashboard.js`,
`movers/test_web.py`, `shared/test_orders_v3.js`.

### 2026-12-18 — Mover portal on the shared frame: Home, Open and Mine in look D (UI refresh ticket 11)
**What:** The Mover dashboard moves onto the shared page frame in its blue
accent, with icons.

- **Menu:** Home, Open, Mine, Trips, Messages, Older deliveries, Vehicles,
  Drivers, Notifications, Profile (`movers/frame.py`). On a phone the four
  daily tabs are Open, Mine, Trips and Messages; the rest are under More, and
  the brand in the top bar opens Home.
- **Home** (the new default view): today's pickups (Accepted Deliveries whose
  Pickup Date is today, or late), what is on the road, the next pickups, and
  how many Open Deliveries there are. Each says whether it still needs a Trip
  and links to it (`#orders/<order_id>`).
- **Open Deliveries** and **Mine** use the shared Orders list. Rows show
  `#id · From → To` and the Delivery Fee. Choose this delivery asks in the
  shared confirm dialog (with the Pickup Date and the Strike rule), then
  opens the Delivery under Mine. `#open/<order_id>` opens an Open Delivery.
- **Mine** is grouped To do / On the road / Done. Each Delivery states its
  next step, shows its addresses as Maps links and its Trip. "Add to trip"
  opens the Trip dialog, which lists only the Deliveries that can go on a
  Trip. Picked up and Give back ask in the shared dialog; Give back states
  any Strike. Results and errors show next to the buttons and can be closed.
  `#orders/<order_id>` opens a Delivery; the old `#chosen` still opens Mine.
- **Older deliveries** (v1/v2), the old Deliveries tab, shows only when the
  Mover has some.
- Notifications about an Order or a Delivery open it under Mine. "Order
  completed" opens Profile, where the Delivery Fee Payout is listed.
- Drivers' phone numbers are tap-to-call. Remove Vehicle, Remove Driver and
  Start/Complete trip ask in the shared dialog instead of `window.confirm()`.
- **Additive changes to shared pieces:**
  - `ordersV3.view` for role `"mover"`: an Open Delivery (`open: true`) gets
    the `choose` action, the headline "Pickup <day>" and its next step. The
    new `route` field gives "Arayat, Pampanga → Malolos, Bulacan". A Mover's
    amount (`total`) is the Delivery Fee. An Arrived Delivery says the
    Delivery Fee follows the Buyer's Payment.
  - `fthOrdersList.create` options `groups`/`groupOf` (rows under headings),
    `extra` (more content under the buttons of the open Order) and `noun`
    ("deliveries"). New method `list.notice(orderId, text, tone)` and pure
    `fthOrdersList.grouped`. Rows show `view.route`.
  - `shared/fake_page.js` exposes `page.body`.
  - `tools/demo`: flow 1 uses Add to trip, the Trip dialog and the Picked up
    dialog. The Mover panels are now `home`, `open`, `orders`, ….

**Why:** UI refresh ticket 11: the phone menu had nine clipped items, three
overlapping delivery tabs, no "today" view and native `confirm()` dialogs.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** `movers/frame.py`, `movers/web_views.py`,
`movers/templates/movers/dashboard.html`, `movers/static/movers/dashboard.js`,
`movers/static/movers/movers.css`, `shared/static/shared/orders_v3.js`,
`shared/static/shared/orders_list.js`, `shared/static/shared/orders_list.css`,
`shared/fake_page.js`, `tools/demo/flows.py`, `tools/demo/pages.py`; tests in
`movers/test_dashboard.js`, `movers/test_web.py`, `shared/test_order_view.js`,
`shared/test_orders_list.js`.

### 2026-12-18 — Staff Accounts and Reports pages (UI refresh ticket 15)
**What:**

- **Code Requests:** one queue that opens on Waiting for review, with
  status chips, a type filter and search. Approve and reject happen on the
  request's own page (reject asks for a reason and confirms); the old
  per-kind lists redirect to the queue.
- **Farmers, Buyers, Movers:** one toolbar (search, Sort, status chips,
  folded filters); Created dates filled from the audit log or the first
  Code Request; names link to the Account. Movers list one row per Mover
  with its Vehicles; new Buyer page and Mover page. "Verified" replaces
  Registered / Approved; "Vehicle condition" replaces Stage; "Buyer"
  replaces Bulk Buyer.
- **Farmer page:** Staff look; Delete set apart in red with the shared
  confirm (old `_delete_dialog.html` removed); document requests in
  fold-out forms.
- **Audit log:** entries in plain words, Who and About linked to the
  Account or Order; filters are lists.
- **Reports:** only counts that say something, each linking to its list.
- **Message reports:** table and conversation on the Staff look; flash
  messages no longer hidden on a report's page.

**Why:** UI refresh ticket 15 (audit findings for the Staff Accounts pages).
**Migrations:** none
**API impact:** none (Staff pages only). New Staff routes
`businesses:detail`, `movers:detail`.
**Config/ops:** none
**Files:** `dashboard/lists.py`, `dashboard/audit_entries.py`,
`dashboard/account_pages.py`, `dashboard/templatetags/staff_dates.py`,
`dashboard/static/dashboard/accounts.css`, `dashboard/services.py`,
`dashboard/views.py`, `dashboard/verification_views.py`,
`dashboard/account_views.py`, `dashboard/message_reports.py`,
`dashboard/filters.py`, `dashboard/templates/dashboard/*`.

### 2026-12-18 — Staff Orders and Money pages (UI refresh ticket 14)
**What:** Orders, All Orders, one Order, Payouts, Payout numbers and the
Rate Card are rebuilt on the Staff look. Screens only: every POST and rule
is unchanged.

- **Short help:** one line under each title and each section; the rules
  are under a closed "How this works". About 1,400 words of policy text
  are gone, with the developer wording ("v3", "Xendit dashboard", the ADR
  path, "OpenRouteService"). "Marketplace Orders" is now "Orders" and the
  list "All Orders".
- **Orders** (`/dashboard/marketplace-orders/`) is a set of queues:
  reported problems, overdue Payments, Payments to sort out (with **Mark
  sorted out**), Open Deliveries no Mover chose, Mover and Buyer Strikes
  (the latest 50 of each behind "Recent …"). The hand-typed **Cancel an
  Order** and **Record a no-show** forms are gone; both stay on the
  Order's page. Settle and Close as Unpaid also moved there: each row
  links to its Order. Buyer Strikes say whether an Unpaid Order still
  blocks the Buyer, linking to it.
- **One Order:** a headline (status badge, produce, total, who buys from
  whom), then the actions. Each says what it does before its button.
  Close as Unpaid, Record Mover no-show and Cancel Order sit under "Close
  or cancel this Order", red and confirmed. "Who asked" starts empty, not
  on "The Farmer asked". The Buyer and Farmer show their phone numbers,
  and the Mover is named by its Mover name.
- **People by name, linked to their Account** (`dashboard/people.py`,
  `{% person people user %}`): a Farmer's page is the Farmer record; a
  Buyer's or Mover Manager's is their latest Code Request, or the Buyers or
  Movers list searched for their last name. Shown only if the viewer's
  permissions open it. Every Order number links to the Order.
- **Formats:** amounts read "₱16,000.00", weights "20 kg", and dates
  "Dec 18, 2026, 8:43 PM" in Philippine time from the server, rewritten as
  "Today, 8:43 PM" or "Wed, Dec 16" by the shared format helper
  (`dashboard/templatetags/staff_look.py`, `dashboard/static/dashboard/when.js`).
- **Payouts:** "Needs attention", "Being sent" and "Recently paid out",
  with empty sections as one line. **Retry** asks first, naming the amount
  and the Payout number it goes to. Payments to sort out are no longer
  listed here: a notice links to them on Orders.
- **Payout numbers:** one card per change with the phone to call, the
  current and the new number. **Approve** asks "Approve the new Payout
  number for …?" with the phone to call. **Reject** opens its own form
  with a required reason.
- **Rate Card:** each band shows its weight range ("Over 20 kg, up to
  300 kg") and what a 10 km Order costs. Edit, Delete and Add are separate
  forms, each confirmed; Edit and Add show the example fee as Staff type
  (`rate_card.js`) and in the confirmation. Shows when it last changed.
- **Demo flows:** "Staff: Retry a failed Payout" answers the new dialog.

**Why:** The audit's Staff findings 10–13: a wall of policy text,
hand-typed Order numbers, usernames instead of people, unconfirmed Approve,
Retry and Rate Card deletes, and explanations after their buttons.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** `dashboard/{marketplace_orders,marketplace_order_views,payouts,payout_numbers,rate_card,people}.py`,
`dashboard/templatetags/staff_look.py`,
`dashboard/templates/dashboard/{marketplace_orders,marketplace_order_list,marketplace_order_detail,settle_problem_form,payouts,payout_numbers,rate_card}.html`,
`dashboard/static/dashboard/{orders_money.css,when.js,rate_card.js}`,
`tools/demo/flows.py`; tests `dashboard/test_orders_and_money_pages.py`,
`dashboard/test_orders_money.js`, and wording in
`businesses/test_{buyer_strikes,cancellation,orders_v3}.py`,
`dashboard/test_marketplace_order_pages.py`.

### 2026-12-18 — Farmer portal: shared frame, "what needs you" Home, Orders in look D, Profile (UI refresh ticket 09)
**What:** The Farmer portal moves onto the shared page frame (ARCHITECTURE
§14 "The Farmer portal").

- **Frame:** green accent and Lucide icons. The menu is in
  `farmers/frame.py`: Home, Orders, Farms, Messages, then Notifications and
  Profile. On a phone the first four are bottom tabs and the last two sit
  under "More". The Orders item counts the Orders that need the Farmer.
  "Alerts" and the old sidebar and bottom bar are gone.
- **Home:** lists proposals to accept and Orders to hand over (Accepted
  ones, and the Farmer's own deliveries still on the road). Each row links to
  `#orders/<order_id>`. The money shows once: Paid out and On the way, with
  Recent Payouts behind a closed section. "Earnings", "Active sales" and
  "My crops" are gone from Home.
- **Orders:** the shared look-D list (ticket 06) from the Farmer's side.
  `#orders/<order_id>` opens an Order; Order and Delivery notifications link
  there. Each Order shows the Buyer's record and the Farmer's own Payout.
  - Accept and Decline are `fth-dialog`s; Decline's button is red.
  - Picked up, Buyer collected and Arrived (take photo) ask first in
    `fthLook.confirm`, naming the Order.
  - The page's message has a × to close it and clears on a change of view.
- **Order view-model (shared, additive, Farmer role only):** a row's amount
  is the Farmer's own Payout, and Details gain "Your Payout" ("₱980.00 when
  the Buyer pays", "₱980.00 · Paid out"). "Total" reads "Buyer pays". The
  Payout is the produce, plus the Delivery Fee when the Farmer delivers,
  less any settled shortfall; an ended Order shows none. A page may put the
  Farmer's own Payouts (`GET payouts/`) on `order.payouts` for their status.
  The Buyer's and Mover's views are unchanged.
- **Profile:** the phone number, formatted, in its own card, with "Change"
  opening the form. Personal details say "Not on file" instead of "-".
  Forms use the shared fields (16 px text, 44 px tall). Sign out is a plain
  button.
- **Messages:** the "Start a conversation from an order" list is gone;
  Message Buyer and Message Mover are on each Order.
- **Demo:** the demo Farmer has a phone number, as registration requires.

**Why:** The audit found no "what needs you" Home, earnings shown twice,
the Buyer's total (with the Mover's Delivery Fee) shown as if the Farmer's,
native `confirm()` for Order steps, a green Decline button, "Phone -" on
Profile, 11–12 px form text and "Alerts" vs "Notifications".
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** `farmers/frame.py`, `farmers/web_urls.py`,
`farmers/templates/farmers/dashboard.html`,
`farmers/static/farmers/orders_web.js`, `dashboard_web.js`,
`profile_view.js` (new), `farmer_look.css` (new),
`shared/static/shared/orders_v3.js`, `tools/demo/seed.py`; tests
`farmers/test_farmer_dashboard.js`, `test_farmer_order_view.js`,
`test_profile_view.js`, `test_farmer_frame.py`, `tools/demo/test_seed.py`

### 2026-12-18 — Buyer portal on the shared look: Home, Marketplace, Profile (UI refresh ticket 08)
**What:** The rest of the Buyer portal moves onto the shared look.

- **Home** (new, the default view): "To pay" lists the Orders with a Pay
  button; "Waiting on you" lists the other Orders whose next move is the
  Buyer's (the no-Mover choice, a Buyer Pickup to collect). Each row links
  to `#orders/<order_id>`. With nothing to do it says so and points to the
  Marketplace; a count line links to the other Orders in progress. An
  Unpaid block shows here in red.
- **Menu:** Home, Marketplace, Orders, Messages, Notifications, Profile. On
  a phone Notifications and Profile go under More, and the top bar has a
  bell with the unread count.
- **Marketplace:** cards lead with the crop, the price per kg large, the Farm
  and its town and province, then stock or the Preorder's harvest dates.
  "Preorder" shows once, as a badge. A card without a photo (or whose photo
  fails to load) shows a placeholder. Search (crop, Farm, town) and filters
  by crop, by Farm, and in stock vs Preorder work in the browser, with a
  "2 of 3 Listings" count and a "No Listings match" state with "Show all
  Listings".
- **Propose dialog:** the price is a receipt: Produce (kg × price), Delivery
  Fee (km by road), Total with when it is paid; the OpenStreetMap credit is
  small text under it. Buyer Pickup has no Delivery Fee line.
- **Profile:** the Buyer's details, their Strikes (reason, day, link to the
  Order; "No Strikes" in green) with a closed "How this works", and any
  Unpaid block. Phone and Business are read-only, with a hint to contact
  Farm to Home. Sign out on a phone is a quiet button.
- **Orders:** "Message Farmer" and "Message Mover" pass the Order to
  `messaging.start`, so the conversation starts with "Order #12 (Tomato): "
  (also on earlier reservations).
- **Messages, Notifications, Report, No-Mover dialogs:** one-line intros on
  the shared look; Report keeps its rules in "How this works" and its send
  button is red.
- Results and errors show in one closable line at the top.
- The dashboard no longer loads `farmers/farmer_portal.css`,
  `businesses/buyer.css` or `shared/orders_v3.css`; the files stay until
  ticket 17. The Buyer's own styles are in `businesses/buyer_look.css`.
- **Shared frame (additive):** on a computer the frame paints the sidebar's
  column, so a page taller than the screen has no white gap under the
  sidebar in full-page screenshots (`look.css`).

**Why:** The audit's Buyer findings: no home, a Marketplace with no search
or filters and an inverted card hierarchy, a prose price breakdown, a
Profile without Strikes or the Unpaid block, and the old stylesheets.
**Migrations:** none
**API impact:** additive: `GET /api/businesses/strikes/` (own Strikes and
`unpaid_blocks`) and `farm_area` on each `v3/listings/` item. Recorded in
`farmers/MOBILE_API_CHANGELOG.md`.
**Config/ops:** none. The demo's Buyer screenshots now include Home.
**Files:** `businesses/templates/businesses/dashboard.html`,
`businesses/static/businesses/{dashboard.js,buyer_look.css}`,
`businesses/frame.py`, `businesses/standing.py`, `businesses/orders_v3.py`,
`businesses/delivery_fees.py`, `businesses/order_flow.py`,
`shared/static/shared/look.css`, `tools/demo/pages.py`; tests in
`businesses/test_buyer_dashboard.js`, `businesses/test_buyer_standing.py`,
`shared/test_look.py`.
### 2026-12-18 — Sign-in and step-by-step registration (UI refresh ticket 16)
**What:** The Farmer, Buyer and Mover sign-in and registration pages move
onto the shared look. ARCHITECTURE §14 "Sign-in and registration" says how
they fit together.

- **Sign-in**, in each portal's colour:
  - only Sign in, Register and one closed "Trouble signing in?";
  - inside it, in plain words: "I have a Verification Code", "My code
    expired or never arrived" and "I need to send my documents again"
    (Buyer, Mover), plus "Contact Farm to Home";
  - each form's result appears under its fields;
  - a show-password button.

  The Farmer page now offers the Verification Code form up front as well
  as after a refused sign-in. A refused Buyer or Mover sign-in points to
  "Trouble signing in?".
- **Registration:** one four-step layout for all three portals:
  1. Account.
  2. Where you live.
  3. Your farm, business or company (with the Mover's first Vehicle).
  4. Documents.

  It has:
  - a progress bar that follows the step;
  - Next checks only the current step;
  - server errors shown under the field they name, and the page returns
    to that step;
  - password rules ticked as you type;
  - each document saying what counts and why it is needed;
  - the map first, with latitude and longitude behind "Enter coordinates
    instead";
  - the pin status in plain words;
  - "Sign in" always in the top bar.

  The "Testing page" note and PREVIEW show only with `DEBUG` on (they now
  also appear on the Buyer and Mover pages in development).
- **Words:** "Buyer" (no "bulk buyer"), "Verification Code", "Verified";
  no "purged", "mailed code" or "if eligible". The Mover's "Truck model" is
  now "Make and model", since a Mover may use a motorbike.
- **Same data, same endpoints:** each portal's script still sends the
  same body to the same API as before.

**Why:** The audit found:
- a 4,759 px one-page registration;
- a progress bar that never moved;
- 11 px form text;
- errors flattened into one line;
- three equal recovery links in back-office words;
- a green login on the Buyer and Mover portals.

**Migrations:** none
**API impact:** none
**Config/ops:** new optional env vars `CONTACT_PHONE` and `CONTACT_EMAIL`,
shown under "Contact Farm to Home". Set them in production; without them the
page only says to get in touch.
**Files:**
- `shared/account_pages.py`;
- `shared/static/shared/{account.css,account.js,registration.js}`;
- `shared/templates/shared/{sign_in.html,_sign_in_form.html,_account_recovery.html,_password_input.html,_contact.html}`;
- `shared/templates/shared/registration/`;
- the three portals' `login.html` and registration templates, and their
  `login_web.js`/`login.js` and registration scripts;
- `businesses/web_views.py` (new), `farmers/web_views.py`,
  `movers/web_views.py` (document explanations);
- removed `farmers/static/farmers/registration_preview.css`;
- tests `shared/test_account_pages.py`, `shared/test_registration.js`.

### 2026-12-18 — Orders in look D: Order view-model, shared Orders list, Buyer Orders page (UI refresh ticket 06)
**What:** The Buyer Orders page is rebuilt in look D, the design chosen in
the Orders prototype, on two shared pieces that the Farmer (ticket 09) and
Mover (ticket 11) pages will reuse. ARCHITECTURE §14 "Orders in look D" says
how to use them.

- **Order view-model:** `ordersV3.view(order, role, now)` in
  `shared/orders_v3.js`. For the Buyer, Farmer or Mover it gives:
  - the bucket (needs you, waiting, past) and the stage;
  - the headline and tone;
  - the tracker steps with their days;
  - the next-step sentence;
  - the allowed actions with their kind (primary, plain, danger);
  - Details and Timeline.

  The Farm name comes from the Order's own `farm_name` (ticket 04). There
  are new `moverActions`.
- **Wording:** next-step sentences use the format helper, so they read
  "tomorrow", "on Sun, Dec 20" and "by today, 4:00 PM" instead of
  "2026-12-20" or "12/18/2026, 8:43:28 PM". The Farmer page now loads
  `format.js`.
- **Orders list:** `fthOrdersList.create(box, {role, actions, onError,
  onSelect, empty})` in `shared/orders_list.js` and `orders_list.css`. It
  gives:
  - search by crop, Farm or #;
  - the stage menu behind the arrow in the search box, with counts and a
    tick; the arrow takes the accent while filtered;
  - rows sorted with what needs you first, each with a small tracker;
  - the open Order beside the list from 1024 px, or full screen with
    "← All orders" on a phone.
- **Buyer page:** Orders use the list. `#orders/<order_id>` opens an Order;
  notifications (ticket 07) and the GCash return link there. Proposing opens
  the new Order. Earlier reservations are restyled, with "Cancel
  reservation" in red.
- **Tests:** new `shared/test_order_view.js` and `shared/test_orders_list.js`.
  The Buyer dashboard tests open Orders by the deep link and check the
  unchosen-Delivery choice. `shared/fake_page.js` gained attributes,
  `focus`, `contains` and `document.addEventListener`.
- **Demo flows:** `tools/demo/flows.py` opens a Buyer's Order by its link.

**Why:** Order cards were about 4,500 px tall on a phone, buried the Pay
button, never named the Farm, and printed raw dates.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** `shared/static/shared/orders_v3.js`, `orders_list.js`,
`orders_list.css`, `shared/test_order_view.js`, `shared/test_orders_list.js`,
`shared/test_orders_v3.js`, `shared/fake_page.js`,
`businesses/static/businesses/dashboard.js`, `buyer.css`,
`businesses/templates/businesses/dashboard.html`,
`businesses/test_buyer_dashboard.js`,
`farmers/templates/farmers/dashboard.html`, `tools/demo/flows.py`

### 2026-12-18 — Shared Messages, Notifications and Payout number on the shared look (UI refresh ticket 07)
**What:** The three pieces the Farmer, Buyer and Mover portals share are
rebuilt on the shared look. They keep working in the Farmer and Mover
portals, which are not on the shared frame yet: each root carries
`class="fth"` and the portal's `data-portal`.

- **Messages:**
  - Rows show the person, their role in glossary words, a preview of the
    latest message, its time and the Order it is about.
  - The newest conversation comes first.
  - On a phone the list and a conversation are two screens, with
    "← All conversations".
  - Block asks in the shared confirm dialog; Report asks why in a dialog
    (no more `window.confirm`/`prompt`).
  - `messaging.start(id, {order_id, crop_name})` names the Order and starts
    the draft with it. Farmer Orders and Mover My deliveries pass it.
  - The manual refresh button is gone; the list still polls every 30
    seconds.
  - "See an example conversation" renders only with DEBUG on (new
    `{% dev_mode %}` tag, `shared/templatetags/dev.py`).
- **Notifications:**
  - Grouped by day, with a kind icon and the time.
  - Unread ones are tinted with a "New" label; there is an All / Unread
    switch.
  - Amounts, weights and dates go through the format helper.
  - A route may name a data field: the Buyer's Order and Delivery
    notifications open `#orders/<order_id>` (ticket 06 selects that Order).
    The Farmer and Mover still open their Orders views until tickets 09 and
    11.
- **Payout number:**
  - The current number is formatted ("0917 000 0202") under one line of
    explanation.
  - The change form opens only from "Change" ("Add number").
  - A refused number keeps the form open with the reason under the field.
- **Format helper:** `fthFormat.phone`.
- **Farmer and Mover dashboards:** now load `look.css`, the icon sprite,
  `format.js` and `look.js`.

**Why:** Audit findings: thread opening below the list on phones, rows with
no preview/time/Order, read and unread notifications alike, taps landing at
the top of a list, three date formats, an always-open Payout number form and
test-only material on live pages.
**Migrations:** none
**API impact:** additive read field `last_message` (`body` cut to 140
characters, `created_at`, `from_me`, `image_count`, or `null`) on every
conversation object, all roles; recorded in `API_GUIDE.md` and
`farmers/MOBILE_API_CHANGELOG.md`. No mobile app action needed.
**Config/ops:** none
**Files:** shared/conversations.py, shared/static/shared/{messages,
notifications,payout_number,format}.js, {messages,notifications,
payout_number}.css, shared/templates/shared/{messages,notifications,
payout_number}.html, shared/templatetags/dev.py, shared/fake_page.js,
farmers/templates/farmers/dashboard.html, farmers/static/farmers/orders_web.js,
movers/templates/movers/dashboard.html, movers/static/movers/dashboard.js,
businesses/templates/businesses/dashboard.html (notification routes); new
tests shared/test_messages.js, shared/test_notification_inbox.js,
shared/test_payout_number.js, shared/test_inbox_pages.py.

### 2026-12-17 — Staff frame and "Needs attention" home (UI refresh ticket 13)
**What:**

- **Staff pages are on the shared frame** in the Staff navy. `dashboard/base.html`
  extends `shared/frame.html`; every Staff view passes
  `staff_frame(request.user, "<menu key>")` (new `dashboard/frame.py`) as
  `frame`, in place of the old `sections` list. Pages fill the `page` block
  (was `content`).
- **The menu is grouped by job:** Needs attention; Accounts (Code Requests,
  Farmers, Buyers, Movers); Orders; Money (Payouts, Payout numbers, Rate
  Card); Reports (Reports, Message reports, Audit log). It shows only what
  the user's permissions open. Code Requests, Orders, Payouts, Payout
  numbers and Needs attention carry a count badge. On a phone: a top bar
  with Sign out, four bottom tabs (Needs attention, Code Requests, Orders,
  Payouts) and More for the rest. "Bulk Buyers" in the menu is now "Buyers".
- **"Needs attention" home** at `/dashboard/` (URL name `dashboard_home`,
  was the Reports page under `dashboard_users`): open problems, flagged
  Payments, failed Payouts, waiting Code Requests and waiting Payout number
  changes, each with its count and a link to where it is handled
  (`dashboard/attention.py`). Each count is what the linked page lists. Staff
  land here after signing in.
- **The Code Requests badge** counts waiting requests, as the Pending review
  filter lists them. It used to count distinct Accounts.
- **Base styles** (`dashboard/static/dashboard/staff.css`) for plain
  tables, form fields (16 px text, 44 px tall), buttons (a submit is
  filled in the accent; `.is-danger`, `.btn-danger` red), headings,
  messages (closable), pagination and page-drawn dialogs. Below 720 px
  every table shows its rows as stacked cards; `staff.js` labels each cell
  with its column heading and wraps wide tables in a scroller.
- **Confirm dialog on Staff pages:** a submit button with `data-confirm`
  asks in `fthLook.confirm` (`staff.js`). The seven `window.confirm()`
  calls on the Orders pages (Settle, Close as Unpaid, Lift the block, Mover
  no-show, Cancel) use it and name the Order; the destructive ones are red.
- **Styled sign-in** naming Farm to Home Staff, with errors beside the form
  and a closed "Trouble signing in?".
- **Shared frame (additive):** `MenuItem` takes `group` (a heading in the
  sidebar and More) and `count` (a server-known badge; 0 leaves it empty),
  and More is marked current when the page is under it.
- **Demo tools:** `screens` finds the Staff menu in the new sidebar; the
  flows answer the confirm dialog on Settle, Close as Unpaid and Lift the
  block.

**Why:** The audit found half the Staff pages unstyled, every table wider
than a phone, an 11-link menu filling the top of every phone page, and no
page saying what needs Staff now.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** `dashboard/{attention,frame,permissions,views,…}.py`,
`dashboard/templates/dashboard/{base,login,needs_attention}.html` and every
Staff template's block name, `dashboard/static/dashboard/staff.{css,js}`,
`shared/look.py`, `shared/templates/shared/{frame,_frame_link,_frame_group}.html`,
`shared/static/shared/look.css`, `tools/demo/{flows,screens}.py`; tests
`dashboard/test_needs_attention.py`, `dashboard/test_staff.js`,
`shared/test_look.py`.

### 2026-12-17 — Shared look: tokens, page frame, icons, confirm dialog, format helper (UI refresh ticket 05)
**What:** The foundation the portal tickets build on. It lives in the
`shared` app, and ARCHITECTURE §14 "The shared look" says how to use it.

- **`look.css`:** design tokens with a per-portal accent, chosen by
  `<body class="fth" data-portal=…>`:
  - Farmer green `#287c39`;
  - Buyer orange-brown `#a84300`;
  - Mover blue `#1d5fa8`;
  - Staff navy `#1f3a68`.

  The status colours are shared (red, amber, green, grey) and a portal
  cannot override them. It also styles buttons (primary, danger,
  danger-solid, quiet), tone badges, counts, cards, the empty state, the
  page head, the "How this works" disclosure, form fields (16 px text,
  44 px targets) and dialogs. Sizes and status colours come from look D on
  the prototype branch.
- **The page frame** (`shared/look.py` `Frame`/`MenuItem`,
  `templates/shared/frame.html`):
  - a sidebar at 900 px and wider;
  - on a phone, a top bar and at most five bottom tabs, with "More" for
    the rest;
  - driven by each portal's menu list.
- **Lucide icons:** 80 icons, vendored as SVG with their ISC licence
  (`static/shared/icons/`). The frame inlines them as a sprite, and they
  are drawn with `{% icon %}` or `fthLook.icon()`.
- **`fthLook.confirm()`:** an accessible modal confirm dialog that resolves
  true or false, replacing `window.confirm()`.
- **`fthFormat`:** dates (Today, Tomorrow, Yesterday, "Sat, Dec 19" within
  a week, "Dec 19, 2026"), times ("2:30 PM", Philippine time), money
  ("₱16,000.00") and weights ("20 kg").
- **The Buyer portal's frame moves onto it:**
  - sidebar, top bar and bottom tabs, with an icon on every menu item and
    the Buyer accent;
  - message and notification counts as badges;
  - Sign out in the sidebar;
  - Withdraw (naming the Order and any Strike) and Cancel reservation now
    ask in the confirm dialog.

  The page contents still use the old stylesheets. The Farmer and Mover
  portals are unchanged.

**Why:** UI refresh spec: one design system across all portals, each with
its own accent. Destructive actions are red and confirmed in a proper
dialog, and display formats are shared.
**Migrations:** none
**API impact:** none
**Config/ops:** none. No build step and nothing loaded from other sites.
**Files:**
- `shared/look.py`, `shared/templatetags/look.py`;
- `shared/templates/shared/frame.html`, `_frame_brand.html`,
  `_frame_link.html`;
- `shared/static/shared/look.css`, `look.js`, `format.js`, `icons/`;
- `shared/static/shared/messages.js` and `notifications.js` (bare counts in
  frame badges);
- `shared/fake_page.js` (stubs `fthLook`);
- `businesses/frame.py`, `businesses/web_urls.py`,
  `businesses/templates/businesses/dashboard.html`,
  `businesses/static/businesses/dashboard.js`;
- tests: `shared/test_format.js`, `shared/test_look.js`,
  `shared/test_look.py`, `businesses/test_buyer_dashboard.js`,
  `shared/test_conversations.py`.

### 2026-12-17 — Demo and browser check in the repo (UI refresh ticket 01)
**What:** The demo and browser-check tools move from a temporary folder into
`tools/demo/`, behind one command, `python -m tools.demo`: `reset` (drop,
schema, migrate, seed the demo accounts), `serve` (road-distance stand-in,
photo storage emulator, website, with Fake GCash), `states` (Orders in every
state), `skip-ahead ORDER HOURS`, `screens OUT` (every portal page at 390 and
1366 px, with `index.json` and `index.html`), `flows` (the 21 scripted flows,
PASS/FAIL per flow) and `audit OUT` (every button). Every command takes
`--db` (default `fth_demo`) and `--port` (default 8000), so parallel builders
each run their own demo. The screenshot command now captures the register
pages at their real URLs (`/users/frontend_access/<portal>/`). The seeded
Farm and Buyer addresses name their barangay, town and province (as in the
Region III localities list), so Open Deliveries show real areas instead of
"Not set". No app behaviour changes.
**Why:** Every UI refresh ticket's "done" check needs the demo and the
browser check; in the temporary folder a reboot could lose them, and they
had a user's paths and a LAN address built in.
**Migrations:** none
**API impact:** none
**Config/ops:** Development only. `pip install -r tools/demo/requirements.txt`
(app and dev requirements plus Playwright and moto) and
`python -m playwright install chromium`; the app's requirements are
unchanged. The tools refuse to run unless DEBUG is on, the database is local
and its name starts with `fth_demo`. Extra hosts (e.g. a LAN address for a
phone) come from `--host` or `FTH_DEMO_HOSTS`. CI also runs the `tools` unit
tests.
**Files:** `tools/demo/` (`cli.py`, `safety.py`, `pages.py`, `serve.py`,
`reset.py`, `seed.py`, `orders.py`, `skip_ahead.py`, `screens.py`,
`flows.py`, `audit.py`, `README.md`, `requirements.txt`, tests),
`.github/workflows/ci.yml`, `README.md`

### 2026-12-17 — Farmer can sell from the website (UI refresh ticket 02)
**What:**
- Farms: each crop card has a **For sale** form with the Listing's stock
  (kg), price per kg and a Listed checkbox, saved through the existing
  Listing update (`PATCH /api/farmers/listings/<id>/`). Before, "Add crop"
  left a Listing at 0 kg, ₱0 and Hidden with no way to change it from the
  website. Only changed fields are sent, so saving a new price never enters
  the same stock again (which would let accepted Preorders take from it
  again). Empty, negative, non-numeric, over-precise or too-large values
  are refused next to their field, as are the server's field errors. After
  saving, the Farmer is told whether Buyers now see it on the Marketplace
  (it needs Listed, a crop calendar, and stock or a Preorder harvest).
- Orders: accepting an Order now says the Buyer pays once they have the
  produce (ADR 0005). It used to say the Buyer had 24 hours to pay.
- Registration: the phone headline read "From your farmto more homes."
  because the hidden `<br>` had no space beside it.
**Why:** audit findings (Farmer: Farms, Orders, Registration) for the UI
refresh; screens only, no server rule changed.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** farmers/static/farmers/listing_sale.js (new),
farmers/static/farmers/order_wording.js (new), dashboard_web.js,
orders_web.js, farmer_portal.css, farmers/templates/farmers/dashboard.html,
registration_preview.html, farmers/test_listing_sale.js,
farmers/test_farmer_orders.js, farmers/test_registration_web.py

### 2026-12-17 — UI refresh bug fixes for Buyer, Mover and Staff (ticket 03)
**What:**
- **Buyer:** after **Propose order** the "Order #N proposed" banner stays on
  the Orders page. The `hashchange` handler hid it as soon as the page switched
  to Orders, and hid the "Retry the pending proposal" warning the same way. A
  view switch the page makes itself now keeps the banner, and Orders load once,
  not twice. **Withdraw** and **Report a problem** are red again: buyer.css's
  `.buyer-dashboard .secondary` outranked `.danger`.
- **Mover:** Open deliveries say "From: Not set" instead of an empty "From:"
  when every area field is blank. Trips load the Vehicles themselves, so they
  show the plate instead of "Vehicle: #2". The trip form asks to "Select at
  least one delivery to put on the trip." (nothing is paid before arrival).
  The Refrigerated checkbox is checkbox-sized, with a 44px-tall label. The
  "Order #N completed" notification opens Trips, which lists the Order; My
  deliveries lists only Orders still to carry.
- **Staff:** Reports counts Vehicles with no condition and Farmers with no
  verification flag as pending (`__in=[0, None]` never matched NULL), so each
  breakdown adds up. Rate Card, Payouts, Payout Numbers, Marketplace Orders and
  Order detail show each flash message once; `base.html` already prints them.
- Node tests now cover the Buyer and Mover dashboard scripts through
  `shared/fake_page.js`; CI runs `businesses/test_*.js` too.
**Why:** verified audit bugs (`.scratch/ui-refresh/`), fixed ahead of the redesign.
**Migrations:** none
**API impact:** none
**Config/ops:** the Node test command gains `businesses/test_*.js`.
**Files:** businesses/static/businesses/dashboard.js, buyer.css,
movers/static/movers/dashboard.js, movers.css,
movers/templates/movers/dashboard.html, dashboard/views.py, five dashboard
templates, shared/fake_page.js, .github/workflows/ci.yml, new tests
`businesses/test_buyer_dashboard.js`, `movers/test_dashboard.js`,
`dashboard/test_reports_and_messages.py`, `movers/test_web.py`.

### 2026-12-17 — v3 Orders name their Farm (UI refresh ticket 04)
**What:** Every v3 Order object (`terms_data` in `businesses/order_flow.py`),
for the Buyer and the Farmer, adds `farm_name`: the name of the Farm the
Order's Crop grows on, or `null` if it has none. The v3 Order lists load the
Farm in the same query (`crop__farm` in `TERMS_RELATED`), so the field adds no
query per Order.
**Why:** The refreshed Buyer and Farmer Orders screens (look D) show which
Farm each Order comes from on every row and in the detail.
**Migrations:** none
**API impact:** additive field on every v3 Order response, Buyer and Farmer;
recorded in `farmers/MOBILE_API_CHANGELOG.md` and `API_GUIDE.md`. No mobile
app action needed.
**Config/ops:** none
**Files:** businesses/order_flow.py, businesses/test_orders_v3.py,
API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md

### 2026-12-17 — Propose works over plain HTTP; Vehicles without a model read well
**What:**
- The Buyer's **Propose order** button did nothing when the portal was
  opened over plain `http://` from another address (for example
  `http://192.168.1.3:8000` to test on a phone): it called
  `crypto.randomUUID()`, which browsers only offer on HTTPS or `localhost`,
  so the click threw before sending anything. The key now comes from
  `ordersV3.idempotencyKey()`, which falls back to a v4 UUID built from
  `crypto.getRandomValues`. Production (HTTPS) was not affected.
- The Mover portal showed "null (NBC 1234)" for a Vehicle with no truck
  model (the model is optional outside the web form). It now shows the
  plate number alone.
**Why:** found while walking every button of the local demo in a browser.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** shared/static/shared/orders_v3.js, shared/test_orders_v3.js,
businesses/static/businesses/dashboard.js, movers/static/movers/dashboard.js

### 2026-12-17 — Fake GCash: pretend payments for development
**What:** a second payment gateway, `fake`, for development before the legal
opinion allows real payments. With `PAYMENTS_GATEWAY=fake` (and `DEBUG` on),
Pay with GCash opens a checkout page served by this backend instead of
Xendit's. The page shows the amount and a QR code; scanning it with a phone
opens Pay and Decline buttons there (they are also on the page itself).
Paying goes through the same `apply_charge_event` as a Xendit webhook, so the
Order completes and both Payouts are created and "sent". Pretend Payouts wait
on a Fake GCash Payouts page to be marked Received or Failed. Nothing leaves
the server and no money moves.
**Why:** to build and demo the whole pay-on-receipt flow without a Xendit
account or any regulated money flow during development.
**Migrations:** none
**API impact:** new development-only pages `GET/POST /api/payments/fake-gcash/<reference_id>/`
and `GET/POST /api/payments/fake-gcash/payouts/` (404 unless the fake gateway
is on). `pay/` is unchanged; its `checkout_url` points at the fake page. No
mobile-app change: apps open `checkout_url` as before.
**Config/ops:** `PAYMENTS_GATEWAY=fake` in `.env` (refused unless `DEBUG=true`).
New development requirement `segno` (`pip install -r requirements-dev.txt`).
To scan with a phone: `manage.py runserver 0.0.0.0:8000`, add the computer's
network address to `ALLOWED_HOSTS`, and open the dashboard at that address.
**Files:** payments/fake_gcash.py, payments/fake_gcash_views.py,
payments/templates/payments/, payments/gateway.py, payments/urls.py,
payments/test_fake_gcash.py, requirements-dev.txt

### 2026-12-17 — Structural cleanups the code review deferred (tickets 49-51)
**What:** refactors, no behaviour change.
- **Fulfilment rules in one place** (ticket 49): `OrderTerms.Fulfilment`
  gains `delivered` and `paid_at`, and `OrderTerms.fulfilment_rules` gives
  them for a stored Order. Every "is this a Buyer Pickup?" check in
  `order_flow`, the quote, the Farmer's Picked Up and the dashboard's settle
  form asks them instead.
- **`caused_by` is a choice** (ticket 50): `order_audit.CausedBy`
  (TextChoices: `staff`, `buyer`, `system`) replaces `BY_STAFF`, `BY_BUYER`
  and `BY_SYSTEM`. Stored values are unchanged; `audit_order_ended` refuses
  an unknown cause.
- **No import cycle around `order_flow`** (ticket 51): the shared pieces
  (`OrderFlowError`, `money`, totals, `crop_label`, `notify_order`,
  `locked_terms`, `record`) move to `businesses/order_core.py`;
  `active_delivery` and `release_delivery` move to `movers/deliveries.py`.
  `order_flow` imports `completion` and `movers.deliveries` at the top, and
  `orders_v3` and `payments.service` lose their function-level imports of
  `payments.service` and `payouts`. Callers import the shared pieces from
  `order_core`.
**Why:** docs/ARCHITECTURE.md §20 gap 15 (code review of 2026-12-17).
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** `businesses/models.py`, `order_core.py` (new), `order_flow.py`,
`order_audit.py`, `completion.py`, `cancellation.py`, `lapses.py`,
`payment_window.py`, `problems.py`, `orders_v3.py`; `movers/deliveries.py`
(new), `releases.py`, `open_deliveries.py`, `trips_v3.py`;
`farmers/orders_v3.py`; `payments/payouts.py`, `service.py`, `views.py`,
`my_payouts.py`; `dashboard/marketplace_orders.py`,
`marketplace_order_views.py`, `rate_card.py`, `settle_problem_form.html`.

### 2026-12-17 — Agent worktrees stay out of lint and git
**What:** ruff skips `.claude/` (`extend-exclude` in `pyproject.toml`), and
`.gitignore` ignores `.claude/worktrees/`. Agent worktrees are full copies of
the repo; `ruff check .` used to lint them and `git status` listed them.
**Why:** every implementer had to remember `--exclude .claude` during the
marketplace-v3 build.
**Migrations:** none. **API impact:** none. **Config/ops:** none.
**Files:** `pyproject.toml`, `.gitignore`

### 2026-12-17 — Code review fixes on marketplace-v3
**What:** the user's decisions of 2026-12-17 and the review's bugs.
- **Unanswered unchosen choice:** once the Buyer of an unchosen Delivery is
  offered cancelling or Buyer Pickup, the Delivery leaves Open Deliveries
  (`choose/` answers 404). Unanswered 2 days after the offer,
  `process_order_deadlines` cancels it (`cancel_unanswered`): free, no
  Strike, stock returned, Buyer and Farmer told (`order.cancelled`), audited
  `ORDER_CANCELLED_UNANSWERED` with `caused_by: "system"`. The Buyer's Order
  adds `unchosen_choice_until`.
- **A late switch to Buyer Pickup** stamps `switched_to_pickup_at`; the
  Buyer then has the day of the switch and 3 more to collect, never an
  immediate Lapse or Strike. The v3 Order adds `switched_to_pickup_at`.
- **Unpaid keeps the block:** an Order closed as Unpaid stops its Buyer
  proposing (409 "closed as Unpaid") until Staff **Lift the block** on the
  Order page (note required, audited `BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF`,
  new permission `businesses.lift_unpaid_block`).
- **Reporting a Problem** is open while the Payment is requested and unpaid,
  also once it is overdue; a late-payment Strike stays.
- **A Payment clearing while a Problem is open** completes nothing and makes
  no Payouts: it is flagged `needs_attention` (left `failed`), like one that
  clears for an outdated amount.
- **One "Payment in progress" rule** (`payment_in_progress`: pending,
  started in the last hour) for Staff cancel, Close as Unpaid and reporting
  a Problem; an abandoned checkout no longer blocks Staff cancelling.
- **Soft-deleted Orders** are left out of `awaiting_payment()` (so never
  reminded, struck, flagged or blocking) and of the dashboard's reported
  Problems (`in_awaiting_status()`, shared with `awaiting_payment()`).
- **Glossary:** new **Problem**; Order Status, Strike (no separate refusal
  Strike) and Open Delivery updated.
- **Tidy, no behaviour change:** `shared.notifications.email_staff`,
  `completion.farmer_and_carrier`, `arrive_with_photo_or_error` (was
  `arrived_refusal`), Rate Card rounding through `money()`, wording that
  called a Problem's shortfall "a split" or "a settlement" of Payouts.
- Portals: Report stays offered once overdue; a late-switched Buyer Pickup
  shows its last day to collect; an Unpaid Order tells the Buyer about the
  block.
**Why:** final code review of the marketplace-v3 branch; decisions recorded
on ticket 25.
**Migrations:** `businesses.0026_unpaid_block_lift` (`unpaid_block_lifted_at`,
permission `lift_unpaid_block`), `businesses.0027_switched_to_pickup_at`.
**API impact:** Buyer: new 409 on `POST v3/orders/` after Unpaid;
`report-problem/` no longer answers 409 after 24 hours; Order adds
`unchosen_choice_until` and `switched_to_pickup_at`. Mover: an offered
unchosen Delivery leaves `open-deliveries/`. Webhook outcome `flagged` for a
Payment clearing during an open Problem.
**Config/ops:** none (the deadlines command does one more sweep).
**Files:** `businesses/order_flow.py`, `problems.py`, `payment_window.py`,
`cancellation.py`, `lapses.py`, `completion.py`, `strikes.py`,
`arrival_photos.py`, `orders_v3.py`, `models.py`, the deadlines command,
`movers/releases.py`, `movers/open_deliveries.py`, `payments/service.py`,
`dashboard/marketplace_orders.py`, `marketplace_order_views.py`,
`rate_card.py`, templates, `shared/notifications.py`,
`shared/static/shared/orders_v3.js`, GLOSSARY.md.

### 2026-12-17 — Tickets 37 and 44 together
**What:** after merging ticket 44 onto ticket 37:
- `ORDER_PROBLEM_SETTLED_BY_STAFF` adds `caused_by: "staff"`, like ticket
  37's Order and Payment entries.
- The `_notify` alias ticket 38 kept in `businesses/order_flow.py` is gone;
  `completion.py` and `problems.py` call `notify_order`.
- `completion.who_carried` finds the Mover through `Delivery.objects.active()`
  (same rows as before).
**Why:** one audit shape for Staff actions on an Order; finish ticket 38's
tidy-up.
**Migrations:** none.
**API impact:** none.
**Config/ops:** none.
**Files:** `businesses/problems.py`, `businesses/completion.py`,
`businesses/order_flow.py`, `businesses/test_problem_settlement.py`.

### 2026-12-17 — A problem at arrival is settled by Staff (ticket 44)
**What:** reworks ticket 22's problem report.
- `POST /api/businesses/v3/orders/<id>/report-problem/` takes `kind`
  (`short`, `damaged` or `wrong`, required) and `note`. It works on any Order
  the Buyer is asked to pay for (Arrived, or a collected Buyer Pickup), within
  the 24 hours to pay, once, and not while a Payment started in the last hour
  is pending. The payment window stops: no reminder, no overdue Strike, `pay/`
  409, `pay_by` null.
- Staff **Settle** it on Marketplace Orders or the Order page: what the
  Buyer owes (full amount to nothing) and how much of the shortfall the
  Farmer's Payout bears; the Delivery Fee Payout of whoever carried it bears
  the rest. Amounts round half-up and must add up exactly. Audited
  `ORDER_PROBLEM_SETTLED_BY_STAFF`. Replaces **Complete order**
  (`staff_complete`, `ORDER_COMPLETED_BY_STAFF`, POST `action=complete`).
- Settling requests the Payment for the settled amount with a fresh 24
  hours (`payment_requested_at` reset, reminder and overdue cleared) and sends
  `order.problem_settled` to the Buyer, the Farmer and whoever carried it.
  When the Buyer pays, the Farmer's Payout is the produce less
  `farmer_shortfall` and the Delivery Fee Payout the fee less
  `delivery_fee_shortfall`. Settling at nothing completes the Order at once,
  with no Payment and no Payouts.
- A Payment started before the settlement isn't reused for the new amount;
  if it clears anyway it is flagged `needs_attention` for Staff (ticket 47),
  kept non-live, and completes nothing.
- v3 order objects add `problem_kind`, `problem_settled_at`,
  `farmer_shortfall`, `delivery_fee_shortfall`; `total` is the settled
  amount once settled. Portals: the Buyer's Report dialog asks what is
  wrong; Report shows on a collected Buyer Pickup too; Orders show the kind
  and the settlement.
**Why:** ticket 44 / ADR 0005: the Buyer pays on receipt, so a problem at
arrival is settled before the Payment, and Payouts come only from what the
Buyer pays.
**Migrations:** `businesses.0025_problem_settlement` (five columns and a
check constraint on `ORDER_TERMS`).
**API impact:** Buyer `report-problem/` requires `kind` (400 without it) and
has new 409 messages; v3 order objects (Buyer and Farmer) add four fields;
new notification kind `order.problem_settled`; Staff dashboard POST
`action=settle` replaces `complete`. v1/v2 unchanged.
**Config/ops:** none.
**Files:** `businesses/problems.py` (new), `businesses/models.py`,
`businesses/order_flow.py`, `businesses/completion.py`,
`businesses/payment_window.py`, `businesses/orders_v3.py`,
`payments/payouts.py`, `payments/service.py`, `shared/notifications.py`,
`dashboard/marketplace_orders.py`, `dashboard/marketplace_order_views.py`
and their templates (new `settle_problem_form.html`),
`shared/static/shared/orders_v3.js`, `businesses/static/businesses/dashboard.js`,
`businesses/templates/businesses/dashboard.html`; tests
`businesses/test_problem_settlement.py`, `shared/test_orders_v3.js`.

### 2026-12-17 — Every early end of an Order is audited; cancelling locks in order (ticket 37)
**What:**
- Every way a v3 Order ends early now writes one `AUDIT_LOGS` entry (target
  `ORDER_TERMS`, the Order's id, `user` the Buyer) naming who or what caused
  it in `caused_by` (`staff`, `buyer` or `system`), through
  `businesses/order_audit.py` `audit_order_ended`:
  - new: `ORDER_WITHDRAWN_BY_BUYER` (with `strike`),
    `ORDER_CANCELLED_BY_BUYER` (the unchosen-Delivery cancel, with the
    reason) and `ORDER_LAPSED` (an uncollected Buyer Pickup; `system`, with
    the reason and `strike`);
  - `ORDER_CANCELLED_BY_STAFF` and `ORDER_CLOSED_UNPAID_BY_STAFF` add
    `caused_by: "staff"`. A Staff cancellation is audited even when
    `cancel()` is called without a Staff member (it skipped the entry
    before).
- New `ORDER_SWITCHED_TO_BUYER_PICKUP` when a Buyer switches an unchosen
  Delivery to Buyer Pickup (old and new fulfilment and Delivery Fee).
- `PAYMENT_SORTED_BY_STAFF` adds `caused_by` and the `order_id`.
- `withdraw()` and `choose_after_unchosen()` take an optional `request`, so
  the entry records the Buyer's IP.
- Cancelling already took its locks in the documented order after ticket 46
  (the Order, its Payments, its Crop, its Delivery, its Trip); a test now
  checks it, and docs/ARCHITECTURE.md "Lock order" names the Crop's place.
- v3 has no refunds (ticket 47), so there is no refund to audit.
**Why:** a review found that only Staff cancellations were audited, and that
cancelling locked Deliveries and Trips before Payments.
**Migrations:** none.
**API impact:** none (response bodies unchanged).
**Config/ops:** none.
**Files:** `businesses/order_audit.py` (new), `businesses/order_flow.py`,
`businesses/orders_v3.py`, `businesses/cancellation.py`,
`businesses/payment_window.py`, `businesses/lapses.py`, `movers/releases.py`,
`payments/service.py`, `businesses/test_order_endings_audited.py` (new).

### 2026-12-17 — Tidy duplicated code (ticket 38)
**What:** Refactor only; behaviour unchanged.
- One "Arrived" handler for Movers and Farmers:
  `businesses.arrival_photos.arrived_refusal`.
- One way to release a Delivery: `movers.trip_progress.mark_released`
  (cancellation and `movers/releases.py`); cancellation finds the Delivery
  with `releases.active_delivery`.
- `Delivery.objects.active()` replaces the repeated `released_at__isnull=True`
  filter (`completion.who_carried` keeps its own until ticket 44 lands).
- Trip status numbers are defined once in `movers/models.py`
  (`TRIP_PLANNED`, `TRIP_IN_TRANSIT`, `TRIP_COMPLETED`); `money()` once in
  `businesses/order_flow.py` (`payments/my_payouts.py` imports it).
- `shared.routing.RoutingUnavailable` (a `RoutingError`) marks a missing key
  or an unreachable service; the Delivery Fee code checks the type, not the
  message, for its 503.
- `order_flow.BUYER_PICKUP` is the Fulfilment value; the unchosen answers are
  `order_flow.CANCEL` / `UNCHOSEN_CHOICES`, used by `movers/releases.py` and
  the Buyer's unchosen-choice serializer.
- `order_flow._notify` is public as `notify_order`; `_notify` stays as an
  alias for `completion.py` and in-flight tickets 37 and 44. Cancellation
  imports `release_stock` under its own name.
**Why:** Review findings from 2026-12-16 (duplicated code, string matching on
error messages, private helpers imported across modules).
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** `businesses/arrival_photos.py`, `businesses/cancellation.py`,
`businesses/delivery_fees.py`, `businesses/lapses.py`,
`businesses/order_flow.py`, `businesses/orders_v3.py`,
`businesses/payment_window.py`, `farmers/orders_v3.py`, `movers/models.py`,
`movers/open_deliveries.py`, `movers/operations.py`, `movers/releases.py`,
`movers/trip_progress.py`, `movers/trips_v3.py`, `payments/my_payouts.py`,
`shared/routing.py`; tests `shared/test_routing.py`,
`businesses/test_orders_v3.py`.

### 2026-12-17 — Remove refunds and amounts owed (ticket 47)
**What:**
- v3 has no refunds and records nothing a Farmer owes (ADR 0005). Deleted:
  `payments/refunds.py` (`Refund`, request, send, retry, the refund webhook
  handler and `process_refunds`), `OwedAmount`, the deductions from later
  Payouts (`deduct_owed`, `Payout.deducted`, the "less PHP … owed"
  description), the cancelled-in-flight Payout rule, the Xendit refund call
  and refund event, `RefundResult`/`RefundEvent`, the `refund.sent`
  notification kind, and the test helper `pay_first()`. Payouts are never
  reduced.
- **One flag for Staff:** `Payment.needs_refund` is now
  `Payment.needs_attention`. It is set when a Payment clears on an Order that
  can't be paid any more (webhook outcome `flagged`, was `refund`) and when
  Staff cancel an Order with a cleared Payment. Nothing else happens: no
  refund, no Payout. Staff sort it out by hand and press **Mark sorted out**
  with a note (`payment_sorted`, `payments.service.mark_sorted`, audited
  `PAYMENT_SORTED_BY_STAFF`) on Marketplace Orders or the Order's page.
- **Dashboard:** Marketplace Orders loses Refunds (Retry, Refund in full,
  Recent) and Amounts owed, and gains Payments for Staff to sort out. The
  Order page loses Refunds, amounts owed and "Owed taken out". The Payouts
  page lists "Payments for Staff to sort out".
- `process_order_deadlines` sends no refunds and no longer prints a Refunds
  line.
- A refund webhook (from a refund made by hand in Xendit) is still never read
  as a charge; it is answered `ignored`.
- Farmer portal: no "you owe" note, no "owed taken out" on Payouts. Buyer
  portal: the unchosen "cancel" confirmation shows the right message (it
  still checked for the old `refund` value).
- `Payout.Status.CANCELLED` stays, for old rows only; nothing sets it.
**Why:** buyers pay on receipt, so nothing in v3 is refunded or owed; tickets
40-46 had already removed every caller.
**Migrations:** `payments.0005_remove_refunds_and_owed` (drops `REFUNDS`,
`OWED_AMOUNTS` and `PAYOUTS.deducted`; renames `PAYMENTS.needs_refund` to
`needs_attention`, keeping flagged rows flagged).
**API impact:** `GET /api/farmers/payouts/` and `GET /api/movers/payouts/`
drop `owed_total`, `owed` and each Payout's `deducted` (mobile changelog
entry). The webhook's charge outcome `refund` is now `flagged`; refund
webhooks are `ignored`. Dashboard POST actions `retry_refund` and
`refund_payment` are gone; `payment_sorted` is new.
**Config/ops:** none. Register only e-wallet and Payout callbacks in Xendit.
**Files:** `payments/models.py`, `payments/payouts.py`, `payments/service.py`,
`payments/views.py`, `payments/xendit.py`, `payments/gateway.py`,
`payments/my_payouts.py`, `payments/refunds.py` (deleted),
`businesses/cancellation.py`, `process_order_deadlines`,
`shared/notifications.py`, `dashboard/marketplace_orders.py`,
`dashboard/marketplace_order_views.py`, `dashboard/payouts.py` and their
templates, `farmers/static/farmers/orders_web.js`, the Farmer and Buyer
dashboard templates, `businesses/static/businesses/dashboard.js`; docs.
ARCHITECTURE.md §20 gap 15 removed: nothing pay-first remains.

### 2026-12-17 — The payment window, overdue Orders and Unpaid (ticket 43)
**What:** the Buyer has 24 hours from the Payment request (Arrived, or a
Buyer Pickup's Picked Up) to pay.
- `process_order_deadlines` reminds the Buyer once, 4 hours before the 24
  hours run out (`order.payment_reminder`).
- When they run out (`payment_overdue_at` is set): the Buyer gets one
  `late_payment` Strike and `order.payment_overdue`, and Staff get one email
  (`STAFF_ALERT_EMAILS`) per Order. Each Order is locked and stamped, so a
  second run changes nothing. A reported problem pauses the window.
- The Order stays Arrived (or Picked Up) and can still be paid; a late
  Payment completes it and sends the Payouts as usual.
- While a Buyer has an overdue, unpaid Order, `POST v3/orders/` is refused
  (409 `"Your Payment for an earlier Order is overdue. Pay for it before
  proposing a new Order."`). Paying it lifts this.
- **Unpaid**, a new final Order Status: Staff close an overdue Order as
  Unpaid from Marketplace Orders (new "Overdue Payments" table) or the
  Order's page. Audited (`ORDER_CLOSED_UNPAID_BY_STAFF`); Buyer, Farmer and
  carrier get `order.unpaid`. It can't be paid after that (`pay/` 409), and
  nobody is paid. Refused while a Payment the Buyer started in the last hour
  is pending. Money that clears later is flagged `needs_refund` as before.
  A closed Order no longer stops the Buyer proposing.
- v3 order objects (Buyer and Farmer) add `pay_by` and `payment_overdue_at`.
  The portals show "Pay … by …", the overdue warning and Unpaid.
**Why:** ticket 43 / ADR 0005: with pay on receipt, a Buyer who never pays
leaves the Farmer and Mover unpaid, so not paying must have consequences and
Staff need a way to close the Order.
**Migrations:** `businesses.0024_payment_window_and_unpaid` (two nullable
columns, the `unpaid` status and the `late_payment` Strike reason).
**API impact:** Buyer and Farmer v3 order objects add `pay_by` and
`payment_overdue_at`; status may be `unpaid`; new notification kinds
`order.payment_reminder`, `order.payment_overdue`, `order.unpaid`; Buyer
`v3/orders/` can answer 409 for an overdue Buyer. v1/v2 unchanged.
**Config/ops:** none new; the alert uses `STAFF_ALERT_EMAILS` and the
existing `process_order_deadlines` schedule (every 15 minutes).
**Files:** `businesses/payment_window.py` (new), `businesses/models.py`,
`businesses/order_flow.py`, `businesses/management/commands/process_order_deadlines.py`,
`shared/notifications.py`, `dashboard/marketplace_orders.py`,
`dashboard/marketplace_order_views.py` and their templates,
`shared/static/shared/orders_v3.js`; tests `payments/test_payment_window.py`,
`shared/test_orders_v3.js`.

### 2026-12-17 — Orders that never get going (ticket 45)
**What:**
- **Unchosen Delivery:** on its Pickup Date the Buyer still chooses between
  cancelling and Buyer Pickup (ticket 23), and neither moves any money. The
  cancel choice is now called `cancel` (was `refund`). Cancelling is free and
  gives no Strike: it isn't the Buyer's fault. It no longer goes through
  `cancellation.cancel()` (no Payment lookup, no refund, nothing owed);
  `Requester.UNCHOSEN` is gone. Switching makes it a Buyer Pickup with no
  Delivery Fee, out of the Open Deliveries, as before.
- **Uncollected Buyer Pickup:** an Accepted Buyer Pickup not Picked Up within
  3 days after its Pickup Date becomes **Lapsed** (`process_order_deadlines`,
  new `businesses/lapses.py`). Its stock goes back to the Crop, the Buyer
  gets one `uncollected_pickup` Strike, and the Buyer and Farmer get
  `order.lapsed`. Each Order lapses once, however often the command runs.
- Portals: the Buyer's next step on an Accepted Buyer Pickup gives the last
  day to collect it; a Lapsed Order reads "Lapsed: not collected within 3
  days after the Pickup Date."; the unchosen dialog sends `cancel` and says
  cancelling gives no Strike.
**Why:** ticket 45 reworks tickets 10 (Lapsed now means a Buyer Pickup never
collected) and 23 (no refunds) for pay on receipt (ADR 0005).
**Migrations:** businesses.0023_uncollected_pickup_strikes (choices only;
renumbered after ticket 46's `0022_staff_cancellation_strike`).
**API impact:** `POST /api/businesses/v3/orders/<id>/unchosen-choice/` takes
`"cancel"` instead of `"refund"` (`"refund"` is 400). v3 Orders can be
`lapsed` again, with `order.lapsed` sent to Buyer and Farmer. Mobile apps:
see farmers/MOBILE_API_CHANGELOG.md.
**Config/ops:** none new; `process_order_deadlines` must still run every 15
minutes, and now prints "Uncollected Buyer Pickups: N lapsed."
**Files:** `businesses/lapses.py` (new), `businesses/models.py`,
`businesses/management/commands/process_order_deadlines.py`,
`businesses/orders_v3.py`, `businesses/cancellation.py`, `movers/releases.py`,
`shared/static/shared/orders_v3.js`,
`businesses/templates/businesses/dashboard.html`; tests
`businesses/test_lapsed_pickups.py` (new), `movers/test_releases.py`,
`shared/test_orders_v3.js`, `dashboard/test_marketplace_order_pages.py`.

### 2026-12-17 — Staff cancellations move no money (ticket 46)
**What:** Staff can cancel any v3 Order before it is Completed (Proposed,
Accepted, Picked Up or Arrived), at the Buyer's or the Farmer's request, and
it moves no money.
- No refund and no amount owed against the Farmer's future Payouts; whoever
  already carried the Order earns nothing. `cancel()` no longer calls the
  refund or amount-owed code (`refund_amount` and `settle_farmer_payout` are
  gone from `businesses/cancellation.py`); the code itself stays until
  ticket 47.
- Refused while the Order's Payment is in progress at the gateway
  (`pending`): "The Buyer's Payment is in progress at the gateway. Cancel
  once it has failed; if it clears, the Order is Completed." An Order with a
  cleared Payment (only the old pay-first state, left Accepted by ticket 41)
  is cancelled without a refund; the Payment is flagged `needs_refund` for
  Staff.
- Staff decide whether the Buyer gets a Strike: a **Give the Buyer a Strike**
  checkbox on Marketplace Orders and on an Order's page records a
  `staff_cancellation` Buyer Strike with the reason and the Staff member.
- "Who asked" reads "The Farmer asked" / "The Buyer asked" (values
  unchanged). The audit `ORDER_CANCELLED_BY_STAFF` records `strike` instead
  of a refund amount. The Buyer's `order.cancelled` says nothing was paid and
  whether a Strike was recorded; a Mover who already picked it up is told no
  Delivery Fee is paid.
- Stock (before pickup), the freed Delivery and its Trip, and the
  notifications to Buyer, Farmer and Mover work as before.
**Why:** ticket 46 / ADR 0005: Buyers pay on receipt and paying completes the
Order, so a cancellable Order has nothing paid to give back.
**Migrations:** `businesses.0022_staff_cancellation_strike` (choices only).
**API impact:** none on the mobile APIs. Dashboard `cancel` POST takes an
optional `strike`.
**Config/ops:** none.
**Files:** `businesses/cancellation.py`, `businesses/models.py`,
`dashboard/marketplace_orders.py`, both Marketplace Orders templates,
`businesses/test_cancellation.py`, `payments/tests.py`, docs
(ARCHITECTURE.md, API_GUIDE.md, dashboard/ADMIN_GUIDE.md, user-flow
diagrams 03, 04, 06 and 07).

### 2026-12-17 — A Buyer's record for Farmers and Movers (ticket 48)
**What:** Farmers and Movers see a Buyer's record before committing: the
Buyer's **Strike** count and number of **Completed Orders** (v3 Orders in
`completed`, deleted ones not counted).
- Every Farmer v3 Order (`/api/farmers/v3/orders/…`) and each Open Delivery
  (`GET /api/movers/open-deliveries/`) adds `buyer_record`:
  `{"strikes": n, "completed_orders": n}`. Nothing else about the Buyer is
  exposed.
- New `businesses/buyer_record.py`: `with_buyer_record` annotates the
  counts as subqueries (no extra query per row); `buyer_record_data` reads
  them.
- Farmer portal: each Order card shows "Buyer's record". Mover portal: each
  Open Delivery shows it under the Delivery Fee.
**Why:** ticket 48 / ADR 0005: with pay on receipt, the Farmer and the Mover
carry the risk of a Buyer not paying.
**Migrations:** none.
**API impact:** Farmer v3 order objects and Mover Open Delivery objects add
`buyer_record` (additive; see `farmers/MOBILE_API_CHANGELOG.md`). Buyer API
and v1/v2 unchanged.
**Config/ops:** none.
**Files:** `businesses/buyer_record.py` (new), `farmers/orders_v3.py`,
`movers/open_deliveries.py`, `shared/static/shared/orders_v3.js`,
`movers/static/movers/dashboard.js`; tests `businesses/test_buyer_record.py`,
`shared/test_orders_v3.js`.

### 2026-12-17 — Buyer Strikes, starting with withdrawals (ticket 42)
**What:** a **Strike** can now be recorded against a Buyer as well as a
Mover.
- New `BUYER_STRIKES` table (`businesses.BuyerStrike`): Buyer, Order, reason,
  note, the Staff member who recorded it (empty when automatic), created at.
  At most one Strike per Order and reason. `businesses/strikes.py` holds
  `strike_buyer()`, which tickets 43, 45 and 46 call with their own reasons,
  and the 24-hours-before-the-Pickup-Date cut-off now shared with a Mover's
  late release.
- Withdrawing is free while the Order is Proposed, and once Accepted until
  24 hours before the start of the Pickup Date. Later it records a
  `late_withdrawal` Strike. Picked Up or later can't be withdrawn (409 `"Only
  a Proposed or Accepted Order can be withdrawn."`). Stock, the chosen
  Delivery and the notifications work as before (ticket 40).
- `withdraw/` answers with `"strike": true/false`; the Buyer's order object
  has `withdraw_free_until`. The Buyer portal warns before a withdrawal that
  records a Strike and says when one was recorded.
- Staff: Marketplace Orders lists Buyer Strikes (per-Buyer count with their
  Business and the latest, then the 50 most recent); an Order's page shows
  its Buyer Strikes.
**Why:** ticket 42 / ADR 0005: with pay on receipt, Farmers and Movers carry
the risk of a Buyer letting an Order down, and Strikes are how Staff judge it.
**Migrations:** `businesses.0020_buyer_strikes`.
**API impact:** Buyer `v3/orders/<id>/withdraw/` adds `strike` and a new 409
message; Buyer v3 order objects add `withdraw_free_until`. Farmer and Mover
APIs unchanged; v1/v2 unchanged.
**Config/ops:** none.
**Files:** `businesses/models.py`, `businesses/strikes.py` (new),
`businesses/order_flow.py` (`withdraw`), `businesses/orders_v3.py`,
`movers/releases.py` (uses the shared cut-off), `dashboard/marketplace_orders.py`,
`dashboard/marketplace_order_views.py` and their templates,
`shared/static/shared/orders_v3.js`, `businesses/static/businesses/dashboard.js`;
tests `businesses/test_buyer_strikes.py`, `shared/test_orders_v3.js`.

### 2026-12-17 — Paying first is removed from v3 (ticket 41)
**What:** the cleanup after tickets 39 and 40. Nothing in v3 pays before
receipt, so what only served that flow is deleted.
- **No Paid status.** Order Statuses are Proposed, Accepted, Picked Up,
  Arrived, Completed, or ending Declined, Withdrawn, Lapsed or Cancelled (the
  `ORDER_TERMS` check constraint now allows only these). An Order left Paid
  by the old flow goes back to Accepted, keeping its Payment and history.
  `mark_picked_up()` takes only Accepted; a Buyer Pickup is never completed
  by `picked-up/` (the Paid path of `collect_buyer_pickup` is gone).
  `mark_paid()` always completes or raises: a second Payment clearing on a
  Completed Order is flagged `needs_refund`.
- **No confirm step, no automatic completion, no unpaid lapse.**
  `POST /api/businesses/v3/orders/<id>/confirm/` is removed (404), `confirm_by`
  is gone from the v3 Order object, and `process_order_deadlines` no longer
  lapses Orders (`lapse_due_orders`) or completes Arrived ones
  (`complete_due_arrivals`). Paying is the only way a Buyer completes an
  Order. Staff completing a reported problem never pays anyone out.
- **No Preorder Payout wait.** A Preorder's Farmer Payout goes out when the
  Payment clears; the `waiting` Payout status, `release_ready_preorders`, the
  release on reporting Ready for Delivery and the dashboard's "Waiting for
  the harvest" table are gone. Any waiting Payout becomes pending.
- `order.paid` and `order.arrived` notification kinds removed (not sent since
  ticket 40). `order.lapsed` stays for ticket 45. `CONFIRM_WINDOW` is now
  `REPORT_WINDOW` (24 hours to report a problem).
- Portals: no Confirm button, no Paid step or `paid` status handling; the
  Farmer's "Buyer collected it" always asks the Buyer to pay. Staff dashboard
  and ADMIN_GUIDE copy describe paying on receipt (no Paid Orders, no
  auto-completion, unchosen Deliveries counted from acceptance).
- Refunds, amounts owed and the `pay_first()` test helper stay (tickets
  45-47); `pay_first()` now leaves the Order Accepted.
**Why:** ADR 0005; ticket 41.
**Migrations:** `businesses.0021_remove_paid_status` (Paid → Accepted, status
choices and check constraint), `payments.0004_remove_waiting_payouts`
(waiting → pending, status choices).
**API impact:** removed: Buyer `v3/orders/<id>/confirm/`, the `confirm_by`
field, the `paid` Order status (and `?status=paid` matches nothing), the
`waiting` Payout status, `order.paid` / `order.arrived` kinds. Mobile apps:
see `farmers/MOBILE_API_CHANGELOG.md`. v1/v2 unchanged.
**Config/ops:** run `migrate`; any waiting Payout is sent by the next
`process_order_deadlines` run.
**Files:** `businesses/models.py`, `businesses/order_flow.py`,
`businesses/completion.py`, `businesses/cancellation.py`,
`businesses/orders_v3.py`, `businesses/api_urls.py`,
`businesses/management/commands/process_order_deadlines.py`,
`payments/payouts.py`, `payments/models.py`, `payments/service.py`,
`payments/my_payouts.py`, `farmers/marketplace.py`, `farmers/crop_stages.py`,
`shared/notifications.py`, `dashboard/payouts.py`,
`dashboard/marketplace_orders.py`, `dashboard/marketplace_order_views.py`,
dashboard templates, `shared/static/shared/orders_v3.js`,
`businesses/static/businesses/dashboard.js`,
`farmers/static/farmers/orders_web.js`, tests.

### 2026-12-17 — Delivered Orders are paid for on arrival (ticket 40)
**What:** the rest of paying on receipt (ADR 0005), for Orders a Mover or the
Farmer carries. No v3 Order is paid before pickup any more.
- An Accepted Order a Mover carries is an **Open Delivery** at once; Movers
  choose it, put it on a Trip, release it, and Staff record no-shows, all
  while it is Accepted (these used to need Paid).
- The Mover, or the Farmer who delivers, marks an **Accepted** Order Picked
  Up with no Payment. **Arrived** (with the photo) sets
  `payment_requested_at` and sends the Buyer `order.payment_requested` for
  produce plus Delivery Fee, instead of `order.arrived`.
- The Buyer can `pay/` a delivered Order only while it is Arrived and no
  problem is reported. When the Payment clears it becomes **Completed**
  exactly once (recorded by `system`), and the Farmer's Payout and the
  Delivery Fee Payout to whoever carried it are scheduled once each, in that
  transaction. A Preorder's Payout goes out at once too.
- Paying is the confirmation of receipt: `confirm/` refuses an Order whose
  Payment was requested, `confirm_by` stays `null`, and the deadlines command
  no longer completes Arrived Orders or lapses Accepted ones. Staff
  completing a reported problem on an unpaid Order send no Payouts.
- Withdrawing an Accepted Order releases a Delivery a Mover chose (it leaves
  its Trip, and the Mover gets `order.withdrawn`). Staff can cancel Accepted
  Orders; with nothing paid, nothing is refunded or owed. The unchosen
  Delivery choice is now cancel (still sent as `"refund"`) or Buyer Pickup
  with no Delivery Fee, and moves no money.
- Portals: the Buyer sees Pay (and Report a problem) on an Arrived Order and
  no Pay on an Accepted one; the Farmer sees "Picked up" on an Accepted Order
  they deliver; the Mover portal acts on Accepted Deliveries. Steps leave out
  Paid unless an Order was paid first. Dashboard copy updated.
- Left in place for ticket 41: the Paid status, `lapse_due_orders` (now
  returns 0), the confirm endpoint and the 24-hour completion (both only for
  Orders paid first), the Preorder Payout wait. Refunds and amounts owed stay
  for tickets 45-47.
**Why:** ADR 0005 / ticket 25: the Buyer pays once the produce reaches them.
**Migrations:** none.
**API impact:** Mover `open-deliveries/`, `choose/`, `v3/deliveries/`,
`v3/trips/`, `picked-up/` and `release/` work on Accepted Orders (chosen
Delivery `status` is `accepted`, not `paid`). Farmer `picked-up/` on a
Farmer-delivered Order takes an Accepted Order. `arrived/` (Mover and Farmer)
sets `payment_requested_at`. Buyer `pay/` takes an Arrived delivered Order
(409 before; new messages), `confirm/` answers 409 for Orders paid on
receipt, `withdraw/` frees a chosen Delivery. `order.paid`, `order.arrived`
and `order.lapsed` are no longer sent. v1/v2 unchanged.
**Config/ops:** none.
**Files:** `businesses/order_flow.py`, `businesses/completion.py`,
`businesses/cancellation.py`, `businesses/orders_v3.py`,
`movers/open_deliveries.py`, `movers/trips_v3.py`, `movers/trip_progress.py`,
`movers/releases.py`, `movers/models.py` (docstring),
`dashboard/marketplace_order_views.py` and templates,
`businesses/management/commands/process_order_deadlines.py`,
`payments/payouts.py` (docstring), portal JS and templates,
`payments/test_pay_on_arrival.py` and reworked tests.

### 2026-12-17 — A Buyer Pickup is paid for at pickup (ticket 39)
**What:** the first slice of paying on receipt (ADR 0005), for Buyer Pickup
Orders only. Delivered Orders still pay first until ticket 40.
- Accepting a Buyer Pickup asks for no Payment, and it never lapses unpaid.
- The Farmer's `picked-up/` moves an **Accepted** Buyer Pickup to Picked Up
  with no Payment, sets the new `payment_requested_at`, and notifies the
  Buyer (`order.payment_requested`) to pay the produce total (no Delivery
  Fee).
- The Buyer can `pay/` a Buyer Pickup only while it is Picked Up. When the
  Payment clears, the Order becomes **Completed** exactly once (recorded by
  `system`) and the Farmer's Payout is scheduled once; a Preorder's goes out
  at once, without waiting for Ready for Delivery.
- A Buyer Pickup already Paid (a Delivery switched to Buyer Pickup, ticket 23)
  still completes in the one `picked-up/` call.
- Buyer portal: a Pay button on a Picked Up Buyer Pickup, none on an Accepted
  one. Farmer portal: "Buyer collected it" on an Accepted Buyer Pickup.
**Why:** ADR 0005 / ticket 25: the Buyer pays once the produce reaches them.
**Migrations:** `businesses/0019_payment_requested` (nullable column).
**API impact:** Buyer and Farmer v3 Order objects add `payment_requested_at`.
`POST /api/farmers/v3/orders/{id}/picked-up/` on a Buyer Pickup now takes an
Accepted Order (no longer a Paid one) and answers `picked_up`, not
`completed`. `POST /api/businesses/v3/orders/{id}/pay/` refuses an Accepted
Buyer Pickup (409) and accepts a Picked Up one. New notification kind
`order.payment_requested`. v1/v2 unchanged.
**Config/ops:** none.
**Files:** `businesses/order_flow.py` (`check_payable`, `mark_paid`,
`payment_total`, `accept`, `lapse_due_orders`, `terms_data`),
`businesses/completion.py` (`collect_buyer_pickup`), `businesses/models.py`,
`farmers/orders_v3.py`, `payments/payouts.py` (`schedule_farmer_payout`),
`shared/notifications.py`, `shared/static/shared/orders_v3.js`,
`businesses/static/businesses/dashboard.js`,
`farmers/static/farmers/orders_web.js`, `payments/test_pay_at_pickup.py`.

### 2026-12-17 — The mobile API changelog catches up (ticket 36, docs only)
**What:** `farmers/MOBILE_API_CHANGELOG.md` now records the redesign's
mobile-visible changes, each dated and saying what the app must change:
- V1 and V2 `register/` answer `400` on `phonenumber` for a number another
  active Account holds (2026-12-15); Verification Codes may be lowercase.
- Editing a calendar keeps the reported stage (`calendar_status`); new
  `crop_stage` on `listings/<id>/calendar/` (2026-12-15).
- New `farmer_delivers` (boolean) on listings (2026-12-15).
- New `payout-number/` (2026-12-15), `payouts/` (2026-12-16) and the Farmer's
  v3 Orders, with the v3 Order object's field names and types after tickets
  27 and 32.
- The Mover API is `/api/movers/`; `/api/logistics/` is deprecated. The
  older entries (password change, notifications, Mover V2 registration,
  pagination, messaging) now point to `/api/movers/`, so nothing sends clients
  to the old prefix. Undated 2026-12-17 headings got their date, and the
  ticket 32 entry moved up with them.
**Why:** the 2026-12-16 review found the redesign had not updated the mobile
changelog, which the project rules require for every Farmer API change.
**Migrations:** none. **API impact:** none (docs only).
**Files:** `farmers/MOBILE_API_CHANGELOG.md`, `docs/ARCHITECTURE.md`.

### 2026-12-17 — Own Payout lists and user-flow diagrams kept (ticket 35)
**What:** decision recorded, no code change. The Farmer and Mover Manager
own-Payout lists (`GET /api/farmers/payouts/`, `GET /api/movers/payouts/`)
and the diagrams in `docs/user-flows/` stay, and the marketplace spec now
records them. Late-Payment refunds are not kept; ticket 47 removes them.
**Why:** the 2026-12-16 review found them built with no ticket asking for
them.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** docs/ARCHITECTURE.md, `.scratch/marketplace-redesign/spec.md`

### 2026-12-17 — Three "logistics" names kept on purpose (ticket 34)
**What:** decision recorded, no code change. The Mover app's Django label
`logistics`, the legacy role value `Logistics_Manager` (still accepted by
Mover registration) and the `logistics/` R2 folder for Mover documents stay.
ARCHITECTURE.md §4 lists them as deliberate exceptions to the Mover rename.
**Why:** each protects existing data (migration history, content types and
permissions; older mobile apps; stored files and upload tokens), and none is
visible to users.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** docs/ARCHITECTURE.md

### 2026-12-17 — Trips check the Vehicle's weight cap only (ticket 33)
**What:** decision recorded, no code change. A Trip is held to the Vehicle's
weight cap only; `max_volume_capacity_m3` is information only, because Orders
carry no volume. Ticket 21 no longer asks for a volume check.
**Why:** the 2026-12-16 review found ticket 21 asked for both caps while only
weight was built. Revisit if Movers report full vehicles below their weight
cap.
**Migrations:** none
**API impact:** none; the Vehicle field tables in API_GUIDE.md now say the
volume cap is not enforced.
**Config/ops:** none
**Files:** docs/ARCHITECTURE.md, API_GUIDE.md, GLOSSARY.md

### 2026-12-17 — Preorders take their stock at harvest (ticket 26)
**What:** when the Farmer enters or edits a Crop's stock, its accepted
Preorders are taken from that stock first, so ordinary Orders can only buy
what is left (100 kg expected, 80 kg preordered, 100 kg entered: 20 kg left,
not 100).
- Each Preorder is taken once (`ORDER_TERMS.preorder_taken_kg`), even when the
  stock is edited again or two edits happen at once (the Preorders are locked
  before the Crop).
- A harvest smaller than the Preorders sets stock to zero, alerts the Farmer
  (`preorder.short`) and emails `STAFF_ALERT_EMAILS` to settle the shortfall
  by hand. A later stock entry finishes the short Preorders first.
- A Preorder accepted after the harvest takes its stock at acceptance (409 if
  there is not enough).
- Withdrawing, lapsing or cancelling a Preorder before pickup returns exactly
  what it took.
**Why:** the review of ticket 11 found a Crop could be sold twice: Preorders
held no stock once the harvest came in.
**Migrations:** `businesses/0017_preorder_taken_kg` (new column, default 0,
and a check that it stays between 0 and the quantity).
**API impact:** `PATCH /api/farmers/listings/{id}/` returns the stock left
after Preorders; new notification kind `preorder.short`. No request or
response shape changed.
**Files:** `businesses/order_flow.py` (`enter_stock`, `waiting_preorders`,
`alert_preorder_shortfall`, `release_stock`, `accept`), `businesses/models.py`,
`farmers/marketplace.py`, `shared/notifications.py`,
`businesses/test_preorder_stock.py`.

### 2026-12-17 — Arrival photos aren't left behind when Arrived fails (ticket 29)
**What:** `POST /api/movers/v3/deliveries/<id>/arrived/` and `/api/farmers/v3/orders/<id>/arrived/` copy the photo to its Delivery key and then mark the Order Arrived through `businesses.arrival_photos.arrive_with_photo()`. If marking Arrived fails after the copy (for example another request marked it first), the copy is deleted and the pending upload is kept; on success the pending upload is deleted, as before. `store_photo()` is gone.
**Why:** the 2026-12-16 review found the copy stayed in storage with nothing pointing to it when Arrived failed (fth-r2-upload: on any failure, delete the copies made).
**Migrations:** none.
**API impact:** after a failed `arrived/`, the same `photo` token can be sent again while valid (1 hour); before, the uploaded file was already gone. Responses are unchanged. No mobile action needed.
**Config/ops:** none.
**Files:** `businesses/arrival_photos.py`, `movers/trips_v3.py`, `farmers/orders_v3.py`, tests in `movers/test_trips_v3.py`.

### 2026-12-17 — Code uses the glossary's words for Carrier and choosing (ticket 32)
**What:** a rename only; behaviour is unchanged.
- **Carrier** now only means a Driver with a Vehicle. The party paid the Delivery Fee (the Mover, or the Farmer) is "whoever carried the Order": `carrier_of` is now `who_carried` (`businesses/completion.py`), and `schedule_delivery_fee_payout` takes `carried_by`. Staff pages and the Buyer portal say "whoever carried it" instead of "the carrier".
- A Mover **chooses** an Open Delivery:
  - `claim()` is now `choose()`, and `ClaimDeliveryView` is now `ChooseDeliveryView`.
  - `Delivery.claimed_by` / `claimed_at` are now `chosen_by` / `chosen_at` (reverse name `chosen_deliveries`).
  - The notification kind `delivery.claimed` is now `delivery.chosen`.
- A Delivery no Mover chose is **unchosen**:
  - `OrderTerms.unclaimed_alerted_at` / `unclaimed_offered_at` are now `unchosen_*`.
  - The notification kind `delivery.unclaimed` is now `delivery.unchosen`.
  - `POST v3/orders/<id>/unclaimed-choice/` is now `unchosen-choice/`, and the Buyer's `unclaimed_choice_open` is now `unchosen_choice_open`.
  - The Python helpers are now `alert_unchosen`, `offer_unchosen_choice`, `choose_after_unchosen` and `long_unchosen`.
- Test Movers are no longer named "Carrier", and the throttle notes say "mobile networks".

**Why:** the 2026-12-16 review found that the code used "carrier" for the payee and "claim" for choosing, which clashes with GLOSSARY.md. v3 isn't released yet, so renaming now costs little.
**Migrations:** logistics.0012_delivery_chosen_by and businesses.0018_unchosen_deliveries (RenameField, so the data is kept); api.0024_delivery_chosen_kinds (rewrites stored notification kinds; reversible).
**API impact:** v3 only, which is unreleased: the Mover's chosen Delivery field `claimed_at` is now `chosen_at`; the Buyer's endpoint and field are renamed as above; the notification kinds are now `delivery.chosen` and `delivery.unchosen`. v1/v2 are unchanged.
**Files:** businesses/completion.py, cancellation.py, models.py, orders_v3.py, api_urls.py, order_flow.py, arrival_photos.py, process_order_deadlines, Buyer portal JS/HTML; movers/models.py, open_deliveries.py, releases.py, trips_v3.py, api_urls.py; payments/payouts.py; shared/notifications.py, throttles.py, static/shared/orders_v3.js; dashboard Marketplace Orders views and templates; the tests; API_GUIDE.md, ARCHITECTURE.md, ADMIN_GUIDE.md, CODEBASE_GUIDE.md, WALKTHROUGH.md, README.md and the user-flow diagrams.

### 2026-12-17 — Throttles and explicit authentication on the new endpoints (ticket 28)
**What:**
- The Xendit webhook has its own throttle, `payment_webhook_ip` (600/minute per IP, `THROTTLE_PAYMENT_WEBHOOK_IP`). Wrong-token requests count, and are still answered `401`.
- v3 `photo-slot/` and `arrived/` for Movers and Farmers share the `arrival_photo` throttle (120/hour per user, `THROTTLE_ARRIVAL_PHOTO`).
- The Payout-number, own-Payouts and Buyer/Mover profile views now name their authentication and permission classes themselves, in one subclass per role (`FarmerPayoutNumberView`, `MoverPayoutNumberView`, `FarmerPayoutsView`, `MoverPayoutsView`, `BuyerProfileView`, `MoverProfileView`). The shared bases authenticate nobody, and routes no longer pass `authentication_classes`.

**Why:** the 2026-12-16 review found these public or upload endpoints unthrottled, and these views relying on their route for authentication.
**Migrations:** none. **API impact:** new `429` answers past the rates above; no other change.

### 2026-12-17 — Emptied Trips are kept on record (ticket 31)
**What:**
- A Planned v3 Trip left with no Deliveries (after a release or a Staff cancellation) is now soft-deleted (`DELIVERY_TRIPS.deleted_at`) instead of deleted, so its Driver, Vehicle and planner stay on record.
- Removed Trips are left out of `GET /api/movers/trips/` and don't hold their Carrier: `DeliveryTrip.objects.in_progress()` (Planned or In transit, not removed) is used for every "active trip" check, and `uq_driver_one_trip_in_progress` now ignores removed Trips.
- Amounts owed (the ticket's second part) are unchanged: ticket 47 removes them.
**Why:** the 2026-12-16 review found Trips hard-deleted against the soft-delete rule.
**Migrations:** logistics.0013_trip_soft_delete (adds `deleted_at`, rebuilds `uq_driver_one_trip_in_progress` with `deleted_at IS NULL`).
**API impact:** none on the wire; an emptied Trip still disappears from the Mover's list as before. No mobile action needed.
**Config/ops:** run `migrate`.
**Files:** `movers/models.py`, `movers/trip_progress.py`, `movers/operations.py`, `movers/migrations/0013_trip_soft_delete.py`, tests in `movers/test_releases.py`, `businesses/test_cancellation.py`.

### 2026-12-17 — Movers see the OpenStreetMap credit with every road distance (ticket 30)
**What:**
- Open and chosen Delivery objects (`GET /api/movers/open-deliveries/`, `POST …/choose/`, `GET /api/movers/v3/deliveries/` and the v3 Delivery steps) carry `route_attribution`: "© OpenStreetMap contributors" whenever `distance_km` is set, else `null`. This matches the Buyer's and Farmer's Order.
- The Trip object carries `route_attribution`: the credit on v3 Trips, `null` on v1 Trips.
- The Mover portal shows "12.4 km by road (© OpenStreetMap contributors)" on Open deliveries and My deliveries (which showed no distance before), and the credit under a v3 Trip's drop-off route. The text comes from the new `ordersV3.roadDistance()` in `shared/orders_v3.js`, which the Mover dashboard now loads.
**Why:** ticket 13 requires every shown route to credit OpenStreetMap; the 2026-12-16 review found the Mover side did not.
**Migrations:** none.
**API impact:** new `route_attribution` field on Mover Open/chosen Delivery and Trip objects (additive). No mobile action needed; Mover apps that show a distance should show the credit with it.
**Config/ops:** none.
**Files:** `movers/open_deliveries.py`, `movers/operations.py`, `movers/static/movers/dashboard.js`, `movers/templates/movers/dashboard.html`, `shared/static/shared/orders_v3.js`; tests in `movers/test_open_deliveries.py`, `movers/test_trips_v3.py`, `movers/test_web.py`, `shared/test_orders_v3.js`.

### 2026-12-17 — Money stays Decimal and rounds half-up (ticket 27)
**What:**
- `GET /api/farmers/payouts/` and `/api/movers/payouts/` return amounts, deductions and totals as Decimals rounded half-up to 0.01 instead of floats.
- Amounts sent to Xendit (charges, Payouts, refunds) are the stored Decimal written exactly into the JSON body; a float amount is refused with `TypeError`.
- The Staff Rate Card rounds half-up (`49.125` → `49.13`, was `49.12`).
- A Rate Card save locks the bands (`select_for_update`) inside its transaction, so concurrent saves take turns and the audit "before" values are what was actually replaced.
**Why:** the 2026-12-16 review found these breaking the money rules (Decimal, never float; half-up; row locks inside a transaction).
**Migrations:** none.
**API impact:** Payout list values are Decimals server-side; DRF still writes them as JSON numbers, so the wire format is unchanged. No mobile action needed.
**Config/ops:** none.
**Files:** `payments/my_payouts.py`, `payments/xendit.py`, `dashboard/rate_card.py`, tests in `payments/test_my_payouts.py`, `payments/tests.py`, `businesses/test_orders_v3.py`.

### 2026-12-17 — Buyers pay on receipt (design only, docs only)
**What:** A design interview on ticket 25 changed when the Buyer pays in v3.
- The Payment is now requested at Arrived (Picked Up for a Buyer Pickup), and paying confirms receipt. A reported problem is settled by Staff first.
- Payouts come only from what the Buyer pays. Buyers now get Strikes, and v3 has no refunds.
- Recorded in [ADR 0005](adr/0005-buyers-pay-on-receipt.md), with a pointer from ADR 0002.
- GLOSSARY.md updated: Payment, Payout, Order Status (new lifecycle; Lapsed redefined; Unpaid added), Open Delivery, Strike, Preorder.
- The decisions are recorded on `.scratch/marketplace-redesign/issues/25-buyer-pays-on-receipt.md`.

The v3 code still implements paying first. Build tickets come next.
**Why:** the code review of 2026-12-16 found that refunds before arrival kept landing on whoever had already been paid. The worst case was a Farmer charged when no Mover chose the Delivery.
**Migrations:** none. **API impact:** none yet; v3 Orders will change when built.
**Files:** GLOSSARY.md, docs/adr/0002 and 0005.

### 2026-12-16 — Tests for six untested rules
**What:** added tests (no app code changed):
- A Buyer can't withdraw a Paid Order (`businesses/test_cancellation.py`).
- Staff in a group without `businesses.manage_orders` can't cancel, record a
  no-show or refund from either Marketplace Orders page
  (`dashboard/test_marketplace_order_pages.py`).
- Another Buyer or Farmer gets 404 on an Order's detail; another Farmer
  can't decline it (404); an Accepted Order can't be declined (409)
  (`businesses/test_orders_v3.py`).
- A Mover with no Payout number gets their Delivery Fee once they add one
  (`businesses/test_completion.py`).
- A Farmer's mailed recovery code signs them in, once
  (`shared/test_account_rules.py`).
**Why:** gaps found in the test review.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** the five test files above.

### 2026-12-16 — Test suite review and user-flow diagrams
**What:**
- **Test review:** every test was checked against the spec, tickets,
  glossary, ADRs and docs. None asserts behaviour the redesign dropped; the
  v1/v2 order, `/api/logistics/` alias and legacy-code tests stay on purpose.
  Removed 21 tests that duplicated another test or checked nothing of ours:
  - **dashboard:** the PostgreSQL-engine constant, three "no Add New button"
    checks (the no-create-routes test covers the rule), a sidebar and a
    logout check duplicated by fuller tests, a route-module check, a test of
    Django's paginator, and a duplicate simulator title-link test.
  - **farmers:** two tests of `FarmerDashboardRegistrationSerializer` /
    `FarmerDashboardUpdateSerializer`, which nothing used (both serializers
    deleted from `farmers/serializers.py`), a `fresh_tokens` test covered by
    the password-change view test, and a static-files check.
  - **shared:** a check that long-removed message URLs give 404, and two
    file-exists lines.
  - **businesses:** a `db_table` constant check and a DRF "field required"
    message check; trimmed a legacy-code block covered more strictly by
    `shared/test_account_rules.py`.
  - **movers:** two route-module checks (the `/api/logistics/` alias test
    resolves every route), two DRF-message checks, and a static-files check.
- **Rewritten:** the audit-logs legacy URL test now signs in, so it reaches
  the redirect it was meant to test.
- **Added:** `StaticReferenceTests`: every `{% static %}` file referenced by
  any template must exist (replaces the three static-files checks and covers
  every page).
- **User flows:** `docs/user-flows/`, one Mermaid diagram per module
  (accounts, Farmer listings, Buyer orders, Farmer orders, Mover deliveries,
  money, Staff dashboard, messaging, v1/v2 reservations, scheduled job) plus
  an overview.
**Why:** the user asked for unnecessary tests to be removed, and for user
flows of every module.
**Migrations:** none
**API impact:** none
**Config/ops:** none
**Files:** the test files above, `farmers/serializers.py`, `shared/tests.py`,
`docs/user-flows/*`.

### 2026-12-16 — v3 Order screens in every portal, and Staff Order pages
**What:**
- **Buyer portal:** the Marketplace now lists `v3/listings/` (with Preorders
  and "Farmer delivers" badges) and proposes v3 Orders: quantity, Agreed Price
  (defaults to the Listing price), delivery or Buyer Pickup, and a live quote
  from `quote/` (Delivery Fee, road distance, attribution, or the fee error).
  The idempotency key is kept until the outcome is known (Retry pending
  proposal). Orders shows v3 Orders as cards (status steps, facts, what happens
  next, history) with filters and the actions the Order allows: Pay with GCash
  (to `checkout_url`), Withdraw, Arrival photo, Confirm, Report a problem
  (note), the unclaimed-Delivery choice, and messaging the Farmer and Mover.
  Returning from GCash (`?payment=…&order=…`) shows a message. Earlier v1/v2
  reservations are listed underneath; the web portal no longer places them.
- **Farmer portal:** new **Orders** view (filters, with "Needs you" first):
  Accept (Pickup Date; within the harvest window for a Preorder), Decline
  (reason), Picked up, Arrived (take photo), Buyer collected, arrival photo,
  messaging. Home shows real earnings, active sales and Payouts (with any
  amount owed). Each crop card says who delivers its Orders, with a toggle
  (`farmer_delivers`).
- **Mover portal:** Profile shows Delivery Fee Payouts and the Mover's
  Strikes; Open deliveries is the default view.
- **Staff dashboard:** **All Marketplace Orders** (search and filters) and an
  **Order** page with history, Mover claims, Strikes, Payments, Payouts,
  Refunds, amounts owed, the arrival photo and the actions open for the Order.
- **Notifications:** routes may name a full kind (`delivery.assigned`) before
  its prefix; Order notifications open the Orders view in the Buyer and Farmer
  portals and My deliveries for Movers.
**Why:** the v3 flow was API-only for Buyers and Farmers, and Staff could act
on an Order only by typing its number.
**Migrations:** none
**API impact:** new `GET /api/farmers/payouts/`, `GET /api/movers/payouts/`
(own Payouts, totals, amounts owed) and `GET /api/movers/strikes/`. v3 Order
data gains `mover` (`{name, user_id}` or `null`); the Buyer's gains
`unclaimed_choice_open`. Additive only; no mobile-app change required.
**Config/ops:** none.
**Files:** `shared/static/shared/orders_v3.{js,css}`,
`shared/test_orders_v3.js` (added to CI), `businesses/templates/businesses/dashboard.html`,
`businesses/static/businesses/dashboard.js`, `farmers/static/farmers/orders_web.js`,
`farmers/templates/farmers/dashboard.html`, `farmers/static/farmers/dashboard_web.js`,
`movers/templates/movers/dashboard.html`, `movers/static/movers/dashboard.js`,
`shared/static/shared/notifications.js`, `payments/my_payouts.py`,
`movers/strikes.py`, `businesses/order_flow.py`, `businesses/orders_v3.py`,
`dashboard/marketplace_order_views.py` and its two templates, tests in
`payments/test_my_payouts.py` and `dashboard/test_marketplace_order_pages.py`.

### 2026-12-15 — Marketplace redesign: Payments, Payouts, Open Deliveries, completion and refunds
**What:** tickets 08 and 17–24 of `.scratch/marketplace-redesign/`, and fixes
found while documenting tickets 01–15.
- **Drivers and Carriers (08):** Mover Managers keep **Drivers** (not
  Accounts): `GET|POST /api/movers/drivers/`, `GET|PATCH|DELETE
  drivers/<id>/` (soft delete, 409 while on a Trip; licence numbers stored
  upper-case and unique per Mover). Every Trip needs a `driver_id` with its
  `vehicle_id` (the **Carrier**); a Driver or Vehicle on a Trip in progress
  gives 409, backed by the index `uq_driver_one_trip_in_progress`. Trip
  responses gain `driver_name` and `planned_by`; `driver_id` is now the Driver
  record. Mover portal: Drivers tab and a Driver select.
- **Payout number (18):** `GET|PUT /api/farmers/payout-number/` and
  `/api/movers/payout-number/`: one GCash number per Farmer or Mover Manager.
  The first is set at once; a change waits for Staff (202) on the new
  **Payout Numbers** dashboard page (permission
  `api.review_payout_number_changes`, audited
  `PAYOUT_NUMBER_APPROVED` / `_REJECTED`). New kinds `payout_number.*`
  (emailed). Both portals' Profile has a Payout number panel.
- **Payments (17):** new `payments` app (ADR 0002); only `payments/xendit.py`
  knows Xendit. `POST /api/businesses/v3/orders/<id>/pay/` starts one GCash
  charge for the full total and returns `checkout_url` (a pending Payment is
  returned again, never charged twice). `POST /api/payments/xendit/webhook/`
  accepts only requests with our `x-callback-token`, stores each event once,
  and makes the Order **Paid** exactly once (`order.paid`). Money for a lapsed
  or withdrawn Order is flagged `needs_refund`. Buyer v3 order data gains
  `payment`. Live keys are refused unless `PAYMENTS_LIVE_MODE` is set.
- **Farmer Payouts (19):** when a Payment clears, the Farmer's share
  (quantity × Agreed Price) is sent to their Payout number; a Preorder's waits
  until the Crop is Ready for Delivery; with no number it is held and the
  Farmer notified (`payout.needs_number`). Each attempt has its own reference
  (`fth-payout-<id>-<n>`, also the idempotency key); the gateway is called
  after commit; `payout.*` webhooks settle it (`payout.sent`). New
  **Payouts** dashboard page (permission `payments.manage_payouts`, Retry
  audited as `PAYOUT_RETRIED`).
- **Open Deliveries (20):** `GET /api/movers/open-deliveries/` (Paid,
  Mover-carried v3 Orders nobody chose, area only),
  `POST open-deliveries/<order_id>/choose/` (one winner, index
  `uq_one_active_delivery_per_order`, `delivery.claimed`) and
  `GET /api/movers/v3/deliveries/` (full addresses). New table `DELIVERIES`.
- **v3 Trips, Picked Up and Arrived (21):** `POST /api/movers/v3/trips/`
  puts chosen Paid Deliveries on one Carrier within the weight cap;
  `v3/deliveries/<id>/picked-up/`, `photo-slot/`, `arrived/` (photo
  required, stored at `deliveries/<order_id>/…`) and `photo/`. The Trip is
  In transit at the first pickup and Completed when all have arrived. Farmers
  do the same for Farmer-delivered Orders under `/api/farmers/v3/orders/<id>/`;
  Buyers get `GET v3/orders/<id>/arrival-photo/`. `trip_data` gains `flow`.
  Mover portal: Open deliveries and My deliveries views.
- **Completion (22):** `POST /api/businesses/v3/orders/<id>/confirm/` and
  `report-problem/` (`note`) within 24 hours of arrival; silence completes
  it. Buyer Pickups complete when the Farmer calls `picked-up/`. On
  Completed, the **Delivery Fee Payout** goes to the Mover or the Farmer who
  carried it. New **Marketplace Orders** dashboard page (permission
  `businesses.manage_orders`) with reported problems and Complete order
  (`ORDER_COMPLETED_BY_STAFF`).
- **Releases, Strikes, unclaimed (23):**
  `POST /api/movers/v3/deliveries/<id>/release/` reopens a Delivery; less than
  24 hours before the Pickup Date it records a **Strike** (`STRIKES`). Staff
  record no-shows (`MOVER_NO_SHOW_STRIKE`). Open Deliveries unclaimed for 48
  hours are listed and emailed to `STAFF_ALERT_EMAILS`; on the Pickup Date
  the Buyer chooses `POST v3/orders/<id>/unclaimed-choice/` (`refund` or
  `buyer_pickup`). Mover portal: Give back button.
- **Cancellations and refunds (24):** Staff cancel Paid, Picked Up or Arrived
  Orders on Marketplace Orders. "Farmer can't supply": full refund, and a
  Farmer Payout already sent becomes an **amount owed** (`OWED_AMOUNTS`,
  deducted from later Payouts) or, if unsent, is cancelled. "Buyer changed
  their mind": the Delivery Fee only, before pickup. Refunds (`REFUNDS`,
  `fth-refund-<id>-<n>`) go through the gateway after commit; failed ones can
  be retried (`REFUND_RETRIED`) and late Payments refunded in full.
- **`process_order_deadlines`** now also completes due arrivals, alerts and
  offers for unclaimed Deliveries, and sends or resends refunds and Payouts.
- **New notification kinds:** `order.paid`, `order.picked_up`,
  `order.arrived`, `order.problem`, `order.completed`, `delivery.claimed`,
  `delivery.released`, `delivery.unclaimed`, `refund.sent`,
  `payout.needs_number`, `payout.sent`, `payout_number.requested`,
  `payout_number.approved`, `payout_number.rejected`; `order.cancelled` now
  also covers v3.
- **Fixes:** v3 `propose()` is one transaction that locks the Buyer's row
  first; a retry with a known idempotency key returns the original Order even
  after the Listing closed; the Mover upload-token signing prefix is back to
  `logistics_registration:` so tokens issued before a deploy still work; the
  oversize message says "Orders over 5,000 kg cannot be delivered; choose
  Buyer Pickup instead."
**Why:** complete the v3 marketplace in GLOSSARY.md and ADR 0002: Farm to
Home collects each Payment, pays Farmers and carriers out of it, and Movers
choose Open Deliveries instead of Buyers picking a company.
**Migrations:** logistics.0009_drivers_and_carriers (renames
`DELIVERY_TRIPS.driver_id` to `planned_by_id`, adds `DRIVERS`),
0010_open_deliveries, 0011_strikes; api.0023_payout_numbers;
payments.0001_payments, 0002_payouts, 0003_refunds_and_owed;
businesses.0014_delivery_progress, 0015_order_completion,
0016_unclaimed_deliveries.
**API impact:** ⚠ **breaking for Mover clients:** `POST /api/movers/trips/`
needs `driver_id` (400 without it), and `driver_id` in Trip responses is now
the Driver record (the manager is `planned_by`). Everything else is new
endpoints and fields (above). The Farmer and Buyer web portals have no v3
screens yet; the flow is API-only for them.
**Config/ops:**
- Set `XENDIT_SECRET_KEY` (a **test** key, `xnd_development_…`) and
  `XENDIT_CALLBACK_TOKEN`; optional `XENDIT_API_URL`, `PAYMENTS_GATEWAY`,
  `PAYMENT_RETURN_URL`. Leave `PAYMENTS_LIVE_MODE` off until the legal
  opinion (ticket 16).
- Register `https://<host>/api/payments/xendit/webhook/` in the Xendit
  dashboard for e-wallet, Payout and refund callbacks.
- ⚠ Check the Xendit field names (charges, Payouts v2, e-wallet refunds and
  their webhooks) and GCash partial refunds in the sandbox before go-live.
- Optional `STAFF_ALERT_EMAILS` (comma-separated).
- The `process_order_deadlines` cron **every 15 minutes** is now essential.
- Grant `api.review_payout_number_changes`, `payments.manage_payouts` and
  `businesses.manage_orders` to the right Staff (no group has them).
- CI tests the `payments` app.
- **Fixes after review (same day):** webhook events are now remembered in
  the same transaction that applies them, and an event about an unknown
  Payment, Payout or refund returns 409 without being remembered, so
  Xendit's retry is applied (a refund confirmation could otherwise be lost if
  it beat the save of the refund id). Mover "picked up"/"arrived" re-check,
  under the Order lock, that the Mover still holds the Delivery (a Staff
  no-show at the same moment could otherwise leave a Picked Up Order with no
  Delivery). Switching an unclaimed Delivery to Buyer Pickup now lowers
  `ORDERS.total_payment` too.
**Files:** payments/ (new), businesses/order_flow.py, orders_v3.py,
completion.py, cancellation.py, arrival_photos.py,
management/commands/process_order_deadlines.py; farmers/orders_v3.py,
crop_stages.py, marketplace.py; movers/models.py, operations.py,
open_deliveries.py, trips_v3.py, trip_progress.py, releases.py, the Mover
portal; shared/payout_numbers.py, models.py, notifications.py;
dashboard/payout_numbers.py, payouts.py, marketplace_orders.py, permissions.py,
urls.py and templates; fth_backend/settings.py, urls.py;
.github/workflows/ci.yml; and the docs (API_GUIDE, ARCHITECTURE, WALKTHROUGH,
CODEBASE_GUIDE, ADMIN_GUIDE, README).

### 2026-12-15 — Marketplace redesign: Movers, v3 Orders, Delivery Fees
**What:** tickets 01–07, 09–13 and 15 of `.scratch/marketplace-redesign/`.
- **Verification (01–03):** Verification Codes are accepted in lowercase and
  with spaces or dashes (new `shared/verification_codes.py`); legacy
  plain-text codes still need an exact match. Verified now covers the whole
  Account: every verification path marks all phones **and emails** verified,
  and the separate `is_verified` flags on Businesses and Movers are gone (the
  dashboard's Bulk Buyers status is read-only, from the Account; posting it
  gives 403). Registration (all roles, V1 and V2) refuses a phone number held
  by another active Account; `audit_data_integrity` lists shared numbers.
- **Mover rename (04–06):** the Mover API is `/api/movers/`;
  `/api/logistics/` stays as a deprecated alias with `Deprecation: true` and a
  `Link: <…>; rel="successor-version"` header. The package `logistics/` is now
  `movers/` (`MoverAuthentication`, `Mover`, `MoverDocumentUpload`, …), with
  the Django app label kept as `logistics`. Table `LOGISTICS_COMPANIES` is now
  `MOVERS` (`mover_id`, `mover_name`); the role is `Mover_Manager` (same
  ordering, so no Account changes; registration still accepts
  `Logistics_Manager`). JSON keys are unchanged, and Mover responses add
  `mover_name`. The Mover portal moved to `/users/frontend_access/movers/`
  (old paths 301-redirect), the dashboard section to `/dashboard/movers/`, and
  code requests to `/dashboard/account-code-requests/movers/`. Throttle scopes
  are `movers_register_v2` / `movers_upload_v2`; the audit action is
  `MOVER_DOCUMENT_REPLACED`; `purge_rejected_account_documents --kind
  logistics` still works. The R2 folder `logistics/` is unchanged.
- **Crop Stage (07):** the stage is what the Farmer reports with the new
  `crop_stage` field on `listings/<id>/calendar/` (GET/PATCH); nothing works
  it out from dates, and date edits keep it. The dashboard shows "Not
  reported" when unset. New `farmers/crop_stages.py`.
- **v3 Orders (09–12):** new endpoints `GET /api/businesses/v3/listings/`,
  `GET|POST /api/businesses/v3/orders/`, `GET v3/orders/<id>/`,
  `POST v3/orders/<id>/withdraw/`, and for Farmers `GET /api/farmers/v3/orders/`,
  `GET v3/orders/<id>/`, `POST …/accept/` (`pickup_date`) and `POST …/decline/`
  (`reason`). A Buyer proposes at an Agreed Price (idempotent); stock is held
  only when the Farmer accepts; unpaid Accepted Orders lapse after 24 hours.
  Preorders on unharvested Crops (up to 80% of the expected quantity, Pickup
  Date in the harvest window). Listings gain `farmer_delivers`; proposals take
  `delivery_choice` (`delivery` / `buyer_pickup`) and record `fulfilment`. All
  status changes go through `businesses/order_flow.py`. New notification kinds
  `order.proposed`, `order.accepted`, `order.declined`, `order.withdrawn`,
  `order.lapsed`. v1/v2 orders are unchanged and never show v3 Orders.
- **Delivery Fees (13, 15):** road distance from OpenRouteService
  (`shared/routing.py`, cached 7 days, never guessed); fee = base + per-km ×
  distance from the Rate Card (`RATE_CARD_BANDS`, seeded with the ADR 0004
  rates); `GET /api/businesses/v3/listings/<id>/quote/` shows the total before
  proposing; the fee is fixed when the Farmer accepts; Buyer Pickup has none.
  New Staff page `/dashboard/rate-card/` (permission
  `businesses.manage_rate_card`, audited).
**Why:** align the code with GLOSSARY.md and ADRs 0003–0004, and start the
propose/accept Order flow that Payments and Deliveries will build on.
**Migrations:** businesses.0008_remove_business_verified_flag,
0009_order_terms_v3, 0010_order_terms_preorder, 0011_who_carries_the_order,
0012_rate_card_and_delivery_fee, 0013_seed_rate_card;
logistics.0007_remove_mover_verified_flag, 0008_mover_names (renames only,
reversible); farmers.0015_who_carries_the_order;
api.0022_mover_kinds. ⚠ businesses.0008 and logistics.0007 **delete** the old
verified flag values. ⚠ The local dev database was 16 migrations behind when
this was written: run `python manage.py migrate`.
**API impact:** new v3 endpoints (above); new `crop_stage` and
`farmer_delivers` fields; codes accepted case- and dash-insensitively; new 400
for a phone already in use. Mobile apps should move from `/api/logistics/` to
`/api/movers/` and read `mover_name`; nothing breaks if they don't yet.
**Config/ops:**
- Set `OPENROUTESERVICE_API_KEY` (free at openrouteservice.org). Without it,
  Delivery quotes and proposals return 503; Buyer Pickup still works.
  `OPENROUTESERVICE_URL` is optional.
- Add a Render cron job **every 15 minutes**: `python manage.py
  process_order_deadlines`.
- Run `migrate`. Grant `businesses.manage_rate_card` to the staff who keep the
  Rate Card (no group has it).
- Anyone signed in to the Mover web portal must sign in once more (session
  keys changed from `fth_logistics_*` to `fth_movers_*`).
- CI now tests `movers` and runs `movers/test_*.js`.
**Files:** shared/verification_codes.py, shared/code_workflows.py,
shared/registration.py, shared/middleware.py, shared/routing.py,
shared/notifications.py, movers/ (was logistics/), farmers/crop_stages.py,
farmers/orders_v3.py, farmers/marketplace.py, businesses/order_flow.py,
businesses/orders_v3.py, businesses/delivery_fees.py,
businesses/management/commands/process_order_deadlines.py,
dashboard/rate_card.py, dashboard/services.py, dashboard/workflows.py,
fth_backend/settings.py, fth_backend/urls.py, the portals, SQL seed scripts,
.github/workflows/ci.yml, and the docs (API_GUIDE, ARCHITECTURE,
WALKTHROUGH, CODEBASE_GUIDE, ADMIN_GUIDE, README).

### 2026-12-15 — Domain glossary and design decisions (docs only)
**What:** Added [GLOSSARY.md](../GLOSSARY.md), the agreed language for
Accounts, verification, Orders, Payments and Deliveries, and four ADRs in
[docs/adr/](adr/):
- 0001: Verification Codes are mailed on paper.
- 0002: Farm to Home collects each Payment and splits it into Payouts.
- 0003: road distance comes from OpenRouteService.
- 0004: Delivery Fees come from a Staff-maintained Rate Card, with pricing
  sources.

These describe the target design. Payments, Delivery Fees, Open Deliveries and
the Order Status flow are not built yet, and "logistics" is still the name in
code until the planned rename to "movers".
**Why:** a design interview settled terms and rules before implementation.
**Migrations:** none. **API impact:** none yet.
**Files:** GLOSSARY.md, docs/adr/0001–0004.

### 2026-12-14 — Agent skills replaced (tooling only)
**What:**
- Removed the six Claude Code project skills in `.claude/skills/`
  (`fth-update-docs`, `fth-verify`, `fth-add-endpoint`, `fth-migration`,
  `fth-r2-upload`, `fth-review`). They stay in git history.
- Added general engineering skills from `mattpocock/skills` in
  `.agents/skills/`, pinned in `skills-lock.json`.
- Added [AGENTS.md](../AGENTS.md) (agent setup) and a one-line `CLAUDE.md`
  that imports it, plus [docs/agents/](agents/): issues are local markdown
  under `.scratch/<feature>/`, the five default triage labels go on each
  issue's `Status:` line, and domain docs use one root `GLOSSARY.md` and
  `docs/adr/` (created when first needed).
- WALKTHROUGH.md and API_GUIDE.md no longer point to the removed skills.
**Why:** switch to the shared skill set; configured with its setup skill.
**Migrations:** none. **API impact:** none.
**Files:** AGENTS.md, CLAUDE.md, docs/agents/*, .agents/skills/,
skills-lock.json, docs/WALKTHROUGH.md, API_GUIDE.md.

### 2026-12-08 — Phase 6: walkthrough
**What:** Added [WALKTHROUGH.md](WALKTHROUGH.md): code map, one request traced
end to end, core ideas, local setup, recipes for common changes, operations,
troubleshooting and open decisions. Linked from README and ARCHITECTURE.
**Migrations:** none. **API impact:** none.

### 2026-12-08 — Phase 5: single API reference, two fixes
**What:**
- [API_GUIDE.md](../API_GUIDE.md) rewritten as the one complete API
  reference, checked against the code: conventions (auth, tokens, errors,
  rate limits, pagination, uploads), every farmer, buyer and logistics
  endpoint, conversations, notifications, web/dashboard routes, and a
  "Known quirks" list. `farmers/API.md` and `businesses/API.md` now point
  to it.
- **Fix:** buyer and logistics `PATCH me/` with `new_password` now return a
  fresh `access`/`refresh` pair (as the farmer API already did). Before,
  the caller's own tokens stopped working and nothing replaced them.
- **Fix:** logistics registration (V1 and V2) rejected unknown body-type
  names but accepted any number; numbers must now be a configured body
  type.
**Migrations:** none.
**API impact:** `PATCH me/` (buyer, logistics) responses gain `access` and
`refresh` when the password changes. Registration with an unknown numeric
`body_type` now returns 400.
**Files:** API_GUIDE.md, farmers/API.md, businesses/API.md,
shared/account_api.py, logistics/views.py, tests, docs links, skills.

### 2026-12-08 — Phase 4: notifications and SMTP email
**What:**
- New `NOTIFICATIONS` table and [shared/notifications.py](../shared/notifications.py).
  `notify()` stores an in-app notification in the event's transaction and,
  after commit, hands it to each channel in `NOTIFICATION_CHANNELS`
  (default: email). Channel errors are logged, never raised. `LogChannel`
  is the template for an SMS or push provider.
- Events: review approved/rejected (farmer, buyer, logistics; emailed),
  account verified, farmer documents requested (emailed), order placed,
  delivery assigned, order cancelled, trip planned / in transit /
  completed, and new message (one unread per conversation).
- Inbox API under every role: `notifications/`, `notifications/unread-count/`,
  `notifications/<id>/read/`, `notifications/read-all/`.
- A Notifications view with an unread badge in the farmer, buyer and
  logistics web dashboards (shared widget).
- Email: SMTP is configured from `EMAIL_HOST` and related env vars through
  Django 6.1 `MAILERS`; console otherwise. `DEFAULT_FROM_EMAIL` is
  configurable. With `EMAIL_HOST` set, `check --deploy` no longer reports
  mail.E001.
**Why:** users had no way to learn about orders, deliveries or review
decisions except by checking each screen; staff decisions were silent.
**Migrations:** api.0021_notifications (new table).
**API impact:** new `notifications/…` endpoints for all roles; existing
responses unchanged. Mobile apps can poll `notifications/unread-count/`.
**Config/ops:** set `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD` and `DEFAULT_FROM_EMAIL` on Render; run `migrate`.
**Tests:** shared/test_notifications.py (9); mocked farmer workflow tests
now patch the notification calls.
**Files:** shared/models.py, shared/notifications.py, shared/notification_api.py,
shared/code_workflows.py, farmers/workflows.py, farmers/views.py,
businesses/commerce.py, logistics/operations.py, shared/conversations.py,
*/api_urls.py, fth_backend/settings.py, shared/templates|static/shared/notifications.*,
the three dashboard templates and scripts.

### 2026-12-08 — Phase 3: logistics V2 registration and web portal
**What:**
- **Logistics V2 registration** with private R2 documents:
  `v2/register/upload-urls/`, `v2/register/` and `v2/reapply/` under
  `/api/logistics/`. Seven document types; the vehicle photo is linked to the
  first vehicle. Passwords are validated and confirmed; both addresses need a
  confirmed map pin.
- The buyer V2 code was generalised into
  [shared/account_documents.py](../shared/account_documents.py) (`DocumentSet`)
  and both apps now use it. Buyer behaviour is unchanged; buyer `v2/reapply/`
  also gets the per-account throttle.
- V1 logistics registration was split into `registration_preconditions()` and
  `create_logistics_account()` so V1 and V2 share them. Vehicle capacities
  must be at least 0.01 at registration.
- `request_new_account_code` blocks logistics accounts whose documents were
  purged (they must use `v2/reapply/`), as it already did for buyers.
- New `purge_rejected_account_documents --kind businesses|logistics|all`;
  `purge_rejected_buyer_documents` is now an alias for `--kind businesses`.
  `run_daily_maintenance` runs the new command.
- **Logistics web portal** at `/users/frontend_access/logistics/`:
  registration, sign-in/verify/request-code/reapply, and a dashboard for
  deliveries (select orders + vehicle to plan a trip), trips (start,
  complete), vehicles (add, remove), messages and profile. The buyer
  `portal.js`/`login.js` are now configurable via `<body data-api data-storage
  data-home>`, and the logistics pages reuse them.
**Why:** logistics was the only role without the private-document flow or a
web client.
**Migrations:** logistics.0006_logisticsdocumentupload (new table).
**API impact:** new logistics V2 endpoints; V1 unchanged. Mobile apps can move
logistics registration to V2 when ready.
**Config/ops:** run `migrate`. If you scheduled `purge_rejected_buyer_documents`
directly, switch it to `run_daily_maintenance` (or
`purge_rejected_account_documents`) so logistics documents are purged too.
**Tests:** logistics/test_registration_v2.py, logistics/test_web.py,
logistics/test_portal_config.js (node, added to CI).
**Files:** shared/account_documents.py, logistics/registration_v2.py,
logistics/web_views.py, logistics/web_urls.py, logistics/templates/,
logistics/static/, businesses/registration_v2.py,
businesses/static/businesses/{portal,login}.js, fth_backend/urls.py.

### 2026-12-08 — Architecture documentation started
**What:** Added `docs/ARCHITECTURE.md`, a full description of the current
system, and this changelog, rebuilt from the git history.
**Migrations:** none. **API impact:** none.

### 2026-12-08 — Phase 2: pagination and data integrity
**What:**
- **Opt-in pagination** ([shared/pagination.py](../shared/pagination.py)) on
  buyer listings and orders; farmer farms, crops, listings and orders;
  logistics vehicles, deliveries and trips; and conversations. `?limit=`
  (1–100) and `?offset=` return `{count, limit, offset, next, previous,
  results}`. Without `limit` the response is unchanged.
- **Fewer queries:**
  - Order lists load reservation, crop, farm and delivery assignment in one
    query (`ORDER_RELATED`), instead of one extra query per order.
  - The farmer order list reuses this.
  - Logistics deliveries sum quantities in SQL, instead of one query per row.
- **Database value checks**, added `NOT VALID` so existing data can't block the
  deploy: crop stock and price, listing price and `is_active`,
  `USERS.is_verified`, order totals, order-item quantity and price,
  reservation status, vehicle capacities.
- **Index** on `PHONE_NUMBERS.mobile_number`.
- **Phone numbers** ([shared/phones.py](../shared/phones.py)): new and changed
  numbers are stored as `+639XXXXXXXXX`, and lookups match every equivalent
  spelling.
- **New commands:** `audit_data_integrity [--validate]` and
  `normalize_phone_numbers [--apply]`.

**Why:** unbounded lists, extra queries per row, and invalid values that
nothing stopped.

**Migrations:** `farmers.0014_integrity_checks`, `api.0020_integrity_checks`,
`businesses.0007_integrity_checks`, `logistics.0005_integrity_checks`

**API impact:**
- Pagination is opt-in, so no change for existing clients.
- Phone numbers for new or changed accounts are returned as `+639…`.
- Writes with negative stock or prices were already rejected by the
  serializers. The database now enforces the same rules.

**Config/ops:** after deploying, run `python manage.py audit_data_integrity`
on Render. When every count is 0, run it with `--validate`. Optionally run
`normalize_phone_numbers`, then again with `--apply`.

**Files:** `shared/pagination.py`, `shared/phones.py`, the two new commands,
the list views in `businesses/commerce.py`, `farmers/marketplace.py`,
`logistics/operations.py` and `shared/conversations.py`, the phone write and
lookup sites, the models, and `shared/test_data_quality.py`.

### 2026-12-08 — CI and code formatting
**What:**
- Added a GitHub Actions workflow (`.github/workflows/ci.yml`). It runs: ruff
  lint and format checks; Django `check`; migration drift; the
  SECRET_KEY-required check; `prepare_test_database`; the full Python suite
  including the integration tests; and the Node tests, against a PostgreSQL 17
  service.
- Formatted the codebase with `ruff format` (commit `dbdf23a`, formatting
  only). Applied migrations are excluded from formatting and import sorting.

**Migrations:** none. **API impact:** none.

**Config/ops:** CI runs once the branch is pushed to GitHub. No secrets are
needed.

### 2026-12-08 — Phase 1: security hardening, bug fixes, daily maintenance
**What:**
- **Rate limits** ([shared/throttles.py](../shared/throttles.py)) on every
  login, `verify-code/`, `recover/`, `code-requests/`, token refresh, V1
  `register/`, the credential-based farmer document-request endpoints, and the
  public map pin lookup. Each is limited per IP (generous) and per username or
  phone number (strict). Rates are configurable through `THROTTLE_*`.
- **Shared cache:** the database cache (`fth_cache`), so limits hold across
  gunicorn workers.
- **Deny-by-default DRF settings:** no implicit Session/Basic auth; a view
  without explicit permissions rejects everyone.
- **Production-safe settings:**
  - `DEBUG` now defaults to **off**.
  - `SECRET_KEY` is required when `DEBUG` is off.
  - When `DEBUG` is off: HTTPS redirect (the `/` health check is exempt),
    secure cookies, HSTS (3600 s) and the trusted proxy header.
  - Always: `X_FRAME_OPTIONS=DENY`.
  - New settings: `CSRF_TRUSTED_ORIGINS`, `NUM_PROXIES`.
- **Fixed:** the buyer portal's "Request another review or code" form did
  nothing until the verify form had been submitted.
- **Fixed:** logistics `register/` and `verify-code/`, and the farmer
  `code-requests/`, `recover/`, `document-requests/` and V1 `register/`
  endpoints, ran DRF's default Session/Basic authentication. They now use none,
  like the other public endpoints.
- **New command `run_daily_maintenance`:** both document purges plus cleanup of
  expired revoked tokens, for one daily cron job.
- **Local and test setup:** a `.env` loader; the `prepare_test_database`
  command; stale simulator tests updated (these landed in commit `82bd95b`).

**Why:** brute-force and enumeration protection, safe production defaults,
and the two bugs found while documenting.

**Migrations:** `api.0019_create_cache_table`

**API impact:** the endpoints above can now return **429 Too Many Requests**,
and mobile clients should show a "try again later" message. Nothing else
changes.

**Config/ops (Render), before deploying:**
1. Set `SECRET_KEY`, or the app will not start.
2. Set `CSRF_TRUSTED_ORIGINS=https://<your-domain>`.
3. Make sure `migrate` runs.
4. Add a daily cron job: `python manage.py run_daily_maintenance`.

Locally, add `DEBUG=true` to `.env`.

**Files:** `fth_backend/settings.py`, `shared/throttles.py`, the
farmer/buyer/logistics/account views, `farmers/web_views.py`,
`businesses/static/businesses/login.js`,
`shared/management/commands/run_daily_maintenance.py`,
`shared/test_throttles.py`.

### 2026-12-08 — Claude Code project skills added
**What:** Added `.claude/skills/` with six project skills (tooling only):
`fth-update-docs`, `fth-verify`, `fth-add-endpoint`, `fth-migration`,
`fth-r2-upload`, `fth-review`.
**Migrations:** none. **API impact:** none.

---

## 2026-12-07 — Buyer portal and two-way messaging (`a8a6b81`)
**What:**
- Buyer V2 registration with four R2-uploaded documents, plus `v2/reapply/`
  after a rejection.
- Buyer web portal: register, login/verify/reapply, and a dashboard with
  marketplace, orders, messages and profile.
- Retry-safe ordering: `POST /api/businesses/v2/orders/` takes an
  `idempotency_key`, and a repeat-order guard needs `confirm_repeat`.
- Two-way conversations for all roles: messages, images, read pointers, blocking
  and reports. The dashboard gained a message-reports page.
- Optional mock buyers (`ENABLE_MOCK_BUYERS`).
- Listing expense dates and `markup_per_kg`, with `GET/PATCH listings/<id>/pricing/`
  for a suggested price.
- New command `purge_rejected_buyer_documents`.
- Combined [API_GUIDE.md](../API_GUIDE.md).

**Migrations:**
- `businesses.0005_orderrequest`
- `businesses.0006_buyerdocumentupload`
- `farmers.0012_listingoperatingexpense_expense_date`
- `farmers.0013_listing_markup_per_kg`
- `api.0017_conversation_conversationmessage_messageblock_and_more`
- `api.0018_mockbuyer_mockbuyerreply`

**API impact:** the old one-way farmer messaging endpoints were removed in favour
of `conversations/…`. New buyer V2 endpoints were added.

## 2026-12-05 — Farmer web portal CSRF fix (`1a9e738`)
**What:** The farmer portal's POSTs to Django views now send the CSRF token.

## 2026-12-02 — Farmer web portal and V2 flows (`e73ccb2`)
**What:**
- Cloudflare R2 integration (`farmers/r2.py`, `check_r2` command).
- Farmer V2 registration with five uploads (including Profile_Photo), area units
  and a validated Region III address and pin.
- V2 password and phone change.
- V2 document-request uploads.
- Farm photos, crop photos and crop stage photos.
- Farmer web portal: registration, login/verify, dashboard.
- Staff can reissue codes (`CODE_REISSUED`).
- New command `purge_rejected_documents`.
- New docs: `CODEBASE_GUIDE.md`, `farmers/MOBILE_API_CHANGELOG.md`.

**Migrations:**
- `farmers.0010_farmer_audit_code_reissued`
- `farmers.0011_farm_crop_photos`
- `api.0014_document_object_storage`
- `api.0015_user_preferred_area_unit`
- `api.0016_seed_profile_photo_document_type`

**Config/ops:** the `R2_*` environment variables, and `boto3` added to the
requirements.

## 2026-11-18 — Marketplace, simulators, Region III, expenses (`dd5a6cf` … `23dec1a`)
- `dd5a6cf` Marketplace workflows:
  - farmer farms, listings and orders;
  - buyer reservations and cancellation;
  - logistics vehicles, deliveries and trips;
  - buyer and logistics account code workflows;
  - the local dashboard simulators.

  Migrations: `businesses.0004_orderreservation`,
  `logistics.0004_deliveryassignment`, `api.0011_accountcoderequest`,
  `api.0012_farmer_messages`.
- `c912e71` Dashboard filtering improvements; production static files served by
  WhiteNoise.
- `6ec70b7` Root health-check response fixed.
- `ab09785` Database-backed dashboard filters; Region III province,
  municipality and barangay tables (`api.0013_region3_localities`, PSGC 2026-Q2
  snapshot).
- `6fb5c99` Controlled live simulator (`ENABLE_LIVE_SIMULATOR`) and the
  `prepare_simulator_assets` command for hosted map tiles.
- `c962240` Farmer simulator improvements; crop operating expenses
  (`farmers.0008_cropoperatingexpense`).
- `08fdcb2` Farmer crops shown in the simulator panel.
- `afe3f53` Operating expenses attached to listings
  (`farmers.0009_listingoperatingexpense`).
- `23dec1a` Listing crop-calendar scheduling (`listings/<id>/calendar/`,
  copy-on-write).

## 2026-10-08 — Document requests and enum seeding (`e4c4cc6` … `919cb43`)
- Staff can request extra documents from farmers
  (`farmers.0006_farmer_document_requests`,
  `0007_grant_document_request_permission`).
- Code-request badge in the dashboard; `seed_users` and `seed_farms` commands.
- Enumerated values seeded (`api.0010_seed_enumerated_values`), with support for
  the legacy `ENUMERATED_VALUES.order_id` column and case-insensitive matching.
- Document type names: `National_ID`, `NBI_Clearance`, capitalised farmer types.

## 2026-10-01 — Restructure into domain apps; dashboard workflows (`38e8895` … `5adb5e5`)
- Code split into the `shared` (label `api`), `farmers`, `businesses`,
  `logistics` and `dashboard` apps.
- Farmer code requests, the admin audit, revoked refresh tokens and the
  dashboard role groups were added (`farmers.0002`–`0005`,
  `api.0006`–`0008`).
- `api.0009_repair_legacy_model_columns` repairs columns that a failed Django
  migration had left missing.
- New docs: `dashboard/ADMIN_GUIDE.md`, `farmers/API.md`.

## 2026-09-29 — Registration split by domain (`6c676aa`)
- Registration flows moved into per-role apps.

## 2026-09-16 … 2026-09-24 — Initial build (`10990e4` … `079cc36`)
- Django project, PostgreSQL models, gunicorn.
- Staff CRUD dashboard with side panel, audit trail, reports tab, filtering and
  sorting.
- Phone-based verification codes and API authentication.
