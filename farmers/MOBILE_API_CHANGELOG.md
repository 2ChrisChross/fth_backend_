# Mobile API changelog (web farmer portal work)

Changes made while building the web farmer portal. Most V1 endpoints continue
to work; the legacy one-way messaging endpoints have been removed as noted below.
Full payloads are in [API_GUIDE.md](../API_GUIDE.md). Base path: `/api/farmers/`.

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

## A failed Arrived keeps the uploaded photo (`v3/orders/<id>/arrived/`)

If `POST v3/orders/<id>/arrived/` fails after the photo was checked (for
example `409` because the Order was already marked Arrived), the server now
deletes its own copy and keeps your uploaded file. You can send the same
`photo` token again while it is valid (1 hour) instead of uploading again.
Responses are unchanged; no app change is needed.

## Arrival photo rate limit (v3)

`POST v3/orders/<id>/photo-slot/` and `POST v3/orders/<id>/arrived/` share a
limit of 120 requests per hour per Account (`arrival_photo`). Past it they
answer `429`; show "too many attempts, try again later" and do not retry
automatically. Mover Managers have the same limit on
`/api/movers/v3/deliveries/<id>/photo-slot/` and `.../arrived/`.

## Payout amounts are Decimals (farmers and movers `payouts/`)

`GET /api/farmers/payouts/` and `GET /api/movers/payouts/` used to build
`amount`, `deducted`, `settled`, `remaining` and the three totals from floats.
They are now Decimals rounded half-up to 0.01, the same as the v3 Order's
money fields. The JSON is unchanged: they are still **numbers** (`4200.0`).
Keep parsing them as numbers; no app change is needed.

## Password change returns new tokens (buyer, logistics)

`PATCH /api/businesses/me/` and `PATCH /api/logistics/me/` with
`new_password` now include `"access"` and `"refresh"` in the response. Save
them: every older token stops working. (The farmer endpoints already did this.)

## Notifications (new, all roles)

Every role's API (`/api/farmers/`, `/api/businesses/`, `/api/logistics/`) now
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

## v3 Delivery notification kinds use the glossary's words (ticket 32)

v3 isn't released yet. If you have started on v3 Orders, a Farmer's inbox
now uses these kinds:

- `delivery.chosen` (was `delivery.claimed`): a Mover chose the Delivery.
- `delivery.unchosen` (was `delivery.unclaimed`): no Mover chose it by the
  Pickup Date, or the Buyer switched it to Buyer Pickup.

Notifications already stored are rewritten by migration
`api 0024_delivery_chosen_kinds`. The v1/v2 kinds are unchanged.

## Logistics V2 registration (new)

`/api/logistics/` now has the same private-document flow as buyers:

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
`listings/` and `orders/`; logistics `vehicles/`, `deliveries/` and `trips/`;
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
`GET messages/` and buyer/logistics `POST farmer-messages/` endpoints have been
removed; their stored records are retained, not migrated into conversations.
Farmer and buyer web dashboards now include Messages;
the logistics messaging interfaces are APIs for the mobile team. Schedule the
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
  and/or `expense_date` (`null` clears the date). `DELETE` permanently deletes
  the expense and returns 204. Both are limited to the farmer's own listing.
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
