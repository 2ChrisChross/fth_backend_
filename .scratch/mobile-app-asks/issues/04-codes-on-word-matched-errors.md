# 04: Codes on the errors the app matches by words

**Source:** the mobile team's guide "FTH backend guide: what the mobile app uses and when" (private folder, 2026-12-23), checked against fth-web-v3 by the lead the same day; the owner said "Continue" to the lead's proposal to build these four.

**Status:** resolved (branch mobile-03-04-profile-codes)

**Blocked by:** none

The app decides what to do by finding these words in error messages; rewording them would silently change the app. Add a `code` beside each, keep every word.

| Words the app looks for | What the app does |
|---|---|
| "verification is required" | Sends the Farmer to the code screen |
| "cannot use farmer login" | Tells the person to choose another role |
| "cannot log in here" | Asks the Buyer or manager what to do next |
| "no map pin", "map pin is not valid" | Explains why delivery cannot be priced |
| "road distance", "no road route" | Explains why delivery cannot be priced |
| "request key" | Makes a new idempotency key and tries again |

## What to build
- Find every place each phrase is raised (login views, delivery fee / quote, idempotency in propose and batch). Add a stable `code` to the same response body (e.g. `verification_required`, `wrong_role_login`, `cannot_log_in_here`, `map_pin_missing`, `map_pin_invalid`, `road_distance_unavailable`, `no_road_route`, `request_key_reused`; pick clear names, one per meaning). Status codes and message words unchanged. Where the phrase sits inside a field error list, put `code` where it can't be mistaken for a field (check how ticket 04 of architecture-deepening handled `portal.js` `flatten` with a string `code`).
- A test per phrase asserts both the old words and the new code.
- A guard test: each of the eight phrases still occurs in the code, so a future rewording fails a test.

## Also: a note for the mobile developers
Add one entry to the top of `farmers/MOBILE_API_CHANGELOG.md` summarising what changed since build v27's snapshot (backend a2da918), add-only:
- `actions` on every v3 Order (Available Actions; draw buttons from them);
- Order `history` items carry `type`; a switch to Buyer Pickup adds an entry with `type: "switched_to_buyer_pickup"` (status still `accepted`): draw steps only from `type: "status"`;
- new refusal codes: `payment_overdue`, `unpaid_block` (409), Trip refusal codes, and this ticket's codes;
- Movers can ask for a Strike Review (`POST /api/movers/strikes/<id>/review/`); Buyers already can;
- seven new SMS notice kinds appear in sms-settings with their labels automatically;
- the old routes the app still calls (`farmers/orders/`, `businesses/v2/orders/`, `movers/deliveries/`, `movers/trips/`, `/api/verify-code/`) stay until the app stops calling them.
Point to tickets 01–03 of this folder for the new routes.

## Docs
API_GUIDE.md (codes), farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md.

## Comments

### 2026-12-23 — built (branch mobile-03-04-profile-codes)

Every phrase was found where it is raised and given one code (status codes
and words unchanged; the words are now module constants):

| Phrase | Code | Where |
|---|---|---|
| "verification is required" | `verification_required` | `farmers/views.py` `login_user` |
| "cannot use farmer login" | `wrong_role_login` | the same |
| "cannot log in here" | `cannot_log_in_here` | `shared/account_api.py` `LoginView` (Buyer, Mover Manager) |
| "no map pin" | `map_pin_missing` | `delivery_fees.route_for` (Farm and Business), `routing.parse_gps` |
| "map pin is not valid" | `map_pin_invalid` | `routing.parse_gps` |
| "road distance" | `road_distance_unavailable` | `routing.RoutingUnavailable` (unavailable and not configured) |
| "no road route" | `no_road_route` | `routing` `NO_ROUTE` |
| "request key" | `request_key_reused` | `order_flow.propose` (v3 and each batch item), `commerce.OrdersView.post` (v2) |

`RoutingError` and `DeliveryFeeError` carry a `code`; `OrderFlowError` has
an optional `code` that `orders_v3.flow_error_body` puts beside the field's
list or `detail`, as the Trip refusals do. The quote answers
`{"detail", "code"}`, a proposal `{"delivery_choice": [...], "code"}`, a
batch item the same, and a batch whose items all fail with one message has
the code at its top as well (the batch already did that for a shared code).

Decisions:
- **One code for "cannot log in here"**, though it covers two reasons (not
  verified, another role): the words don't tell them apart either, and
  splitting would tell more than today's answer does.
- **One `map_pin_missing`** for the Farm and the Business, as the ticket's
  table has one phrase; the message still says which.
- **"road distance" is one meaning** (try later): both "unavailable right
  now" and "not configured" are `road_distance_unavailable`, 503.
- **`map_pin_invalid` is reserved:** `has_pin` answers an unreadable pin as
  missing before the router is asked, so no Delivery Fee refusal carries it
  today; its HTTP test patches `has_pin`. Not changed, to keep today's
  answers.
- **v2 `orders/`** also gets `request_key_reused` (the same phrase on an old
  route the app still calls); the docs said that 409 "has none".
- **Left without a code:** the weight band's refusal, and the Mover's road
  matrix and stop order (the app doesn't match their words).
- **Readers:** the Buyer portal's `flatten` already hid a string `code`. The
  Farmer portal's own `flatten` did not (the Farmer login's 403 would have
  shown `wrong_role_login`), nor did the Buyer selection's per-item `said`;
  both now leave it out (JS tests in `farmers/test_portal_refresh.js`,
  `businesses/test_buyer_basket.js`).
- `businesses/test_orders_batch.py` compared a reused key's item body
  exactly; it now expects the `code` beside the unchanged words.

Tests: `businesses/test_word_matched_codes.py` (a guard that each of the
eight phrases is still in its messages and the codes keep their names; the
routing errors' codes; one HTTP test per phrase asserting words and code,
the Delivery Fee ones on the quote, a proposal and a batch through the real
router with a faked connection). The note for the mobile developers is the
top entry of `farmers/MOBILE_API_CHANGELOG.md`.
