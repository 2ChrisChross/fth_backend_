# 04: Codes on the errors the app matches by words

**Source:** the mobile team's guide "FTH backend guide: what the mobile app uses and when" (private folder, 2026-12-23), checked against fth-web-v3 by the lead the same day; the owner said "Continue" to the lead's proposal to build these four.

**Status:** ready-for-agent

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
