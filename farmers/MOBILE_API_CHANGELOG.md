# Mobile API changelog

Every API change a mobile app has to know about, newest first. Each entry
says when it changed and what the app must do. Most V1 endpoints continue
to work; the legacy one-way messaging endpoints have been removed as noted below.
Full payloads are in [API_GUIDE.md](../API_GUIDE.md). Base path: `/api/farmers/`
unless an entry names another. Mover apps use `/api/movers/` (see
"The Mover API is `/api/movers/`" below).

## For the mobile developers: what changed since build v27 (updated 2026-12-24)

All apps. Build v27 was made against backend `a2da918`. Since then no
route or field went away and no message the app matches changed a word;
what is new is added beside what was there. Three answers come a little
differently, each in its entry below: a proposal is checked for its fields
before `403 ratings_pending`, and the older `orders/` and `v2/orders/` give
the Buyer's two blocks too (architecture ticket 02); a Listing body gets one
refusal at a time (ticket 05); Report a problem arrives off in `actions`
while a Payment is in progress (ticket 01). What the app can now use
instead of guessing (each has its own entry below and its payloads in
API_GUIDE.md):

- **`actions` on every v3 Order** (architecture ticket 01): the viewer's
  Available Actions, `[{"action", "available", "reason", "deadline",
  "consequence"}]`, on every Buyer and Farmer v3 Order response and every
  Mover Delivery. Draw the Order's buttons from it, in its order, and
  nothing else: the server refuses by the same rule. `available: false`
  comes with `reason` `{"code", "text"}`; show the text.
- **Order `history` items carry `type`** (architecture ticket 03):
  `"status"` for a change of Order Status (every entry before, old Orders
  too), or `"switched_to_buyer_pickup"` when the Buyer answers
  `unchosen-choice/` with `buyer_pickup` (its `status` is still
  `"accepted"`: the switch changes none). Draw the status steps only from
  `type: "status"`, and show the switch in the timeline.
- **New refusal codes** beside unchanged words:
  - the Buyer's blocks on proposals, `payment_overdue` and `unpaid_block`
    (409, `POST v3/orders/`, each item of `v3/orders/batch/`, and the older
    `orders/` and `v2/orders/`; architecture ticket 02);
  - planning a Trip (`POST /api/movers/trips/` and `v3/trips/`;
    architecture ticket 04): `over_weight`, `not_your_delivery`,
    `already_on_trip` (400), `carrier_not_yours` (404), `carrier_busy`
    (409);
  - the words the app matches (mobile-app-asks ticket 04, the next entries
    but one): `verification_required`, `wrong_role_login`,
    `cannot_log_in_here`, `map_pin_missing`, `map_pin_invalid`,
    `no_road_route`, `road_distance_unavailable`, `request_key_reused`.

  Read `code` rather than finding words in the message; keep showing the
  message. An app that shows every value of an error body should leave a
  string `code` out.
- **Movers can ask for a Strike Review** (architecture ticket 07):
  `POST /api/movers/strikes/{strike_id}/review/` with `{"reason"}`, and
  `GET /api/movers/strikes/` items gain `next_step`, `removed`, `review`,
  `can_ask_review` and `review_until`, as Buyers already have with
  `POST /api/businesses/strikes/{strike_id}/review/`.
- **Seven more SMS notice kinds** (architecture ticket 06) appear in
  `sms-settings/` `available_kinds`, each with its English `label`, so a
  settings screen drawn from that list shows them with no change.
- **New routes** (this folder's tickets, `.scratch/mobile-app-asks/`):
  `DELETE /api/farmers/listings/{id}/` (ticket 01), the crop calendar on
  `GET /api/farmers/listings/` items (ticket 02) and
  `GET /api/businesses/farmers/{farmer_id}/`, a Farmer's profile for Buyers
  (ticket 03, the next entry).
- **The old routes stay** while the app calls them: `farmers/orders/`,
  `businesses/v2/orders/`, `movers/deliveries/`, `movers/trips/` and
  `/api/verify-code/`. Retiring any of them will be announced here first.

**Added on 2026-12-24** (backend `fd5acce`, on the server since
2026-12-24). Still nothing went away and no word the app matches changed;
each has its entry below:

- **Faster answers, the same bytes**: the Farmer Orders and chat lists,
  the Mover Trips, Deliveries and Open Delivery lists and the Buyer
  `v3/orders/` were made faster without changing one byte of what they
  answer. Nothing to change.
- **gzip** for apps that ask for it, with `Accept-Encoding: gzip`. Let the
  HTTP library send that header; don't set it by hand.
- **Every delete is a soft delete**: the same answers, and a Farmer Staff
  deleted leaves the Buyers' feeds.
- **Listing pricing and calendar check the body first**, so a malformed
  body gets its `400` even while Ratings are Due.
- **Text commands** for SMS Farmers: `ON`, `ORDERS 2`… and a clearer
  `STOCK` reply. Update the app's SMS help screen if it lists the commands.
- **A block stops new business**: a block set in chat now also hides a
  Farmer's Listings and profile from the Buyer, and an Open Delivery from a
  Mover blocked with its Farmer or Buyer, either way, answered as if they
  weren't there. No new route, field or code. Nothing to change.

**What we ask of the app.** The biggest speed gain left is on the app
side:

- Send `?limit=` on `notifications/` (see "Opt-in pagination" in
  API_GUIDE.md). Without it a busy Farmer downloads every notification
  they ever got (3,561 in our test data) at every poll. Use
  `notifications/unread-count/` for the badge.
- Page the long lists with `?limit=&offset=`: Farmer and Buyer
  `v3/orders/`, `GET /api/movers/trips/`, `conversations/`.
- **Tell us whether the Mover app still plans Trips with
  `POST /api/movers/trips/` (v1)** or only with `v3/trips/`. If v1 is no
  longer used, we will retire it, announced here first.

## A block stops new business (2026-12-24)

Buyer and Mover apps (business blocks tickets 01 and 02). **App:** nothing
to change: no route, field, status code, message or `code` is new, and
nothing changes while nobody blocks anyone.

A block set in chat (`POST conversations/{id}/block/`) already stopped
messages. Now, while either of two people blocks the other, they also do
no new business together, and every answer is the one the app already gets
for something that isn't there.

Buyer and Farmer:

- `GET /api/businesses/listings/` and `v3/listings/` leave out the
  Farmer's Listings (`count` too).
- `GET /api/businesses/farmers/{farmer_id}/` answers 404
  `{"detail": "Farmer not found."}`, so an old link opens as for a
  Farmer who isn't there.
- `v3/listings/{id}/quote/` answers its usual 404.
- `POST orders/`, `v2/orders/`, `v3/orders/` and each item of
  `v3/orders/batch/` answer 400
  `{"listing_id": ["Listing is not available."]}`.

A Mover and an Order's Farmer or Buyer (the Mover's Manager Account is the
one that blocks or is blocked):

- `GET /api/movers/open-deliveries/` leaves the Open Delivery out (other
  Movers still see it).
- `GET open-deliveries/groups/` forms the Mover's groups from only the Open
  Deliveries they may choose, so a group may come smaller or cut
  differently than another Mover's; `load.ready` follows those groups.
- `POST open-deliveries/{order_id}/choose/` answers 404
  `{"detail": "This is not an Open Delivery."}`; `groups/choose/` answers
  the usual 409 naming the Order in `unavailable_order_ids`.
- Older v1/v2 flow: `GET /api/businesses/delivery-companies/` leaves out a
  Mover blocked with the Buyer, and naming one blocked with the Buyer or
  with the Listing's Farmer answers 400
  `{"delivery_company_id": ["Company is not available."]}`.

Orders and Deliveries already made carry on as before (accept, pick up,
arrive, give back, pay, Ratings; chat stays blocked). A Delivery given back
while a block stands is hidden from that Mover like any other Open
Delivery. When the block ends (`DELETE conversations/{id}/block/`, by
whoever set it; both, if both blocked), everything shows again on the next
request: refresh the feed or the Open Deliveries after unblocking if the
app keeps them. A `load.ready` the Mover may now choose comes with the next
announcement, not at the unblock.

## Listing pricing and calendar check the body first (2026-12-24)

Farmer app. `PATCH listings/{id}/pricing/` and `PATCH listings/{id}/calendar/`
now look up the Listing and validate the body before Ratings Due, like every
other New Commitment. While Ratings are Due a malformed body now gets its
`400` and a missing Listing its `404`, where they used to get
`403 ratings_pending`. A valid change still gets the `403` and the rating
screen. **App:** nothing to change if it already handles `400`/`404` on these
routes.

## Faster answers, the same bytes (2026-12-24)

All apps (performance tickets 01 to 07, 11, 12). Nothing to change: no
route, field, order, status code or message changed. Each change was
checked against a recording of the answers from before it, which must
match byte for byte. The server now does the same work with far fewer
database queries, and stays as fast as an Account's lists grow:

| Route | Before | After |
|---|---|---|
| Farmer `v3/orders/` (80 Orders) | 3.6 s | under 0.2 s |
| `conversations/` (300 conversations) | 1,203 queries, 594 ms | 6 queries, 58 ms |
| `GET /api/movers/trips/` | 81 queries | 4 queries |
| `GET /api/movers/open-deliveries/` | 170 queries | 7 queries |
| `GET /api/movers/v3/deliveries/` | 254 queries | 5 queries |

Every request also saves about 30 ms because the server keeps its
database connection open between requests. The server can turn that off
(`DB_CONN_MAX_AGE=0`) without an app release.

## SMS: ON, ORDERS pages and a clearer STOCK reply (2026-12-24)

Farmers by text (architecture tickets 08, 10, 12). No app route changed.
If the app shows the text commands (a help or SMS settings screen), add
these. Full wording is in API_GUIDE.md, "SMS Commands".

- **`OFF <listing>`** (2026-12-22) takes a Listing off sale, as
  `PATCH listings/{id}/` `{"is_active": false}`, and works while Ratings
  are Due. **`ON <listing>`** puts it back on sale, as
  `{"is_active": true}`. Like the app, it waits while Ratings are Due and
  is refused while the Farm has no map pin. A deleted Listing never comes
  back. Both ask for a `YES <code>`.
- **`ORDERS`** now ends each Order the Farmer can act on with the commands
  they can send for it, from the same Available Actions as the app's
  `actions`: `ACCEPT 12 MM/DD or DECLINE 12`, or `PICKED 12`. When the
  Orders don't fit one Text, it ends `More: ORDERS 2`, and **`ORDERS 2`**,
  `ORDERS 3`… send the next pages.
- **`STOCK`** on a Listing that is off sale saves the stock and says the
  Listing is still off sale (`…send ON 12`). It used to read as if the
  Listing were for sale. `STOCK` and `PRICE` never put a Listing back on
  sale.
- `HELP` lists `OFF` and `ON`.

## Smaller answers when the app asks for gzip (2026-12-24)

All apps (performance ticket 08). Nothing to change: a request without
`Accept-Encoding: gzip` gets exactly the answer it got before. A request
that sends `Accept-Encoding: gzip` now gets JSON answers of 1 KB or more
under `/api/` gzipped, with `Content-Encoding: gzip` and
`Vary: Accept-Encoding`; the body after decompression is byte for byte the
same. A Farmer's `notifications/` of 3,561 items went from 544 KB to 22 KB.

- OkHttp (Retrofit), Dart's `HttpClient` (`package:http`, Dio) and `fetch`
  send the header themselves and decompress for you: nothing to do.
- **If the app sets `Accept-Encoding` by hand**, OkHttp no longer
  decompresses for it and the app would read gzip bytes as JSON. Remove the
  manual header, or decompress yourself.
- If something goes wrong, the server can turn it off (`API_GZIP=off`)
  without an app release.

## Every delete is a soft delete (2026-12-24)

All apps (soft deletes ticket 01). Nothing to change: every route, field,
status code and message is as before. What a person deletes is now kept
and marked deleted instead of erased, and it leaves every list exactly as
before:

- `DELETE listings/{id}/expenses/{expense_id}/` (`204`): the line leaves
  `expenses/`, the `pricing/` total and the `EXP` text's total; `PATCH` or
  a second `DELETE` of it answers `404`, as before.
- `DELETE v2/crops/{id}/stage-photos/{photo_id}/` (`204`): the photo leaves
  `stage-photos/` and the Buyers' feeds; a second `DELETE` answers `404`
  "Photo not found for this crop.", as before. It no longer counts toward
  the 10 photos per stage.
- `PUT` and `DELETE` `v2/farms/{id}/photo/` and `v2/crops/{id}/photo/`
  answer as before; the old photo is kept in storage, not shown.
- Buyer apps: when Staff delete a Farmer, that Farmer's Listings leave
  `/api/businesses/listings/` and `v3/listings/` (a proposal on one answers
  `400` "Listing is not available.", as one on a Listing with no Farmer
  always did), and `GET /api/businesses/farmers/{farmer_id}/` answers `404`
  as for any deleted Account. A deleted Farmer can't sign in (`401`
  "Invalid username or password.", as for an Account that isn't there).
- A deleted Account's Verification Code no longer verifies it:
  `verify-code/` answers `{"valid": false}`, as for a wrong code, and Staff
  can't issue it a new one.
- Unblocking someone in chat
  (`DELETE {role}/conversations/{conversation_id}/block/`) and a Delivery
  leaving its Trip (given back, marked a no-show or its Order ended) keep
  a history copy on the server. The answers, and what the lists show, are
  as before.

## Delete a Listing; the Listings list carries each calendar (2026-12-23)

Farmer apps (mobile-app asks tickets 01 and 02). Add-only: no existing
field, route, status code or message changed.

- **New: `DELETE listings/{id}/`** answers `204` (no body) and removes the
  Listing for the Farmer. It is a soft delete: nothing is erased, and its
  data still counts in their statistics. It is taken off sale, as `PATCH` with
  `{"is_active": false}`, and marked deleted, so it leaves `GET listings/`,
  the Buyers' feeds and every route of that Listing (`PATCH`, `calendar/`,
  `expenses/` and `pricing/` answer `404`). There is no undo; to sell the
  Crop again, post a new Listing with its `crop_id`. Its Orders, past and
  under way, carry on exactly as after taking it down, and Order, Payout
  and history screens still show its crop and title. Like taking down it is
  **not** a New Commitment: it works while Ratings are Due. Someone else's
  Listing, one that doesn't exist and one already deleted get the same
  `404 {"detail": "No MarketplaceListing matches the given query."}` as
  `PATCH`. Until now the route answered `405`.
- **New field: `calendar` on each item of `GET listings/`**: exactly the
  body `listings/{id}/calendar/` answers for that Listing (same field
  names: `calendar_id`, `land_preparation_*`, `planting_*`, `harvesting_*`,
  `packing_duration_days`, `expected_quantity_kg`, `actual_harvested_kg`,
  `preorder_lead_time_days`, `delivery_date`, `crop_stage`; decimals as
  strings; every field `null` when the Listing has no calendar). It is
  `null` only for a Listing whose calendar belongs to another Crop (a data
  inconsistency; the per-Listing route answers `400` for it). The list costs
  the server the same however many Listings there are. Only the list carries
  it: `POST listings/` and `PATCH listings/{id}/` answer the listing object
  as before. `listings/{id}/calendar/` (GET and PATCH) is unchanged.
- **What to do:** point "Remove listing" at `DELETE listings/{id}/` and, on
  `204`, drop the Listing from the screen (on `404`, refresh the list); stop
  telling the Farmer to hide it instead. On Farmer Home, Expenses and the
  sales report, read each Listing's schedule from `calendar` in
  `GET listings/` and **drop the per-Listing `listings/{id}/calendar/`
  calls** (keep that route for the schedule screen and for `PATCH`). An app
  that ignores both keeps working.

## A Farmer's profile for Buyers (2026-12-23, mobile-app-asks ticket 03)

Buyer apps. Add-only: a new route; nothing else changed.

- **New: `GET /api/businesses/farmers/{farmer_id}/`**, with the `farmer_id`
  of a `v3/listings/` item: `200 {"farmer_id", "name", "verified", "farms",
  "farmer_rating", "listings"}`. `name` is the Farmer's Party name (first
  and last name, else their first Farm's name); `verified` is always
  `true`; `farms` are `[{"farm_name", "barangay", "municipality_city",
  "province"}]`; `farmer_rating` is the same as each Listing's; `listings`
  are the Farmer's active Listings exactly as `v3/listings/` sends them.
  No phone number, email, street, house number, map pin or GPS coordinates.
- `404 {"detail": "Farmer not found."}` for an id that isn't an active,
  Verified Farmer's (removed, not verified or rejected, or another role).
- **What to do:** open the Farmer's page from this rather than building it
  from the feed. Keep the feed fallback for a 404 only if you want to show
  something for a Farmer who has just left.

## Codes beside the words the app matches (2026-12-23, mobile-app-asks ticket 04)

All apps. Add-only: the words, the status codes and the fields are exactly
as before; each answer gains a string `code` at the top of the body (or of
a batch item), beside `detail` or beside the field's list:

| Words v27 looks for | `code` | Answer |
|---|---|---|
| "verification is required" | `verification_required` | `POST /api/farmers/login/` 403 |
| "cannot use farmer login" | `wrong_role_login` | `POST /api/farmers/login/` 403 |
| "cannot log in here" | `cannot_log_in_here` | `POST /api/businesses/login/` and `/api/movers/login/` 403 (not verified, or another role) |
| "no map pin" | `map_pin_missing` | the Delivery Fee refusals, 400 |
| "map pin is not valid" | `map_pin_invalid` | the same, 400 (reserved: an unreadable pin is answered as `map_pin_missing` first) |
| "no road route" | `no_road_route` | the same, 400 |
| "road distance" | `road_distance_unavailable` | the same, 503 (unavailable or not configured: try again later) |
| "request key" | `request_key_reused` | `POST v3/orders/`, each item of `v3/orders/batch/`, `POST v2/orders/`, 409 |

The Delivery Fee refusals are those of `v3/listings/{id}/quote/`
(`{"detail", "code"}`), `POST v3/orders/` (`{"delivery_choice": [...],
"code"}`) and each item of `v3/orders/batch/`; a batch whose items all fail
with the same message has the `code` at its top too.

- **What to do:** switch on `code`; the words will stay too, so v27 keeps
  working. A test on the server fails if any of the eight phrases is
  reworded.

## Order notices: seven more SMS kinds; Buyers hear of a short Preorder (2026-12-22)

Buyer, Farmer and Mover apps (architecture ticket 06). Add-only: no route,
status code or message changed, and every existing notification's title,
body and `data` read as before (they now come from one table of Order
notices and the message catalogue; push shows the same words).

- **`sms-settings/` offers seven more kinds** in `available_kinds`, each
  with an English `label`: Farmers `preorder.short`, `order.lapsed`,
  `delivery.released`, `delivery.unchosen`, `order.problem`,
  `order.problem_settled`, `order.unpaid`; Buyers the same but
  `order.problem`; Mover Managers `order.problem`, `order.problem_settled`,
  `order.unpaid`. All are off by default except `delivery.unchosen` for
  Buyers, which is in `default_kinds` (a Buyer who never chose their own
  `kinds` is now texted it). SMS-only Farmers have them all. An Account that
  saved its own `kinds` keeps them; the new kinds are off for it until it
  ticks them.
- **New in the inbox: `preorder.short` for Buyers.** When the harvest
  entered for a Crop can't cover the accepted Preorders, each short
  Preorder's Buyer gets `preorder.short` with `data` `{"order_id": int,
  "version": 3}` (title `Order #12: the harvest is short of your
  Preorder`), so it opens that Order like the other Order kinds. The
  Farmer's `preorder.short` is unchanged (`data` `{"crop_id", "order_ids"}`).
- **What to do:** list the new kinds in the SMS settings screen from
  `available_kinds` (an app that already renders that list needs nothing).
  Give the Buyer's `preorder.short` an Order icon and open
  `orders/{order_id}`.

## Listing refusals get codes, behind the same answers (2026-12-22)

Farmer apps (architecture ticket 05). Add-only: no route, status code or
message changed.

- **One Listing module** now checks `POST listings/` and
  `PATCH listings/{id}/` for the app and `LIST`, `STOCK` and `PRICE` for
  SMS. Each refusal has a code (`price_negative`, `stock_negative`,
  `farm_not_found`, `crop_type_not_found`, `crop_not_found`,
  `listing_not_found`, `crop_has_no_type`, `crop_type_waiting`,
  `crop_type_rejected`, `crop_type_not_supported`, `category_retired`,
  `farm_no_pin`), listed with its answer in API_GUIDE "Listing refusals".
  **The bodies don't carry the code**: keep reading the field errors and
  `404 detail` as before.
- **One refusal at a time.** A negative `price_per_kg` or
  `available_stock_kg` is now answered only once the rest of the body is
  well formed: a body with a negative price *and* a missing `title` gets
  only `{"title": [...]}` first, and a negative price and stock together
  get only `available_stock_kg`'s error. A single error reads as before.
- **What to do:** nothing.

## Planning a Trip: refusals gain a `code` (2026-12-22)

Mover apps (architecture ticket 04). Add-only: no route, status code or
message changed, and a planned Trip's answer is exactly as before.

- **`code` on every refusal of `POST /api/movers/trips/` and
  `POST /api/movers/v3/trips/`**, beside today's body:
  - `over_weight` (400 on `order_ids`): the Orders weigh more than the
    Vehicle's weight cap. A load exactly at the cap fits;
  - `not_your_delivery` (400 on `order_ids`): an Order is not a Delivery of
    this Mover's that may go on a Trip;
  - `already_on_trip` (400 on `order_ids`): an Order is already on a Trip;
  - `carrier_not_yours` (404, `detail`): the Driver or the Vehicle is not
    the Mover's own, or was removed;
  - `carrier_busy` (409, `detail`): the Driver or the Vehicle is on a Trip in
    progress.

  For example `400 {"order_ids": ["These Deliveries exceed the vehicle's
  weight cap."], "code": "over_weight"}`. `not_your_delivery` and
  `already_on_trip` share the one message each route always gave, so only
  `code` tells them apart.
- **What to do:** read `code` rather than matching the text, e.g. to offer a
  bigger Vehicle on `over_weight` or to refresh the Delivery list on
  `already_on_trip`. Keep showing the message. An app that shows every value
  of an error body should leave `code` out (the web portals now do).
- `POST /api/movers/trips/` (v1) still works and is kept for now; plan v3
  Deliveries with `v3/trips/`. Retiring the v1 route will be announced here
  first.

## An Order's history gains the switch to Buyer Pickup (2026-12-21)

Buyer and Farmer apps (architecture ticket 03). Add-only: no route, status
code, message or notification changed.

- **`history` entries gain `type`** on every v3 Order (`v3/orders/…` for
  Buyers and Farmers): `"status"` for a change of Order Status (every entry
  so far, old Orders too), or `"switched_to_buyer_pickup"`, a new entry
  written when the Buyer answers `unchosen-choice/` with `buyer_pickup`:
  `{"type": "switched_to_buyer_pickup", "status": "accepted", "by": "buyer",
  "at": <switched_to_pickup_at>, "note": "No Mover chose the Delivery"}`.
- **What to do:** show the switch in the Order's timeline as "Switched to
  Buyer Pickup". Its `status` is the Order Status it was made in (it changes
  none), so skip entries whose `type` isn't `"status"` when working out when
  each status was reached (an app that doesn't will see Accepted twice and
  date Accepted from the switch). Show any other `type` that may come later
  by its `note`.

## One check for New Commitments; Buyer blocks gain a `code` (2026-12-21)

Buyer, Farmer and Mover apps (architecture ticket 02). Statuses and messages
are unchanged; two refusals gain a field, and the order of checks moved a
little.

- **`code` on the Buyer's two blocks.** `POST v3/orders/` and
  `v3/orders/batch/` now answer `409 {"detail": "Your Payment for an earlier
  Order is overdue. …", "code": "payment_overdue"}` and `409 {"detail": "An
  earlier Order of yours was closed as Unpaid. …", "code": "unpaid_block"}`.
  In a batch, each item stopped by a block carries its `code`, and so does
  the body when every item failed for that block. Read `code` rather than
  matching the text; the same codes are the `reason.code` of an Available
  Action.
- **The older `POST orders/` and `v2/orders/` wait too.** Proposing is a New
  Commitment however it is sent, so these now also give the two 409s above
  (they already gave `403 ratings_pending`). In `v2/orders/`, tell the 409s
  apart by `code`.
- **Order of checks:** `403 ratings_pending` is now answered after the
  request's field validation (a malformed body gets its `400` first), and
  after an idempotent replay: resending a proposal already made returns its
  Order (`200`) even while Ratings are Due, as the overdue and Unpaid blocks
  always did. A Mover's `groups/choose/` and `trips/` bodies are validated
  first in the same way.
- **Taking a Listing down** (`PATCH listings/{id}/` with only `is_active`
  false) passes while due whatever form of false it sends (`false`,
  `"false"`, `0`, `"0"`, …), and unknown fields beside it are ignored as
  everywhere else.
- `403 ratings_pending`, its body and the SMS rate prompt are otherwise
  exactly as before.

## Movers can ask for a Strike Review (2026-12-21, architecture ticket 07)

Mover app (`/api/movers/`). Add-only: no field, route, status code or
message changed. A Mover's Strikes now work like a Buyer's (see "Strike
Review (Buyer app)" below and API_GUIDE.md, "Strikes" under Movers).

- **`GET strikes/` items carry more:** `next_step` (what to do now; show it
  under the Strike), `removed`, `review`, `can_ask_review` and
  `review_until`, the same as the Buyer's. `count` now leaves out Strikes
  Staff removed after a review; the list keeps them (show "Removed after
  review").
- **New: `POST strikes/{strike_id}/review/`** with `{"reason"}` (1–500
  characters) asks Staff to look again, once, within 30 days of the Strike:
  `201` with the Strike item; `400` on `reason`; `404` not this Mover's
  Strike; `409` already asked, or the 30 days have passed. Ratings Due does
  not block it.
- **Notifications:** Staff's decision arrives as `strike.reviewed` (also
  emailed). New kind `strike.recorded` when Staff record the Mover's no-show:
  it says what to do now and that a review may be asked. Open the Strikes on
  Profile for both (`data`: `{"strike_id", "order_id"}`).

## v3 Orders carry `actions`, the viewer's Available Actions (2026-12-21)

Buyer, Farmer and Mover apps; add-only (architecture ticket 01). No field,
route, status code or message changed or went away; v1 and v2 are untouched.

- Every Buyer v3 Order response that has the Buyer-only fields (`GET
  v3/orders/`, `GET v3/orders/{id}/`, `report-problem/`, `unchosen-choice/`),
  every Farmer v3 Order response, and every Mover Delivery (`GET
  open-deliveries/`, each Delivery of `open-deliveries/groups/`, `GET
  v3/deliveries/`, the `choose/` responses, `picked-up/`, `arrived/`) adds
  **`actions`**: `[{"action", "available", "reason", "deadline",
  "consequence"}]`, what the viewer may do with the Order now. Draw the
  Order's buttons from it, in its order, and nothing else; the server refuses
  by the same rule. See "`actions`: the viewer's Available Actions" under
  Orders (v3) in API_GUIDE.md for every action, reason code, deadline kind
  and consequence.
- `available: false` means "not for now", with `reason` (`{"code", "text"}`):
  draw the button off and show the text. Codes: `payment_in_progress`,
  `ratings_due`, `payment_overdue` (reserved). An action that can never be
  taken is left out.
- **Report a problem while paying:** an app that offered Report a problem
  while the Buyer's Payment was in progress got `409 {"detail": "Your
  Payment for this Order is in progress. Report a problem only if it
  fails."}`. The `report_problem` action now arrives off with that text.
- `deadline` (`{"kind", "at"}`) and `consequence` (`{"code", "text"}`) give
  when a Strike or a lapse starts and say it in words: show the text rather
  than working the time out on the phone.
- The four Buyer hints `withdraw_free_until`, `unchosen_choice_open`,
  `unchosen_choice_until` and `pay_by` stay as they were. **Use `actions`
  instead** in new code; they will not grow new meanings.

## Corrections to API_GUIDE.md (2026-12-20)

All apps. API_GUIDE.md was checked against the code and corrected; no
endpoint, field or payload changed. If an app followed the old text, these
are the points to act on:

- **Ratings Due skip question** (capstone ticket 47): the text is "A skip is
  final. You can't rate Order #12 later." (as the web portals say), with
  **Rate now** and **Skip** as two buttons of equal weight and no guilt
  wording. Rate now may hold the focus; Back/Escape means Rate now. After
  **Later**, don't reopen the rating screen at every launch, only when a new
  Order becomes due. (This replaces the "Rate now as the main button" advice
  in "Ratings Due: rate or skip first" below.)
- **No-pin Delivery Fee messages:** a Delivery quote or proposal without a
  map pin says `This Farm has no map pin yet, so no Delivery Fee can be
  worked out. Choose Buyer Pickup, or ask the Farmer to add the pin.` or
  `Your Business address has no map pin yet, …`, never the old "The address
  has no map pin." Show the message as is and offer Buyer Pickup.
- **`403 ratings_pending`** also comes from Buyer `POST v3/orders/` and
  `v3/orders/batch/` (checked first, before validation and idempotent
  replays) and Mover `open-deliveries/{id}/choose/`, `groups/choose/`,
  `trips/` and `v3/trips/`. Handle it there as elsewhere.
- **Ratings numbers are JSON numbers:** `average` in rating summaries and
  `quantity_kg` in Orders to rate, Ratings Due and the `ratings_pending` body
  are numbers (`4.3`, `10.0`), not strings.
- **Verification Codes:** `issue-code/` is no longer the only time Staff see a
  code: with `CODE_ENCRYPTION_KEY` set, Staff can show it again and download
  the letter until it is used or expires (ADR 0011). Nothing changes for apps.
- **Strike Review** (Buyer app): `POST /api/businesses/strikes/{strike_id}/review/`
  with `{"reason"}` asks Staff to look again at a Strike, once, within 30
  days. `GET strikes/` items carry `next_step`, `removed`, `review`,
  `can_ask_review` and `review_until`; `count` leaves out removed Strikes.
  Staff's decision arrives as the `strike.reviewed` notification (also
  emailed).

## Registering without a map pin, and adding it later (2026-12-20, capstone ticket 48)

All apps. A person whose map won't load (or who can't use it) may now
register without a map pin, **only when the request says so**, and add the
pin later. Details: API_GUIDE.md, "Map pins".

- **Saying "no pin".** Farmer `register/` and `v2/register/`:
  `personal_no_pin: true` / `farm_no_pin: true` next to the
  `..._gps_coordinates` fields. Buyer and Mover `register/` and
  `v2/register/`: `"no_pin": true` inside `personal_address`,
  `business_address` or `company_address`. Leave the pin out (or `null` /
  `""`) then; a pin and `no_pin` together are `400` "Send a map pin or
  no_pin, not both.". The province, town and barangay are still required
  and checked. Without `no_pin`, a missing pin is refused as before.
- **New endpoints:** `GET` / `POST` `map-pins/` under `/api/farmers/`,
  `/api/businesses/` and `/api/movers/`. GET lists the Account's addresses
  and `needed` (the ones a distance waits for); POST `{"address_id",
  "gps_coordinates"}` adds the pin to an address that has none (`400
  {"gps_coordinates": [...]}` when it is outside Region III, in another
  barangay, or the address already has one).
- **New refusals** while a pin is missing (each message says how to fix it):
  listing a Farm (`POST listings/` with `is_active: true`, or turning
  `is_active` on: "Add a map pin to this Farm before listing it."); a
  Delivery quote or proposal to or from an address without a pin (`400`,
  "… Choose Buyer Pickup …"; Buyer Pickup still works); a Mover's
  `max_km_to_pickup` / `max_km_from_dropoff` Open Delivery filters (the
  Open Deliveries themselves still list).
- **New notification kind `map_pin.missing`**, sent once when the Account is
  Verified while a pin is still needed. `data.needed` is as in `map-pins/`.

**App change:** (1) on the registration map, after about 10 seconds without
the map, on a map error, or when the person taps an always-visible "Can't
use the map?" link, offer "Register without a map pin for now" and send the
flag above; (2) add an "Add map pin" screen (use the phone's location or a
map, then POST `map-pins/`), and show an "Add your map pin" banner while
`GET map-pins/` `needed` is not empty; (3) show the new refusals' `detail`
or field message as is, and offer Buyer Pickup when a Delivery quote is
refused; (4) open the "Add map pin" screen from a `map_pin.missing`
notification.

## The house number and street are optional (2026-12-20, capstone ticket 46)

All apps. Registration no longer needs a house number or a street; the
barangay, town or city, province, postal code and the confirmed map pin are
still required, with the same messages as before. Each field may be left
out, sent as `""`, or sent as spaces.

- Farmer `register/` and `v2/register/`: `house_number`, `street`,
  `farm_house_number` and `farm_street` (max lengths unchanged: 30 and 220
  in V2, 255 in V1).
- Buyer `/api/businesses/register/`, `v2/register/` and Mover
  `/api/movers/register/`, `v2/register/`: `street_address` in
  `personal_address`, `business_address` and `company_address`.
- After registration, the same for a Farm: `street` in `v2/farms/`, and
  `address.street_address` in `POST farms/` and `PATCH farms/{id}/` (send
  `""` to clear it).

The stored `street_address` is the house number and street joined with a
space, the one that was sent, or `""` when neither was. It is never `null`
for a new address, but older addresses may still have `null`.

**App change:** stop requiring the house number and street in the
registration and Farm forms, label them "(optional)", and never show an
address with a leading comma or "null": join only the parts that are set
(for example "San Jose, Arayat, Pampanga").

## Region III crop types and a Nuts category (2026-12-20, capstone ticket 44)

All apps. No endpoint, field or payload changed. Every database now comes
with 128 Region III crop types, so `GET crop-types/` returns that many (in
the categories `fruit`, `vegetable`, `grain`, `legume` and the new `nut`,
"Nuts", for Cashew and Pili Nut), and the Buyer
`v3/produce-categories/` lists Nuts too. Farmers can text the crops' local
names in `LIST` (for example `LIST saging 50 40`).

**App change:** group the crop picker by `category` and label it with
`category_name`, reading the categories from the API; never hard-code the
four. A long list needs search or grouping in the picker. A crop type's
shelf life may be empty, so its Listings may have no Freshness.

## Farmers propose new crop types (2026-12-20, capstone ticket 43)

Farmer app only. A Farmer may propose a crop type that isn't in the list;
Staff approve it, reject it with a reason, or match it to an existing one.
Full payloads in API_GUIDE.md "Crops and photos".

New endpoints:
- `GET crop-types/proposals/`: the Farmer's proposals, newest first, each
  with `status` `waiting`, `approved`, `rejected` (with
  `rejection_reason`) or `matched` (with `matched_to`).
- `POST crop-types/proposals/` `{"crop_name", "category"}`: `201` a
  waiting proposal. `409 {"detail", "crop_type"}` when the name already
  means a crop type (or a Crop Alias, or the Farmer's own proposal):
  offer `crop_type` instead. `400` at 5 waiting.
- `POST crops/` `{"farm_id", "crop_type_id", "batch_number"}`: a Crop on a
  Farm **without** a Listing (no stock or price).
- `PATCH crops/{crop_id}/` `{"crop_type_id"}`: change the crop type of a
  Crop never listed (e.g. after Staff rejected its proposal).
- `GET` / `PATCH crops/{crop_id}/calendar/`: the Crop's own crop calendar,
  same object and fields as `listings/{id}/calendar/`; a later Listing of
  the Crop starts from it.

Changed:
- Each `GET crop-types/` item has `proposal_status`: `approved`, or
  `waiting` for the Farmer's own proposal not yet decided. Show it as
  "Waiting for Staff"; such a crop type can be used for a Crop, its
  calendar and photos, but not listed.
- `POST listings/` (and `LIST` by text) refuses a waiting one with
  `{"crop_type_id": ["<crop> can't be listed until Staff approve it."]}`
  (under `crop_id` in mode A), and a rejected one with `"... can't be
  listed: Staff did not approve it. Change the Crop's crop type to list
  it."`.
- New notification kinds `crop_type.approved`, `crop_type.rejected`,
  `crop_type.matched` (`data.crop_type_id`; `matched` adds `matched_to`):
  open the proposals screen on tap. They are new `available_kinds` in
  `sms-settings/`, off by default (on for SMS-only Farmers).

**App change:** add "Propose a crop type" beside the crop picker (name and
Produce Category), handle the `409` by offering the returned crop type, a
proposals screen with each state and reason, a way to add a Crop without
listing it, and "Change crop type" on a Crop whose proposal was rejected.

## A skip is final (2026-12-20, capstone tickets 37, 40)

All apps. A **No opinion** answer (a skip, or "No opinion" for one person)
can no longer be changed, even before it is revealed: `PUT
{role}/ratings/orders/{order_id}/{rated}/` answers `409`, and the Rating's
`can_change` and the person's `can_answer` are `false`. Don't offer stars
for a person already answered with No opinion, and say in the "Skip"
confirmation that a skip can't be undone.

## Rating and skipping by text (2026-12-20, capstone ticket 41)

Farmer app only, and only for what it shows about texts. No endpoint,
field or payload changed. SMS-only Farmers now rate and skip by text with
the SMS Commands `RATE <order> <stars>`, `RATE <order> MOVER <stars>`,
`SKIP <order>` and `SKIP ALL`, and while they have Ratings Due `LIST`,
`STOCK` and `PRICE` by text get a "rate first" reply. The texts for
`order.rate_requested` and `rating.due` now say how to rate by text, and a
Farmer with SMS on gets at most one Ratings Due text a day; SMS-only
Farmers get one a day while due.

**App change:** none required. The app's own rating screen and
`ratings_pending` handling (ticket 40) are unchanged.

## Ratings Due: rate or skip first (2026-12-20, capstone ticket 40)

All three apps. From day 3 after an Order completes (Manila days) until the
person has answered everyone they rate on it, or its 7 days end, the person
has **Ratings Due**: they are asked to rate first, and the server refuses new
business with `403 {"code": "ratings_pending", "detail", "count",
"orders"}`. Full payloads in API_GUIDE.md "Ratings Due: rate or skip first".

New endpoints under each role (`/api/farmers/`, `/api/businesses/`,
`/api/movers/`):
- `GET ratings/due/`: `{"count", "orders"}`, the Orders with Ratings Due,
  newest first, each an Order to rate plus `due_since`.
- `POST ratings/due/orders/{order_id}/skip/`: "Skip this Order" (everyone
  not yet answered gets "No opinion"). Final; it reveals the other person's
  Rating.
- `POST ratings/due/skip-all/`: "Skip all".

`403 ratings_pending` (writes only; reading always works):
- Farmer: `POST listings/`, `PATCH listings/{id}/` (a body of only
  `{"is_active": false}` still works), `PATCH listings/{id}/pricing/`,
  `PATCH listings/{id}/calendar/`.
- Buyer: `POST v3/orders/`, `POST v3/orders/batch/`, `POST orders/`,
  `POST v2/orders/`.
- Mover: `POST open-deliveries/{order_id}/choose/`,
  `POST open-deliveries/groups/choose/`, `POST v3/trips/`, `POST trips/`.

Everything else still works while due: the steps of Orders under way,
paying, Payouts, Problems, Strike Reviews, messages, notifications, the
Profile and giving Ratings.

New notification kind `rating.due` (data `{"order_id", "version": 3,
"rate_by"}`), on day 3, once per person and Order; Farmers may have it
texted (on by default). There is no day-5 reminder.

**App change:** required.
- Call `GET ratings/due/` when the app opens and right after sign-in; when
  `count` is above 0, show the rating screen first. List the Orders newest
  first with stars or "No opinion" per person, a Save per Order, **Skip this
  Order**, **Skip all N Orders** and **Later** (closes it until the next
  opening).
- Both skips ask first: "A skip is final. You can't rate Order #12 later."
  (as the web portals say), with **Rate now** and **Skip** as two buttons of
  equal weight and no guilt wording. Rate now may hold the focus.
  Back/Escape means Rate now. After **Later**, don't reopen the rating
  screen at every launch, only when a new Order becomes due (corrected
  2026-12-20, capstone ticket 47).
- On `403` with `code: "ratings_pending"`, open the rating screen with the
  response's `orders`, then let the person retry what they were doing.
- Open the rating screen from the `rating.due` notification.
- **Never show the App Store or Play review prompt on the rating screen or
  right after rating or skipping.**

## Comment approval and Rating Reviews (2026-12-20, capstone ticket 39)

All three apps; builds on "Ratings after delivery" below. Full payloads in
API_GUIDE.md "Comment approval and Rating Reviews".

- Staff now approve or reject every Rating comment. My Rating objects (in
  `to-give/`, `orders/{id}/` and the new `given/`) gain
  `comment_not_shown_reason`, `comment_not_shown_reason_text`,
  `comment_not_shown_note` and `can_rewrite_comment`; `comment_state` may
  also be `removed`.
- `GET ratings/given/`: the Ratings the person gave, newest first.
- `PUT ratings/given/{rating_id}/comment/` with `{"comment": "..."}`: rewrite
  a comment Staff did not show, within the 7 days; it waits for Staff again.
  409 when not rejected or after the 7 days.
- `POST ratings/received/{rating_id}/review/` with `{"reason": "..."}`: ask
  for a Rating Review, once per Rating; 201, 409 the second time.
- `received/` items gain `stars_removed`, `comment_removed`,
  `can_ask_review` and `review` (`state`, `state_text`, `reason`, `note`,
  `asked_at`, `decided_at`). Stars Staff removed read `null` and count in no
  average.
- New notification kinds, app only: `rating.comment_not_shown` (to the
  writer) and `rating.reviewed` (to the person who asked). Open the Ratings
  on Profile.

**App change:** required to show moderation.
- Show "Not shown" with the reason (and Staff's note) on a rejected comment,
  and a Rewrite box while `can_rewrite_comment` is true. List them from
  `given/`, since a revealed Rating leaves `to-give/`.
- On each received Rating with `can_ask_review`, offer "Ask for a review"
  with a reason box; then show the `review` state and Staff's note.
- Show "Stars removed after a Rating Review" when `stars_removed` is true.

## Push notifications (2026-12-20, capstone ticket 35)

All three apps. Every notification in the inbox is now also pushed to the
phone through Firebase Cloud Messaging (FCM), so it shows while the app is
closed. New endpoints under each role (`/api/farmers/`, `/api/businesses/`,
`/api/movers/`), full payloads in API_GUIDE.md "Push notifications (all
roles)":

- `POST devices/` `{"token": "<FCM registration token>", "platform":
  "android" | "ios"}`: 201 new, 200 when already registered. 400 for an
  empty token, one over 1024 characters or with spaces.
- `DELETE devices/` `{"token": "..."}` (or `?token=...`): 204, always.
- `GET`/`PUT`/`PATCH push-settings/` `{"enabled": bool}`: the Account's push
  switch, on by default. GET also gives `devices` (how many phones) and
  `push_available` (`false` until the server's Firebase project is set,
  ticket 38).

A push has the notification's `title` and `body`, and `data` with every
value a string: `notification_id`, `kind`, and the notification's own
`data` keys (`"order_id": "101"`).

**App change:** required for push; nothing breaks without it (the inbox
works as before).
- Add Firebase Cloud Messaging to the app, with the owner's Firebase project
  (`google-services.json` for Android, `GoogleService-Info.plist` for iOS,
  ticket 38). Use the FCM registration token (for Expo apps the native
  device token, `getDevicePushTokenAsync`, not an Expo push token).
- Ask the phone's permission to show notifications (Android 13+ and iOS ask
  the person), then `POST devices/` with the token after every sign-in,
  each time the app starts, and whenever FCM gives a new token.
- On sign-out, `DELETE devices/` with the token **before** dropping the
  session's tokens, so the next person on the phone doesn't get them.
- Tapping a push opens the screen for `kind` and `data`, as tapping the same
  notification in the inbox does, and marks it read with
  `POST notifications/{notification_id}/read/`.
- Add a "Push notifications" switch to the settings (`push-settings/`). When
  `push_available` is `false`, say that phone notifications are not on yet.

## Ratings after delivery (2026-12-20, capstone ticket 37)

All three apps. After a v3 Order is Completed, each party rates the others
within 7 Manila days: Buyer and Farmer rate each other, and each rates the
Mover (and the Mover rates each of them) when a Mover carried it. New
endpoints under each role (`/api/farmers/`, `/api/businesses/`,
`/api/movers/`), full payloads in API_GUIDE.md "Ratings (all roles)":

- `GET ratings/to-give/`: Orders still to rate, newest first, each with
  `rate_by` and `people` (`rated`, Party `name`, my `rating`, `can_answer`).
- `GET ratings/orders/{order_id}/`: the same for one Order.
- `PUT ratings/orders/{order_id}/{buyer|farmer|mover}/` with
  `{"stars": 1-5, "comment": "..."}` or `{"no_opinion": true}`: 201 given,
  200 changed; 409 once revealed, after the 7 days, or before Completed.
- `GET ratings/received/` (revealed Ratings, with `about`: what the Order was
  about) and `GET ratings/summary/` (own average from 3, count, comments).

New fields: `farmer_rating` on `GET /api/businesses/v3/listings/`;
`buyer_rating` on the Farmer's v3 Orders; `buyer_rating` and `farmer_rating`
on `GET /api/movers/open-deliveries/`; `mover.rating` on Buyer and Farmer v3
Orders a Mover chose. Each is `{"average", "count", "comments"}` or `null`
below 3 revealed Ratings. New notification kind `order.rate_requested`
(`data.rate_by`, the last day to rate); Farmers may have it texted (on by
default).

**App change:** required for Ratings.
- Add a rating screen: list `to-give/`, offer 1 to 5 stars, "No opinion" and
  an optional comment (500 characters), and PUT the answer. Open it from the
  `order.rate_requested` notification and from a Completed Order.
- Say that a Rating stays hidden until the other person rates too, or until
  `rate_by` ends, and that it can be changed until then.
- Show the writer "Waiting for Staff" on a comment (`comment_state:
  "pending"`): Staff check every comment before anyone else sees it
  (ticket 39).
- On the Profile, show `summary/` and `received/`, with each Rating's
  `about` (for Movers: the Driver and Vehicle of the Trip).
- Show the averages above where they appear; hide them when `null`.
- **Never show the App Store or Play review prompt during or right after
  rating or skipping.**
- Coming next, build for it: Ratings Due (ticket 40) adds a rating screen
  when the app opens, "Skip this Order" and "Skip all" with an "Are you
  sure?" step, and a `403` with `ratings_pending` and the Orders to rate on
  actions that start new business (its shape comes with ticket 40). Rating Reviews and comment moderation come with ticket 39.

## Shared pickup nudge and SHARE by text (2026-12-20, capstone ticket 28)

New notification kind `order.shared_pickup_suggested` for Farmers, data
`{"order_id", "version": 3}`, at most once per Order: nearby Farms ship to
the same drop-off area in the Order's window and the Farmer has not said
yes to Shared pickup. Its body has counts only. `GET sms-settings/` offers
it to Farmers (off by default with the app; on for SMS-only Accounts). The
`PUT v3/orders/{id}/shared-pickup/` endpoint is unchanged; SMS Farmers can
now do the same with `SHARE <order>` and `NOSHARE <order>`.

**App change (mobile developers: please add this):**
- On the Shared pickup panel of an Accepted Order a Mover carries, show
  exactly "Orders open to shared pickup are shown to Movers first, so yours
  may be picked up sooner." Do not say the Order will be picked up sooner
  or faster.
- Open the Order's Shared pickup panel when an
  `order.shared_pickup_suggested` notification is tapped.

## SMS-only Farmers get every Order text (2026-12-20, capstone ticket 27)

Farmers now get the in-app notification `order.picked_up` (data
`{"order_id", "version": 3}`, title "Haul Co picked up Order #12") when a
Mover marks their Order Picked Up; before, only the Buyer did. It is not
sent when the Farmer marked it themselves. `GET sms-settings/` offers
`order.picked_up` to Farmers too, off by default for Farmers with the app,
so their `default_kinds` stay `["order.proposed", "payout.sent"]`. For an
SMS-only Account (Staff-registered, ticket 19) `default_kinds` and, until it
chooses, `kinds` are every Farmer kind, and each `available_kinds` item
says `"default": true`.

**App change:** optional. Open the Order when an `order.picked_up`
notification is tapped, as for the other `order.*` kinds. The SMS settings
screen needs no change: read `default` from `available_kinds` as before.

## Which Orders fit the Mover's Vehicles (2026-12-20, capstone ticket 34)

Under `/api/movers/`, additive. Each Open Delivery from
`GET open-deliveries/`, each Consolidation Group from
`GET open-deliveries/groups/` and each Delivery inside a group add
`fits_vehicles`: `[{"vehicle_id", "name", "plate_number",
"max_weight_capacity_kg", "load_kg"}]`, every one of the Mover's Vehicles
the load fits (`load_kg` at or under the weight cap, as for a Trip), the
smallest cap first; `[]` when none. A group's `load_kg` is its `total_kg`.
Removed Vehicles are left out. New Open Delivery filter
`fits_my_vehicles=true` keeps only Deliveries that fit one of the Mover's
Vehicles; it can be saved with `PUT open-deliveries/filters/` like the
others (`true`, or `null` when not saved). With no Vehicle it answers `400
{"fits_my_vehicles": [...]}` with a message to show. A saved
`fits_my_vehicles` also limits `load.ready` notifications to Ready Loads
the Mover can carry in one Vehicle.

**App change:** needed.
- **Drop the app's own per-company "% load before dispatch" setting.** There
  is no such rule on the server. Read `fits_vehicles` for "Fits your Elf
  truck: 820 of 1,000 kg" (the first entry is the snuggest fit), and read
  `threshold_kg`, `ready` and `kg_to_threshold` on groups for Staff's
  Weight Threshold (ticket 11, kg per destination province), which is
  unchanged.
- Offer "Fits one of my Vehicles" with the other Open Delivery filters and
  save it with them.
- On the Vehicle form, tell the Mover Manager that the weight cap is theirs
  to set (never a Driver's), that it holds each Trip to it, and that it shows
  which Orders fit, for example: "You set each Vehicle's weight cap, not your
  Drivers. It holds each Trip to it, and it shows you which Open Deliveries
  and suggested groups fit this Vehicle."

## Staff keep the Produce Categories (2026-12-20, capstone ticket 25)

Produce Categories are no longer fixed to fruit, vegetable, grain and
legume: Staff may add more (for example `herb`), rename one or retire it.
A category's key never changes; its name may.

- `GET crop-types/` adds `category_name` (for example `"Vegetable"`) beside
  `category`, the key. `category` may be any key Staff added. A crop type in
  a retired category is left out, as one with no category already was.
- `POST listings/` refuses a crop type in a retired category with a `400`:
  `{"crop_type_id": ["Basil can't be listed: Herbs takes no new Listings."]}`
  (under `crop_id` when you list an existing Crop). Listings already up stay
  and can still be edited.
- Buyer apps: new `GET /api/businesses/v3/produce-categories/` lists every
  active category by name: `[{"category": "fruit", "category_name":
  "Fruit"}, ...]`. `GET /api/businesses/v3/listings/?category=` takes any of
  these keys; a retired or unknown one is still a `400`
  (`{"category": ["\"herb\" is not a valid choice."]}`). Each Listing adds
  `category_name`.
- Onion, garlic, ginger and mushroom crop types are now vegetables, so they
  appear in `crop-types/`.

**App change:** needed. Stop hard-coding the four categories. Farmer apps:
group the crop-type picker by `category` and label each group with
`category_name`. Buyer apps: build the category filter from
`v3/produce-categories/` and label Listings with `category_name`. Show the
`400` message next to the picker.

## Unsend a chat message (2026-12-20, capstone ticket 36)

Under every role's prefix (`/api/farmers/`, `/api/businesses/`,
`/api/movers/`), additive. **New** `DELETE conversations/{id}/messages/{message_id}/`
unsends one of your own messages and answers `200` with the message object.
Only the sender (`403` for the other person), only until the message's
`unsend_until` (`409` after; 15 minutes after sending by default, setting
`MESSAGE_UNSEND_MINUTES`); `404` outside the conversation. Unsending one
already unsent answers `200` again, so a retry is safe. It works while
blocked and sends no notification.

Message objects add `unsent` (bool), `unsent_at` and `unsend_until`
(`null` once unsent). An unsent message keeps its id and place but has
`body: ""` and `images: []` for both people, and its `images/{image_id}/`
route answers `404`. The conversation list's `last_message` adds `unsent`
(then `body` is `""` and `image_count` is 0). Staff still see what it said
on the message report page.

**App change:** recommended. Show an unsent message as "Message unsent"
(and the list preview as "Message unsent" or "You: Message unsent"), never
an empty bubble. Offer **Unsend** (long-press or a menu) only on your own
messages while now is before `unsend_until`; ask first, then replace the
bubble with the answer. On `409` say it can no longer be unsent. Messages
come by an `after=` cursor, so reload a conversation from `after=0` when
you open it to see messages the other person unsent since.

## Farmer analytics count sales on the day they complete (2026-12-20, capstone ticket 26)

In `GET analytics/`, `kg_sold` and `revenue` (in `totals`, `by_crop`,
`by_month` and `preorders`) now count each Completed Order on the day it was
completed (`completed_at`, Philippine days), not the day it was proposed. An
Order proposed in October and completed in January adds to January's revenue
and is still one of October's `orders`. `orders`, `orders_by_status` and
`estimated_revenue` still count on the day the Order was proposed. The answer
adds `counted_on`: `{"orders": "proposed_at", "orders_by_status":
"proposed_at", "estimated_revenue": "proposed_at", "kg_sold": "completed_at",
"revenue": "completed_at"}`. A `by_crop` row can now have revenue but no
`orders` in the range.

**App change:** on an Analytics screen, say which day each figure counts on,
as the web does: "Revenue and kilograms sold count on the day each Order was
completed; Order counts and estimated amounts on the day it was proposed."
Do not work out revenue from `orders_by_status.completed`: they can differ.

## Freshness names the last good day (2026-12-20, capstone ticket 23)

Every Freshness object (Farmer Listings, Buyer `v3/listings/`, v3 Orders for
the Buyer and the Farmer, Mover Open and chosen Deliveries) adds
`good_until`: the **last good day**, the last day the harvest is offered, a
Philippine date (`YYYY-MM-DD`). A 7-day shelf life harvested on Dec 18 is
good until Dec 24; it is `past` from Dec 25. The rule is unchanged: a 7-day
shelf life is still 7 days on sale, and `level` and `days_left` mean what
they did (`days_left` is `1` on the last good day).

`best_before` is **deprecated**. It is the day after `good_until` (the first
day the harvest is gone), kept so existing apps keep working, and will be
removed in a later version.

**App change:** show "Good until Thu, Dec 24" from `good_until` wherever the
app showed the best-before date, with the level ("Fresh · good until Thu,
Dec 24"; for `past`, "Past · was good until Thu, Dec 24") and the estimate
wording as before. Stop reading `best_before`; no screen should say "best
before". On the Farmer's Crop, say that stock past its last good day is no
longer offered.

## Reference Prices per crop type (2026-12-20, capstone ticket 33)

Each `GET /api/farmers/crop-types/` item adds `reference_price`, and new
`GET /api/farmers/crop-types/{id}/reference-price/` returns
`{"crop_type_id", "crop_name", "reference_price"}` (`404` for an unknown
crop type). `reference_price` is the same object as on
`listings/{id}/pricing/`: `low`, `high`, `market`, `observed_on`, `source`,
`is_old`, or `null` when Staff recorded none.

**App change:** optional. On the price screen for a new Listing, show the
chosen crop type's `reference_price` with its date and source, marked old
when `is_old`, and labelled "A reference, not a set price". Read it from the
crop-types list you already load, or from the new endpoint.

## Editing a Farm's address keeps ordering working (2026-12-20, capstone ticket 30)

Bug fix. `PATCH /api/farmers/farms/{id}/` with an `address` used to give the
Farm a new address while its crop calendars kept the old one as their pickup
address, so a Farm whose old address had no map pin could not be ordered
from ("no map pin"), even after the Farmer added the pin. Now the Farm's
crop calendars follow its address. Request and response are unchanged.

**App change:** none. Farms edited before the fix are repaired on the server
with `repair_calendar_pickup_addresses`; after that, an edit takes effect
for Buyers at once.

## Road distances between stops for Mover apps (2026-12-20, capstone ticket 32)

Under `/api/movers/`, additive. **New** `POST v3/road-matrix/` with
`{"stops": [{"latitude", "longitude"}, ...]}` (2 to 25 stops) answers
`{"km": [[...]], "minutes": [[...]], "estimate": true,
"route_attribution": "© OpenStreetMap contributors"}`: `km[a][b]` and
`minutes[a][b]` for the drive from stop `a` to stop `b`, `null` where no
road joins them. Cached for 7 days per list of stops; limited to 60
requests an hour per Mover Manager (`429` past that). `400` for a bad
pin or the wrong number of stops; `503` when no road router answers.

**App change:** optional. Use these road figures instead of straight-line
distance × a road factor when planning a route. On `503` or `429` keep the
app's own estimate (the server never sends a guess). Label times as
estimates and show `route_attribution`. Ask once per set of stops, not on
every redraw.

## The Mover's own stop order on a Trip (2026-12-20, capstone ticket 31)

Under `/api/movers/`, additive. **New** `PUT v3/trips/{trip_id}/stops/` with
`{"pickup_order_ids": [...], "order_ids": [...]}` saves the Mover's own
order on a Planned v3 Trip: `pickup_order_ids` (required) and `order_ids`
(the drop-off order, optional; kept if left out) each list every Order on
the Trip once. Answers `200` with the trip object; `400` on the field when
an Order is missing, repeated or not on the Trip; `404` for a Trip that is
not the Mover's; `409` once the Trip is In transit or Completed. Trip
objects add `stop_order_source`: `"suggested"` (a Suggested Stop Order,
`route` set) or `"mover"` (the Mover's own; `route` is `null`).
`pickup_order_ids` is now also set for a Mover's own pickup order.

Saving a changed order drops a Suggested Stop Order and its minutes along
the route (stop ETAs fall back to each Order's own). Saving the order the
Trip already has changes nothing. `POST v3/trips/{trip_id}/optimize/`
still replaces the order, but only when the Mover taps it. A Delivery
leaving the Trip keeps the Mover's own pickup order for the rest.

**App change:** optional. When the Mover reorders a Planned Trip's stops in
the app, PUT both lists and redraw from the answer. Read
`stop_order_source` to label the order "Suggested" or "Your order", and
don't call `optimize/` unless the Mover asks for a suggestion.

## Group pooling (2026-12-20, capstone ticket 12)

The Farmer's v3 Orders add `open_to_shared_pickup` (boolean) and `pooling`:
`{"nearby_farms", "total_kg", "window_start", "window_end", "dropoff_area"}`
or `null`. For an Accepted Order a Mover carries, it counts the other Farms
in the same town shipping to the same drop-off area within one window, and
their total kg; it never names them. New
`PUT /api/farmers/v3/orders/{id}/shared-pickup/` with
`{"open_to_shared_pickup": true|false}` (Accepted, Mover-carried Orders only;
`409` otherwise). Mover groups add `open_to_shared_pickup`, and groups with
it come first.

**App change:** optional. On an Accepted Order a Mover carries, show "3
nearby Farms are shipping 120 kg to San Fernando, Pampanga between Dec 21
and Dec 23" when `pooling` is set, and an "I'm open to a shared pickup"
switch that PUTs the flag.

## Ready Loads (2026-12-20, capstone ticket 11)

Mover apps: each group from `GET /api/movers/open-deliveries/groups/` adds
`threshold_kg`, `ready` and `kg_to_threshold`. A group with `ready: true`
is a Ready Load: its weight reached the threshold Staff set for the
province it goes to. New notification kind `load.ready`, data
`{"order_ids": [...], "version": 3}`, sent once per group to Movers whose
saved Open Delivery filters it matches.

**App change:** optional. Mark Ready Loads in the groups list, show "Needs
N kg more" on the others (they can still be chosen), and open the Open
Deliveries screen when a `load.ready` notification is tapped.

## Consolidation Groups (2026-12-20, capstone ticket 10)

Mover apps: new `GET /api/movers/open-deliveries/groups/` lists suggested
Consolidation Groups of Open Deliveries (same drop-off town, pickups in one
province, Pickup Dates within 3 days or the shortest shelf life), each with
`order_ids`, `deliveries`, `total_kg`, `total_delivery_fee`, `pickup_from`,
`pickup_to`, `window_days`, `pickup_areas` and `dropoff_area`. New
`POST /api/movers/open-deliveries/groups/choose/` with `{"order_ids": [...]}`
chooses them all or none: `201 {"deliveries": [...]}`, or `409` with
`unavailable_order_ids` when another Mover chose one first. Buyer v3 Orders
add `consolidated_with`: how many other Orders travel with it to the same
area (a count, `0` for none).

**App change:** optional. Mover apps may show the groups above the single
Open Deliveries, labelled as a suggestion, with a "Choose all" button; on
`409`, show `detail` and reload. Buyer apps may show "Travels with N other
Orders to your area" when `consolidated_with` is above 0. Single choosing is
unchanged.

## Buyer browse filters (2026-12-20, capstone ticket 06)

Buyer `GET /api/businesses/v3/listings/` takes optional query parameters,
combined with AND: `category`, `crop_type_id`, `province`,
`municipality_city`, `kind` (`available` or `preorder`), `min_kg`,
`max_price`, `harvest_from`, `harvest_to` (Preorders only) and `freshness`
(`fresh` only), and `sort` (`price`, `-price`, `newest`, `harvest`). Without
them the list is unchanged. A refused value is a `400` naming the parameter,
for example `{"province": ["Not a Region III province."]}`. Each item adds
`crop_type_id` and `category`.

**App change:** none needed. To offer filters, send province and town names
as the Region III address picker spells them, show a `400`'s message under
the filter it names, and label "Fresh only" an estimate, not proof of
quality. With `?limit=`, `count` counts the filtered list and `next` keeps
the filters.

## Staff-registered Farmers and VERIFY by text (2026-12-20, capstone ticket 19)

Staff can now register a Farmer without a smartphone; that Farmer verifies by
texting `VERIFY <code>` (see "SMS Commands" in API_GUIDE.md). `verify-code/`
is unchanged. **App change:** none. Such a Farmer has no password until they
set one through account recovery, so the app's sign-in screen needs nothing
new.

## SMS Orders (2026-12-20, capstone ticket 18)

Farmers can now text `ACCEPT`, `DECLINE` and `PICKED` for their Orders (see
"SMS Commands" in API_GUIDE.md); `ARRIVED` stays in the app. An Order changed
by text sends the same notifications as one changed in the app. **App
change:** none. Refresh Orders when the screen opens, as an Order may have
been answered by text.

## SMS Listings (2026-12-20, capstone ticket 17)

Farmers can now also text `LIST`, `STOCK`, `PRICE`, `EXP` and `SUGGEST` (see
"SMS Commands" in API_GUIDE.md). A Listing made or changed by text looks the
same as one made in the app; its title is the crop's name. **App change:**
none. Refresh Listings when the screen opens, as a Listing may have changed by
text.

## SMS Commands (2026-12-20, capstone ticket 16)

Farmers can now text `HELP`, `ORDERS` and `YES <code>` to Farm to Home's SMS
number from their Verified phone (see "SMS Commands" in API_GUIDE.md). The
provider calls the new `POST /api/sms/inbound/`; it is not for apps. **App
change:** none. Optionally say on Profile that a keypad phone can be used by
text.

## SMS setting (2026-12-20, capstone ticket 15)

Every role (`/api/farmers/`, `/api/businesses/`, `/api/movers/`) has a new
`sms-settings/` endpoint: `GET` gives `{"enabled", "language", "languages",
"kinds", "available_kinds", "default_kinds", "phone_number",
"phone_verified"}`; `PUT`/`PATCH` change `enabled`, `language` and `kinds`.
SMS is off until the Account turns it on; texts then go to the Account's
Verified phone for the kinds chosen. `payout.sent` notifications now also
carry `data.payout_id`. **App change:** optional; add a "Text messages"
switch and the list of `available_kinds` (with their `label`) to Profile.
Show the `languages` choice only once there is more than one.

## Regional crop calendar (2026-12-20, capstone ticket 08)

New `GET /api/farmers/crop-types/{id}/calendar/`: the crop type's typical
seasons in Central Luzon (`area`, `planting`, `harvest`, `available` as
`{from_month, to_month}`, `note`, `source`, and the ready-made sentences
`summary` and `availability`), with a `disclaimer`. Buyer
`GET /api/businesses/v3/listings/` adds `regional_season` (Preorder Listings
only, else `null`).

**App change:** in the Farmer's crop calendar form, fetch the calendar for the
Listing's `crop_type_id` and show each season's `summary` with the
`disclaimer`. On a Buyer Preorder card, show `regional_season.availability`
and "A typical season, not a guarantee of the harvest." Both are optional.

## Reference Prices in pricing (2026-12-20, capstone ticket 03)

`GET listings/{id}/pricing/` (and `PATCH`) add `reference_price`: `{"low",
"high", "market", "observed_on", "source", "is_old"}` or `null`. It is the
latest market price Staff recorded for the Crop's type (entered by hand from
the DA's Bantay Presyo); `is_old` is `true` once it was observed more than 14
days ago.

**App change:** show it beside the suggested price with its date and source
("Reference price: ₱40.00–₱55.00 per kg at Balintawak Market on Dec 18 (DA
Bantay Presyo)"), mark it when `is_old`, and always add "A reference, not a
set price."

## Freshness (2026-12-20, capstone ticket 01)

A `freshness` field, `{"harvested_at", "best_before", "days_left", "level"}`
or `null`, is added to:

- the Farmer's Listing object (`listings/`, `POST listings/`, `PATCH
  listings/{id}/`);
- each Buyer `v3/listings/` item (`/api/businesses/`);
- every v3 Order object, for the Buyer and the Farmer;
- the Mover's Open and chosen Deliveries (`/api/movers/open-deliveries/`,
  `v3/deliveries/`).

`level` is `fresh`, `use_soon` (the last third of the shelf life) or `past`;
`best_before` is a Philippine date. It is `null` when there is no harvest time
or the crop type has no shelf life. A harvest starts when the Farmer enters
stock for a Crop with none, or reports the Crop Stage `harvesting` or
`ready_for_delivery`; an Order keeps the Freshness of the harvest its stock
came from. A Crop past its best-before day leaves `v3/listings/`.

**App change:** show the level and best-before date on Listings, Orders and
Deliveries, always with the words "An estimate from the harvest date and the
crop's shelf life, not proof of quality." (paper Delimitation 6). On the
Farmer's Crop, say that stock past its best-before day is no longer offered.

## Crop types have a category (2026-12-20, capstone ticket 05)

- `GET crop-types/` adds `category` to each item: `fruit`, `vegetable`,
  `grain` or `legume`. It now lists only crop types with one of these
  categories; one Staff have not given a category is left out.
- `POST listings/` refuses a crop type with no supported category with a
  `400`: `{"crop_type_id": ["<name> can't be listed: Farm to Home sells fresh
  fruits, vegetables, grains and legumes only."]}` (under `crop_id` when you
  list an existing Crop). Existing Listings are unchanged.

**App change:** group the crop-type picker by `category` (Fruits,
Vegetables, Grains, Legumes) and show the `400` message next to the picker.

## Buyers propose to several Farms at once (2026-12-20, capstone ticket 07)

**Buyer apps** (`/api/businesses/`): new `POST v3/orders/batch/` with
`{"items": [...]}`, 1 to 20 items, each exactly the body of `POST v3/orders/`
with its own `idempotency_key`. It answers `201 {"orders": [...], "total"}`
(200 when all were replays), one v3 Order per item in the items' order. All
or nothing: if any item fails, no Order is made and the answer is
`{"detail", "items": [{}, {"quantity_kg": [...]}, ...]}`, one entry per item
(`{}` for an item that was fine). Keep the whole body, keys included, until
you know the outcome, and resend it unchanged to retry. Nothing changes for
Farmers: each Order arrives as its own proposal.

**App change:** optional; a selection (cart) screen for Buyers.

## Farmer analytics (2026-12-20, capstone ticket 04)

New, read-only: `GET analytics/?from=YYYY-MM-DD&to=YYYY-MM-DD` (both
optional; default the last 90 Philippine days, at most 366). It returns
`active_listings` and, in `totals`, in each `by_crop` row and in each
`by_month` row: `orders`, `orders_by_status` (every Order Status),
`kg_sold` and `revenue` (Completed Orders; revenue is the produce at the
Agreed Price less any Problem shortfall, without Delivery Fees),
`estimated_revenue` (Accepted, Picked Up and Arrived Orders) and `preorders`
(the same for Preorders). Money and kg are JSON numbers. An Order counts on
the day it was proposed. `400` names `from` or `to` when the range is bad.

**App change:** optional; an Analytics screen for the Farmer. Label
`estimated_revenue` as an estimate.

## Farmer registration checks Region III addresses (2026-12-20, capstone ticket 22)

`POST v2/register/` now checks the residence and the Farm address against the
Region III catalogue, as `v2/farms/` and Buyer and Mover V2 registration
already do. An address that is not in the catalogue, whose map pin is outside
Region III or in another barangay, or whose postal code does not fit the city
gets `400` with `{"personal_address": ["<message>"]}` and/or
`{"farm_address": ["<message>"]}`, with the same messages as `v2/farms/`.
`personal_gps_coordinates` and `farm_gps_coordinates` are now needed: without
a pin the answer is 'You have not clicked "Confirm pin" yet. …'. V1
`register/` is unchanged.

**App change:** required; use the Region III pickers and map pin for both
addresses (as for adding a Farm) and show each error beside that address's
pin.

## Suggested Stop Order (2026-12-20, capstone ticket 13)

Under `/api/movers/`, additive:

- `POST v3/trips/` takes optional `optimize: true`: once the Trip is planned,
  the server suggests its stop order. **New** `POST v3/trips/{trip_id}/optimize/`
  does the same for a Planned v3 Trip (`409` once it is on the road).
- Both answer with the trip object plus `optimized` (boolean) and
  `optimize_detail` (why the Mover's order was kept, else `null`). When no
  router answers, the Trip is still planned, in the Mover's order.
- Trip objects add `pickup_order_ids` and `route` (`{"suggestion": true,
  "estimate": true, "total_km", "total_minutes", "suggested_at", "stops":
  [{"kind": "pickup" | "dropoff", "sequence", "order_id",
  "minutes_from_start", "arrives_at"}]}`), both `null` until a stop order is
  suggested, and each `stops` item adds `pickup_sequence`. With a suggestion,
  `order_ids` (drop-off order) may change.

**App change:** optional; offer "Suggest stop order" on a Planned Trip, show
the pickups and drop-offs in the suggested order, and label it a
suggestion. Show `optimize_detail` when `optimized` is `false`.

## Travel time and ETA (2026-12-20, capstone ticket 02)

Additive, read-only fields; nothing existing changes:

- Every v3 Order (`/api/farmers/v3/orders/…`, `/api/businesses/v3/orders/…`),
  every Open and chosen Delivery (`/api/movers/open-deliveries/`,
  `/api/movers/v3/deliveries/…`) and the Buyer's `v3/listings/{id}/quote/`
  add `travel_minutes`: the road travel time from the Farm to the Business,
  in whole minutes, quoted and fixed with `distance_km`. `null` for a Buyer
  Pickup, for Orders quoted before this change, and when the router sent no
  time.
- v3 Orders and Deliveries add `eta`: `{"estimate": true, "arrives_on":
  "YYYY-MM-DD", "arrives_at": null | datetime, "travel_minutes": 45}`, or
  `null`. While Accepted, `arrives_at` is `null`: it arrives the same day as
  the Pickup Date, and no clock time is shown. Once Picked Up, `arrives_at` is
  `picked_up_at` plus the travel time. `null` before acceptance, from Arrived
  on, for a Buyer Pickup, and without `travel_minutes`.
- Trip objects (`/api/movers/trips/`, `v3/trips/`) add `stops` (each drop-off
  with its Order's `eta`) and `eta_is_estimate`. When the Mover typed no ETA,
  `eta` now defaults to the last stop's `arrives_at` once it has one, with
  `eta_is_estimate: true`.

**App change:** optional; show the ETA beside the Pickup Date. It must be
labelled as an estimate (Delimitation 6), and before pickup show only "the
same day as pickup", never a time. Show an estimated Trip `eta` as an
estimate too.

## Open Delivery filters and saved defaults (2026-12-20, capstone ticket 09)

Two additive changes under `/api/movers/`:

- `GET open-deliveries/` takes optional filters: `max_km` (road distance),
  `max_km_to_pickup` and `max_km_from_dropoff` (straight-line km from the
  Mover's registered company address), `pickup_from`/`pickup_to` (Pickup
  Date), `min_kg`/`max_kg`, `min_lead_days`/`max_lead_days` (days from today
  to the Pickup Date), and `sort` (`pickup_date`, `fee`, `fee_per_km`,
  `weight`, `distance`; a leading `-` for highest or latest first). With
  none, the list is as before. A refused filter is a `400` naming it; a
  Mover whose address has no map pin gets a `400` explaining why for the
  two straight-line filters.
- `GET`/`PUT open-deliveries/filters/` (new) reads and replaces the
  Mover's saved default filters (`{}` clears them). The list never applies
  them by itself.

**App change:** optional. To offer filters, read `open-deliveries/filters/`
when Open Deliveries opens, send those values as query parameters, and
label `max_km_to_pickup` and `max_km_from_dropoff` as "straight line" (the
road is longer; fees always use the road distance). Show a `400`'s message
next to the filter it names.

## Buyer standing and Farm area (2026-12-18, UI refresh ticket 08)

Two additive, read-only changes under `/api/businesses/`:

- `GET strikes/` (new) gives the signed-in Buyer their own Strikes, newest
  first, and `unpaid_blocks`: the Orders closed as Unpaid that still keep
  them from proposing.
- Each `v3/listings/` item adds `farm_area`: the barangay, town and province
  where the produce is collected, or `null`.

**App change:** optional; show the Buyer's Strikes and any Unpaid block on
their profile, and the Farm's town on each Listing.

## Conversations show their latest message (2026-12-18, UI refresh ticket 07)

Every conversation object, for every role (`/api/farmers/`, `/api/businesses/`
and `/api/movers/` `conversations/…`), adds `last_message`: `{"body",
"created_at", "from_me", "image_count"}` for the latest message (`body` cut to
140 characters), or `null` before the first one. The field is additive; the
list order is unchanged. **App change:** optional; show a preview and a time
on each conversation row.

## v3 Orders name their Farm (2026-12-17, UI refresh ticket 04)

Every v3 Order object, for the Farmer (`/api/farmers/v3/orders/…`) and the
Buyer (`/api/businesses/v3/orders/…`), adds `farm_name`: the name of the Farm
the Order's Crop grows on, or `null` if the Farm has no name. The field is
additive; nothing else changes. **App change:** optional; show it on each
Order row and in the Order detail so the Buyer sees which Farm it comes from.

## Code review fixes (2026-12-17)

Every v3 Order object adds `switched_to_pickup_at` (when the Buyer switched an
unchosen Delivery to Buyer Pickup, else `null`). If that was after the Pickup
Date, the Buyer has the day of the switch and 3 more to collect; show that as
the last day to collect rather than 3 days after the Pickup Date. A Farmer
also gets `order.cancelled` when the system cancels an unchosen Delivery whose
Buyer didn't answer within 2 days (stock back on the Crop). No request
changes.

**Buyer apps** (`/api/businesses/`): `report-problem/` stays open while the
Payment is requested and unpaid, also once it is overdue (no more 409 "Your
24 hours to pay have run out"). `POST v3/orders/` answers 409 `"An earlier
Order of yours was closed as Unpaid. Contact Farm to Home before proposing a
new Order."` until Staff lift the block. The Buyer's Order adds
`unchosen_choice_until`: answer `unchosen-choice/` by then, or the Order is
cancelled for free.

**Mover apps** (`/api/movers/`): an unchosen Delivery leaves
`open-deliveries/` once its Buyer is offered cancelling or Buyer Pickup on the
Pickup Date; `choose/` then answers 404.

## A reported problem is settled by Staff (2026-12-17, ticket 44)

When the Buyer reports a problem instead of paying, every v3 Order object now
says what kind (`problem_kind`: `short`, `damaged` or `wrong`, else `null`),
and the Order's `pay_by` is `null` while it waits for Staff. Staff then settle
it: `problem_settled_at` is set, `total` becomes what the Buyer now owes, and
`farmer_shortfall` / `delivery_fee_shortfall` say how much less your Payout
for the produce and the Delivery Fee Payout will be (`null` until settled).
The Buyer gets a fresh 24 hours (`pay_by` again). Settled at nothing, the
Order is `completed` with no Payout. You get the new notification kind
`order.problem_settled` (`{"order_id", "version": 3}`), as does the Mover who
carried it. A collected Buyer Pickup (`picked_up`) can now have a reported
problem too. Show the kind with the Buyer's note, and the shortfall once
settled. No request changes.

**Buyer apps** (`/api/businesses/`): `report-problem/` now requires `kind`
(`short`, `damaged` or `wrong`) as well as `note`, accepts a collected Buyer
Pickup, and is open for the 24 hours to pay (from `payment_requested_at`).

## `payouts/` drops amounts owed (2026-12-17, ticket 47)

v3 records nothing a Farmer owes, and a Payout is never reduced. `GET
payouts/` (and `GET /api/movers/payouts/`) no longer returns `owed_total` or
`owed`, and the Payout items no longer carry `deducted`. `amount` is the whole
share earned. Status `cancelled` can still appear on old Payouts only.

There are no refunds either: the Buyer's `refund.sent` notification kind is
gone.

**App change:** stop reading `owed_total`, `owed` and `deducted` (treat them
as absent). Remove any "you owe" note.

## Overdue Payments and the Unpaid status (2026-12-17, ticket 43)

The Buyer has 24 hours from the Payment request to pay. Every v3 Order object
adds `pay_by` (when those 24 hours run out, while the Buyer is asked to pay;
otherwise `null`) and `payment_overdue_at` (when they ran out unpaid, else
`null`). An overdue Order stays `arrived` (or `picked_up` for a Buyer Pickup)
and still completes, with your Payouts, if the Buyer pays late: show "The
Buyer's Payment is overdue; Farm to Home Staff are chasing it." If they never
pay, Staff close it with the new final status **`unpaid`**: show it as
ended ("Unpaid"); no Payout is made for it. You get the new notification kind
`order.unpaid` (`{"order_id", "version": 3}`), as does the Mover who carried
it. No request changes.

## Uncollected Buyer Pickups lapse; the unchosen choice is `cancel` (2026-12-17, ticket 45)

A Buyer Pickup the Buyer hasn't collected within 3 days after its Pickup Date
now becomes `lapsed` (history `by: "system"`, note `"Not collected within 3
days after the Pickup Date"`). Its stock goes back to your Crop, and you and
the Buyer get `order.lapsed` (sent again for the first time since ticket 40).
Show "Lapsed: not collected" on such Orders; after it lapses `picked-up/`
returns 409. Nothing was paid, so no Payout is affected.

**Buyer apps** (`/api/businesses/`): `POST v3/orders/<id>/unchosen-choice/`
takes `{"choice": "cancel"}` instead of `"refund"` (`"refund"` is now `400`).
Cancelling is free, with no Strike. A lapsed Buyer Pickup gives the Buyer a
Strike; tell Buyers on an Accepted Buyer Pickup to collect it by 3 days after
the Pickup Date.

**App change:** Buyer apps send `"cancel"`. Nothing changes shape.

## A Buyer's record on Orders and Open Deliveries (2026-12-17, ticket 48)

Every v3 Order you get from `v3/orders/…` adds `buyer_record`:
`{"strikes": 2, "completed_orders": 3}`, the Buyer's Strikes and their
Completed Orders. The Buyer pays on receipt, so show it on each Proposed
Order before you accept, for example "3 Completed Orders · 2 Strikes".
Additive; nothing else about the Buyer is added.

**Mover apps** (`/api/movers/`): each Open Delivery from `open-deliveries/`
adds the same `buyer_record`; show it before the Mover chooses.

## No more paying first: `paid`, `confirm_by` and `waiting` are gone (2026-12-17, ticket 41)

The cleanup after tickets 39 and 40. v3 Order `status` is never `paid` any
more: the values are `proposed`, `accepted`, `picked_up`, `arrived`,
`completed`, `declined`, `withdrawn`, `lapsed` and `cancelled` (`?status=paid`
returns an empty list). Older Orders' `history` may still contain a `paid`
step; show it as "Paid". The v3 Order object no longer has `confirm_by`
(it was always `null` since ticket 40). A Preorder's Payout no longer waits
for the Crop to be Ready for Delivery, so a Payout's `status` is never
`waiting`, and reporting a Crop Stage releases nothing. `POST
v3/orders/<id>/picked-up/` on a Buyer Pickup only ever takes an Accepted
Order. The notification kinds `order.paid` and `order.arrived` are gone (not
sent since ticket 40).

**Buyer apps** (`/api/businesses/`): `POST v3/orders/<id>/confirm/` is
removed (`404`). Paying is the only way a Buyer completes an Order; remove
any "Confirm it arrived" button.

**App change:** drop `paid`, `waiting` and `confirm_by` handling. Nothing else
changes shape.

## Delivered Orders are paid on arrival (2026-12-17, ticket 40)

The Buyer no longer pays before pickup. For an Order you deliver yourself
(`fulfilment: "farmer_delivers"`), `POST v3/orders/<id>/picked-up/` now takes
an **Accepted** Order (`409` `"Only an Accepted Order can be marked Picked
Up."` otherwise): show "Picked up" on Accepted Orders you deliver. `POST
v3/orders/<id>/arrived/` sets `payment_requested_at` and asks the Buyer to
pay; the Order turns `completed` by itself once the Buyer's Payment clears,
and then your produce Payout and, as you carried it, the Delivery Fee Payout
go out. Show "Waiting for the Buyer's Payment" on Arrived Orders. No Order
becomes `paid` any more, `confirm_by` stays `null`, an Accepted Order no
longer lapses, and `order.paid` is no longer sent.

**Mover apps** (`/api/movers/`): Open Deliveries are Accepted Orders, and
chosen Deliveries have `status: "accepted"` (not `"paid"`) until picked up.
`v3/trips/`, `v3/deliveries/<id>/picked-up/` and `release/` take Accepted
Deliveries (the Trip error now reads `"Each order must be a Delivery you
chose that is not picked up or on a Trip yet."`). After Arrived, the Buyer is
asked to pay; the Delivery Fee Payout follows their Payment. A Buyer may
withdraw an Accepted Order you chose: it leaves your list and Trip, and you
get `order.withdrawn`.

## A Buyer Pickup is paid at pickup (2026-12-17, ticket 39)

`POST v3/orders/<id>/picked-up/` on a Buyer Pickup (`fulfilment:
"buyer_pickup"`) now takes an **Accepted** Order: the Buyer no longer pays
before collecting. It answers `200` with `status: "picked_up"` (not
`completed`) and sets the new `payment_requested_at`; the Buyer is asked to
pay. The Order turns `completed` by itself once the Buyer's Payment clears,
and your Payout follows. Show "Buyer collected it" on Accepted Buyer Pickups,
and "Waiting for the Buyer's Payment" on Picked Up ones. A Buyer Pickup
already `paid` (a Delivery switched to Buyer Pickup) still completes in this
call, as before. Marking it twice answers `409` `"Only an Accepted Buyer
Pickup can be marked Picked Up."`. Every v3 Order object adds
`payment_requested_at` (`null` until the Payment is requested). Delivered
Orders are unchanged for now.

## Entering stock takes accepted Preorders first (2026-12-17)

`PATCH listings/<id>/` with `available_stock_kg` on a Crop with accepted
Preorders now takes those Preorders from the entered stock first. The
response's `available_stock_kg` is what is left for ordinary Orders (for
example 100 kg entered with 80 kg preordered returns `20.00`). Show the
returned value, not the one typed in. Editing again sets what is left and
never takes a Preorder twice. If the harvest is smaller than the Preorders,
stock becomes `0.00` and the Farmer gets a new notification kind,
`preorder.short` (`data`: `{"crop_id": int, "order_ids": [int, ...]}`);
Staff are told too. Request and response shapes are unchanged.

## A failed Arrived keeps the uploaded photo (`v3/orders/<id>/arrived/`, 2026-12-17)

If `POST v3/orders/<id>/arrived/` fails after the photo was checked (for
example `409` because the Order was already marked Arrived), the server now
deletes its own copy and keeps your uploaded file. You can send the same
`photo` token again while it is valid (1 hour) instead of uploading again.
Responses are unchanged; no app change is needed.

## Arrival photo rate limit (v3, 2026-12-17)

`POST v3/orders/<id>/photo-slot/` and `POST v3/orders/<id>/arrived/` share a
limit of 120 requests per hour per Account (`arrival_photo`). Past it they
answer `429`; show "too many attempts, try again later" and do not retry
automatically. Mover Managers have the same limit on
`/api/movers/v3/deliveries/<id>/photo-slot/` and `.../arrived/`.

## Payout amounts are Decimals (farmers and movers `payouts/`, 2026-12-17)

`GET /api/farmers/payouts/` and `GET /api/movers/payouts/` used to build
`amount`, `deducted`, `settled`, `remaining` and the three totals from floats.
They are now Decimals rounded half-up to 0.01, the same as the v3 Order's
money fields. The JSON is unchanged: they are still **numbers** (`4200.0`).
Keep parsing them as numbers; no app change is needed.

## v3 Delivery notification kinds use the glossary's words (ticket 32, 2026-12-17)

v3 isn't released yet. If you have started on v3 Orders, a Farmer's inbox
now uses these kinds:

- `delivery.chosen` (was `delivery.claimed`): a Mover chose the Delivery.
- `delivery.unchosen` (was `delivery.unclaimed`): no Mover chose it by the
  Pickup Date, or the Buyer switched it to Buyer Pickup.

Notifications already stored are rewritten by migration
`api 0024_delivery_chosen_kinds`. The v1/v2 kinds are unchanged. No field of the
Farmer's v3 Order object was renamed (the Mover's `claimed_at` and the
Buyer's `unclaimed_choice_open` were).

## Your own Payouts: `payouts/` (new, 2026-12-16)

`GET payouts/` (Farmer JWT, read-only) lists the Farmer's newest 200 Payouts
and what they owe. Mover Managers have the same endpoint at
`GET /api/movers/payouts/` (Delivery Fee Payouts).

```json
{"paid_out_total": 4200.0, "upcoming_total": 715.0, "owed_total": 0.0, "owed": [],
 "payouts": [{"payout_id": 3, "order_id": 140, "kind": "farmer", "kind_label": "Farmer Payout",
              "amount": 4200.0, "deducted": 0.0, "currency": "PHP", "status": "succeeded",
              "status_label": "Paid out", "created_at": "…", "completed_at": "…"}]}
```

- Money values (`amount`, `deducted`, the three totals, and `owed` items'
  `amount`, `settled`, `remaining`) are JSON **numbers** (Decimals rounded
  half-up to 0.01 since 2026-12-17; see above). `payout_id` and `order_id`
  are integers; `created_at` and `completed_at` are ISO 8601 (`completed_at`
  may be `null`).
- `kind` is `farmer` or `delivery_fee`. `status` is `no_number`, `pending`,
  `sending`, `sent`,
  `succeeded`, `failed` or `cancelled`. Show `kind_label` and `status_label`
  as they come.
- `owed` items are `{order_id, amount, settled, remaining, created_at}`:
  amounts the Farmer owes after Staff cancelled an Order they were already
  paid for. They are taken out of later Payouts (`deducted`).

**App change:** optional. Show it on the Farmer's earnings or profile screen.

## Payout number: `payout-number/` (new, 2026-12-15)

Every Payout goes to the Farmer's one GCash Payout number. Without one, the
Farmer's Payouts are held (`no_number`) and they get `payout.needs_number`.

- `GET payout-number/` →
  `{"gcash_number": "+639171234567" or null, "pending_change": {"gcash_number", "requested_at"} or null}`.
- `PUT payout-number/` `{"gcash_number": "0917 123 4567"}` (string, max 32,
  any PH mobile spelling; stored as `+639XXXXXXXXX`). The response is the
  object above plus `outcome`:
  - `200` `"set"`: the first number takes effect at once and held Payouts are sent.
  - `202` `"requested"` (with `detail`): a different number waits for Staff.
    Payouts keep going to the current number until Staff approve it.
  - `200` `"unchanged"`: the current number was sent again; any waiting
    request is withdrawn.
  - `400` `{"gcash_number": ["Enter a GCash mobile number, such as 0917 123 4567."]}`.
- New notification kinds: `payout_number.requested`, `payout_number.approved`,
  `payout_number.rejected` (all `data: {}`, also emailed), and
  `payout.needs_number`, `payout.sent` (`data: {"order_id": int}`). Open
  Profile for them.

Mover Managers have the same endpoint at `/api/movers/payout-number/`.

**App change:** add a Payout number screen. Treat `202` as success and show
`pending_change` until Staff decide.

## v3 Orders for Farmers (new, 2026-12-15; `mover` added 2026-12-16)

A new Order flow in which a Buyer proposes an Order at an Agreed Price and the
Farmer accepts or declines it. v1 `orders/` is unchanged, and v3 Orders never
appear in it. The full flow, statuses and errors are under "Orders (v3)" in
[API_GUIDE.md](../API_GUIDE.md#orders-v3).

| Endpoint | Body | What it does |
|---|---|---|
| `GET v3/orders/` | `?status=` (optional), paginated (opt-in) | Orders on your Listings, newest first |
| `GET v3/orders/<id>/` | | One Order, with its history |
| `POST v3/orders/<id>/accept/` | `{"pickup_date": "YYYY-MM-DD"}` | Proposed → Accepted; stock is held (not for a Preorder before the harvest); the Buyer pays on receipt (ticket 40) |
| `POST v3/orders/<id>/decline/` | `{"reason": "…"}` (optional, max 255) | Proposed → Declined |
| `POST v3/orders/<id>/picked-up/` | none | Accepted → Picked Up. For a Buyer Pickup the Buyer collected it and is asked to pay; it completes when they do (ticket 39) |
| `POST v3/orders/<id>/photo-slot/` | `{"content_type", "size"}` | Upload slot for the arrival photo (JPEG, PNG or WebP, 5 MB) |
| `POST v3/orders/<id>/arrived/` | `{"photo": "<upload_token>"}` (required) | Farmer delivers: Picked Up → Arrived |
| `GET v3/orders/<id>/photo/` | | `{"url"}`, valid 5 minutes |

`status` values: `proposed`, `accepted`, `picked_up`, `arrived`,
`completed`, `declined`, `withdrawn`, `lapsed`, `cancelled` (`paid` was
removed in ticket 41). The last four
endpoints are only for Orders the Farmer carries (`picked-up/` also for Buyer
Pickups); Orders a Mover carries give `404` there.

**v3 Order object** (built by hand, so decimals are JSON **numbers**):

| Field | Type |
|---|---|
| `order_id`, `listing_id`, `crop_id`, `buyer_id`, `farmer_id` | integer |
| `version` | integer, always `3` |
| `status` | string, one of the values above |
| `listing_title`, `crop_name` | string |
| `farm_name` | string, or `null` if the Farm has no name (added 2026-12-17) |
| `is_preorder`, `has_arrival_photo` | boolean |
| `fulfilment` | `buyer_pickup`, `farmer_delivers` or `mover` (fixed at proposal) |
| `listing_price_per_kg`, `quantity_kg`, `agreed_price_per_kg`, `produce_total`, `delivery_fee`, `total` | number |
| `distance_km` | number, or `null` for a Buyer Pickup |
| `route_attribution` | `"© OpenStreetMap contributors"` whenever `distance_km` is set, else `null`; show it next to the distance |
| `pickup_date` | `YYYY-MM-DD`, `null` until accepted |
| `proposed_at`, `accepted_at`, `picked_up_at`, `arrived_at`, `payment_requested_at`, `problem_reported_at`, `completed_at` | ISO 8601 datetime or `null` |
| `decline_reason`, `problem_note` | string or `null` |
| `mover` | `{"name": string, "user_id": integer}` while a Mover holds the Delivery, else `null` (added 2026-12-16) |
| `history` | `[{"status", "by", "at", "note"}]`, oldest first; `by` is `buyer`, `farmer`, `mover`, `staff` or `system` |

New notification kinds a Farmer receives (`data` is
`{"order_id": int, "version": 3}`): `order.proposed`, `order.withdrawn`,
`order.lapsed`, `order.problem`, `order.completed`,
`delivery.chosen`, `delivery.released`, `delivery.unchosen`; `order.cancelled`
now also comes for v3 Orders (with `"version": 3`). Use `version` to open the
v3 Order screen.

**App change:** none for existing screens. To support v3, add the screens
above; until then Farmers answer v3 proposals on the web portal.

## Listings: `farmer_delivers` (new field, 2026-12-15)

`farmer_delivers` (boolean) is a new field on the listing object returned by
`listings/` and `listings/<id>/`. `POST listings/` accepts it (optional,
default `false`) and `PATCH listings/<id>/` changes it. `true` means the
Farmer carries delivered v3 Orders from this Listing themselves; otherwise a
Mover does. Changing it does not affect Orders already proposed.

**App change:** none required (the field is additive and defaults to
`false`). Offer a "Farmer delivers" switch on the listing form if the app
supports v3 Orders.

## Calendars: `crop_stage`, and editing a schedule keeps it (2026-12-15)

- New field `crop_stage` on `GET` and `PATCH listings/<id>/calendar/`: a
  string, one of `land_preparation`, `planting`, `growing`, `harvesting`,
  `packing`, `ready_for_delivery`, `delivered`, or `null` (not reported).
  Send `null` to clear it. An unknown value gives
  `400 {"crop_stage": ["\"x\" is not a valid choice."]}`.
- **Behaviour change:** editing schedule dates or quantities no longer resets
  the stored stage (`calendar_status`). Before, every `PATCH` wiped it. The
  stage now changes only when `crop_stage` is sent.
- The stage is what the Farmer reports; nothing works it out from the dates
  any more. Setting `ready_for_delivery` (or `delivered`) releases Payouts on
  that Crop's Preorders.

**App change:** show the stage and let the Farmer set it. If the app relied
on a schedule edit to clear the stage, send `"crop_stage": null` instead.

## Registration refuses a phone number already in use (2026-12-15)

V1 `register/` (and `v2/register/`) used to accept a phone number that
another Account already held. They now answer
`400 {"phonenumber": ["This phone number is already used by another account."]}`
when an active Account holds the number in any spelling (`0917…`, `+63917…`,
with spaces). Numbers held only by deleted Accounts can be reused. Buyer and
Mover registration do the same on `phone_number`.

**App change:** show the message on the phone field, and point the Farmer to
account recovery (`code-requests/`, then `recover/`) instead of registering
again.

In the same release, `verify-code/` and `recover/` accept Verification Codes
in lowercase or with spaces or dashes (up to 32 characters). No app change is
needed; the app may stop upper-casing the code itself.

## The Mover API is `/api/movers/`; `/api/logistics/` is deprecated (2026-12-15)

Every Mover endpoint now answers under **`/api/movers/`**, with the same
paths, tokens, request bodies and JSON keys (`company_id`, `business_name`,
`delivery_company_id`). The old prefix is a deprecated alias that will be
removed: each of its responses carries `Deprecation: true` and
`Link: </api/movers/…>; rel="successor-version"`. Mover responses also gain
`mover_name`, and the Mover Manager role is now called `Mover_Manager`
(registration still accepts `Logistics_Manager`).

**App change (Mover apps):** change the base URL to `/api/movers/`. Existing
tokens keep working. Also note the breaking change from the same redesign:
`POST /api/movers/trips/` now needs `driver_id` (one of the Mover's Drivers,
`GET /api/movers/drivers/`) and gives `400` without it. See the Mover API in
[API_GUIDE.md](../API_GUIDE.md#mover-api-apimovers).

## Password change returns new tokens (Buyer, Mover)

`PATCH /api/businesses/me/` and `PATCH /api/movers/me/` with
`new_password` now include `"access"` and `"refresh"` in the response. Save
them: every older token stops working. (The farmer endpoints already did this.)

## Notifications (new, all roles)

Every role's API (`/api/farmers/`, `/api/businesses/`, `/api/movers/`) now
has an in-app inbox:

- `GET notifications/` newest first (`?unread=1`, `?limit=`/`?offset=`).
  Items: `notification_id`, `kind`, `title`, `body`, `data` (for example
  `{"order_id": 12, "trip_id": 3}` or `{"conversation_id": 5}`),
  `created_at`, `read_at`.
- `GET notifications/unread-count/` → `{"unread": n}`. Poll this for a badge.
- `POST notifications/<id>/read/` and `POST notifications/read-all/`.

Kinds: `account.approved`, `account.rejected`, `account.verified`,
`documents.requested`, `order.placed`, `order.cancelled`,
`delivery.assigned`, `trip.planned`, `trip.in_transit`, `trip.completed`,
`message.received`. Use the prefix before the dot to choose the screen to
open. There is no push yet.

## Mover V2 registration (new)

The Mover API (`/api/movers/`) now has the same private-document flow as buyers:

1. `POST v2/register/upload-urls/` with `{"files": [{doc_type, content_type,
   size}, …]}` for all seven types: `ltfrb_franchise_for_trucking`,
   `vehicle_photo`, `vehicle_driver_license`, `national_id`,
   `official_receipt`, `certificate_of_registration`, `nbi_clearance`.
2. `PUT` each file to its `upload_url` with the returned `upload_headers`.
3. `POST v2/register/` with the V1 body (without `documents`) plus
   `password_confirm` and `uploads` (the seven `upload_token`s). Returns
   `201 {"user_id"}`; 409 for a taken username or reused upload.
4. After a rejection whose documents were purged, `POST v2/reapply/` with
   `{username, password, uploads}`.

V1 `register/` still works.

## Rate limits (429)

`login/`, `verify-code/`, `recover/`, `code-requests/`, `token/refresh/`,
`register/` and `document-requests/` (all roles) are now rate-limited per
client IP and per username or phone number. When a limit is hit the response is
**HTTP 429** with `{"detail": "Request was throttled. Expected available in N
seconds."}`, plus a `Retry-After` header. Show a "too many attempts, try again
later" message; don't retry automatically.

## Pagination (opt-in) and phone format

List endpoints accept `?limit=N` (1–100) and `?offset=M`, and then return
`{count, limit, offset, next, previous, results}`. Without `limit`, they
return the same plain array as before.

The endpoints are: farmer `farms/`, `crops/`, `listings/` and `orders/`; buyer
`listings/` and `orders/`; Mover `vehicles/`, `deliveries/` and `trips/`;
and `conversations/`. New app versions should always send `limit` and follow
`next`.

Phone numbers are saved in the form `+639XXXXXXXXX`. You can still send
`09XXXXXXXXX`, `+63 9XX…` or similar; the server converts them. Verification
and recovery match any of these forms.

## Migrations to apply

`manage.py migrate` (farmers 0010 audit action, farmers 0011 farm/crop photos,
farmers 0012 expense date, farmers 0013 listing markup, api 0014 document object
storage, api 0017 conversations, businesses 0005 order requests and 0006 buyer
upload claims, api 0018 mock buyers, api 0019 cache table, api 0020 / farmers 0014 / businesses 0007 /
logistics 0005 integrity checks).

## Buyer portal and conversations

See [API_GUIDE.md](../API_GUIDE.md) for private
buyer registration uploads, reapplication after document purge, retry-safe
orders, and two-way conversations across all three roles. The old farmer
`GET messages/` and Buyer/Mover `POST farmer-messages/` endpoints have been
removed; their stored records are retained, not migrated into conversations.
Farmer and buyer web dashboards now include Messages;
the Mover messaging interfaces are APIs for the mobile team. Schedule the
document retention command described there.

Optional private mock buyers use `mock-buyers/` and are disabled unless
`ENABLE_MOCK_BUYERS=true`; see [API_GUIDE.md](../API_GUIDE.md#mock-buyers-feature-flag) for scheduling replies,
deletion semantics, and limitations.

## 1. Registration with image uploads (V2)

- `POST v2/register/upload-urls/` returns presigned R2 upload slots for the
  profile photo and verification documents; the client `PUT`s the files to R2.
- `POST v2/register/` registers using the returned object keys instead of URLs.
  V1 `register/` (URL based) is untouched.
- Rules enforced by the server (mirror them in the app): password entered twice,
  field lengths match the database, farm size 0.1 to 1000 ha (units: hectare,
  square_meter, square_yard), farm house number optional, 4-digit postal code,
  Region III addresses only, GPS pin must be confirmed.
- Postal codes are looked up from the Region III data set
  (`dashboard/static/dashboard/region3_postal_codes.json`) by locality code.
- Rejected registrations stay in the database with a rejected verification
  status; their files are purged after 90 days. Approved files are kept.
- Document re-requests by staff: `v2/document-requests/<id>/upload-url/` and
  `v2/document-requests/<id>/submit/`.

## 2. Login, verification code and tokens

- `verify-code/` then `login/` as before. After registration the user is sent to
  login.
- **Fix:** `token/refresh/` returned HTTP 500 (`FieldError: user_id`). It now
  works with rotation and blacklisting (access 15 min, refresh 7 days). Mobile
  refresh was affected by the same bug; retest it.

## 3. Profile

- `GET/PATCH me/` for name and username (unchanged endpoint).
- New `POST v2/me/password/` `{current_password, new_password}`; common/weak
  passwords are rejected by Django validators.
- **Behaviour change:** changing the password through `PATCH me/` or
  `v2/me/password/` now invalidates every existing farmer token. Both responses
  include a new `access` and `refresh`; the app must save them. Tokens issued
  before this release are not bound to a password and are rejected, so every
  farmer has to sign in again once after the deploy.
- New `POST v2/me/phone/` `{phone_number, current_password}`; this signs the
  user out, so the app must send them to login.

## 4. Staff code re-issue

Staff can generate a new verification code for a registrant; each issue is
written to the audit trail as `CODE_REISSUED`.

## 5. Farms (V2)

- `POST v2/farms/` adds a farm (optional `farm_name`, same address and size
  rules as registration). Unlimited farms per farmer.
- `GET farms/` now also returns `farm_name` and `photo_url` (additive).
- `PUT/DELETE v2/farms/<id>/photo/` sets or removes the farm photo.

## 6. Crop pictures and growth photos (V2)

- `PUT/DELETE v2/crops/<crop_id>/photo/`: one main picture per crop.
- Stage photos: `GET/POST v2/crops/<crop_id>/stage-photos/`,
  `DELETE v2/crops/<crop_id>/stage-photos/<photo_id>/`. Stages:
  land_preparation, planting, growing, harvesting, packing. Each photo has a
  taken-on date and optional caption. Max 10 per crop per stage.
- `listings/` and `crops/` gain `image_url` (additive).
- Buyer listing responses gain `image_url` and `stage_photos` (additive; ignore
  unknown keys). Stage photos belong to the crop, so every listing of the same
  crop shows the same photos.

## 7. Upload flow and limits (all photos)

1. `POST v2/uploads/` `{purpose, content_type, size}` gives `upload_url`,
   `upload_headers`, `upload_token`.
2. `PUT` the bytes to `upload_url` with `upload_headers` (no bearer token).
3. Send `upload_token` to the attach endpoint.

JPEG, PNG or WebP, max 5 MB, content must match the type. Tokens last 1 hour and
are tied to the user and purpose. View URLs expire after 5 minutes; refetch
instead of caching. When storage is not configured, URLs are `null` and slot
requests return 503.

## 8. Calendars

Existing `listings/<id>/calendar/` GET/PATCH is used by the web (add/edit
calendar, packing days, expected quantity, delivery date). No change.

## 9. Listing operating expenses

- `GET/POST listings/<listing_id>/expenses/` lists and adds expenses as before.
  Responses now include the additive `expense_date` field (`YYYY-MM-DD` or
  `null`); POST accepts this optional field so older mobile clients still work.
- `PATCH listings/<listing_id>/expenses/<expense_id>/` updates `tag`, `amount`
  and/or `expense_date` (`null` clears the date). `DELETE` deletes the
  expense for the farmer and returns 204 (since 2026-12-24 a soft delete:
  the line is kept, not shown). Both are limited to the farmer's own listing.
- Existing expenses have no recorded date after migration. The web form requires
  a date for new entries but permits editing an older undated entry without
  inventing a date. Expenses are per listing and do not change listing prices.
- The web form defaults new expense dates to the device's local date. The web
  dashboard uses `GET listings/<listing_id>/pricing/` for the server-calculated
  suggestion and `PATCH` with `{"markup_per_kg": "2.50"}` to save a fixed peso
  markup per kg. It is stored per listing, shared across devices, and does not
  change the listing price. Existing listings start at zero; previous
  browser-only markups must be re-entered. The response includes decimal-string
  markup, expense total, expected kilograms and suggested price; the suggestion
  is `null` with `unavailable_reason` (`no_expenses` or `missing_quantity`) if
  prerequisites are missing. See [API_GUIDE.md](../API_GUIDE.md) for calculation and limits.

## Staff web changes (no app impact)

Farmer detail page shows profile photo, documents, farm and crop photos, and
stage photos via `dashboard/farmer-photos/<kind>/<id>/`.
