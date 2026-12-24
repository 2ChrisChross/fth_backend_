# Farm to Home API reference

Every HTTP endpoint of the Farm to Home backend, in one file. It is written
for mobile and web developers who call the API, and for whoever maintains it.

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) explains how the system is built.
- [docs/CHANGELOG.md](docs/CHANGELOG.md) records what changed and when.
- [farmers/MOBILE_API_CHANGELOG.md](farmers/MOBILE_API_CHANGELOG.md) lists
  changes that need action in the mobile app.

**Keep this file current.** When you add or change an endpoint, update its
entry here in the same commit, along with `docs/ARCHITECTURE.md` and
`docs/CHANGELOG.md`.

## Contents

1. [Conventions](#conventions)
2. [Farmer API (`/api/farmers/`)](#farmer-api-apifarmers)
3. [Buyer API (`/api/businesses/`)](#buyer-api-apibusinesses)
4. [Mover API (`/api/movers/`)](#mover-api-apimovers)
5. [Payments webhook (`/api/payments/`)](#payments-webhook-apipayments)
6. [Conversations (all roles)](#conversations-all-roles)
7. [Notifications (all roles)](#notifications-all-roles)
8. [Ratings (all roles)](#ratings-all-roles)
9. [SMS (all roles)](#sms-all-roles)
10. [Push notifications (all roles)](#push-notifications-all-roles)
11. [Web pages, dashboard and health check](#web-pages-dashboard-and-health-check)
12. [Known quirks](#known-quirks)

---

## Conventions

### Base URLs and roles

| Prefix | Who uses it | Token |
|---|---|---|
| `/api/farmers/` | Farmers (mobile app and farmer web portal) | Farmer JWT |
| `/api/businesses/` | Buyers (mobile app and buyer web portal) | Buyer JWT |
| `/api/movers/` | Mover Managers (mobile app and Mover web portal) | Mover JWT |
| `/api/logistics/` | **Deprecated** alias of `/api/movers/` for older clients | Mover JWT |
| `/api/payments/` | The payment gateway (Xendit) calling back | Xendit verification token |
| `/api/` | Two legacy aliases for older farmer apps | none |

All three roles use the same token format, but each prefix accepts only its
own role. A buyer token sent to `/api/movers/…` gets `401`. Only
**verified** accounts can sign in or use a token.

**`/api/logistics/` is deprecated.** It serves exactly the same views as
`/api/movers/`, with the same tokens and the same throttle counters, so
existing clients keep working. Every response under it carries two extra
headers:

```
Deprecation: true
Link: </api/movers/login/>; rel="successor-version"
```

The `Link` points to the same path under `/api/movers/`. Move clients to
`/api/movers/`; the alias will be removed later. JSON keys did not change with
the rename (`company_id`, `business_name`, `delivery_company_id`), and Mover
responses now also include `mover_name`.

All request and response bodies are JSON (`Content-Type: application/json`)
unless an entry says otherwise. Dates are `YYYY-MM-DD` and timestamps are ISO
8601 with an offset: serializer fields are in Philippine time (`+08:00`);
values a view passes straight from the database may end in `Z` (UTC). Parse the offset; don't slice
the date out of a timestamp. Days (Pickup Dates, "today") are Philippine
days. **Decimals come in two forms:** fields produced by a DRF
serializer are strings (`"12.50"`), and values the view builds by hand are
numbers (`12.5`). Each entry says which; parse both defensively.

### Authentication and tokens

1. `POST {prefix}login/` with `{"username", "password"}` returns
   `{"access", "refresh"}` (role-specific extras are listed per API).
2. Send `Authorization: Bearer <access>` on every protected call.
3. Access tokens last **15 minutes**. Refresh tokens last **7 days** and
   **rotate**: `POST {prefix}token/refresh/` with `{"refresh"}` returns a new
   pair, and the old refresh token stops working. Store the new one every
   time. (Retired refresh tokens are kept in the server's own revocation
   table, `FARMER_REVOKED_REFRESH_TOKENS`, for every role; simplejwt's
   blacklist app is not installed.)
4. `POST {prefix}logout/` with `{"refresh"}` revokes the refresh token.
5. Changing the password invalidates **every** access and refresh token
   issued before the change (tokens carry a `password_version` claim). The
   password-change endpoints return a fresh `access`/`refresh` pair for the
   device that made the change; every other device must sign in again.

401 bodies you may see:

- no header: `{"detail": "Authentication credentials were not provided."}`
- bad, expired or wrong-type JWT: `{"detail": "Given token not valid for any token type", "code": "token_not_valid", "messages": [...]}`
- valid JWT for an inactive account, another role, or an old password: `{"detail": "Token is not for an active account of this role."}`

Endpoints marked **Auth: None** take no token and ignore one if sent.
Staff-only endpoints use the Django session of a signed-in staff user and are
not for app clients.

### Errors

| Status | Meaning | Body |
|---|---|---|
| `400` | Validation failed | `{"field": ["message", …], …}`, or `{"non_field_errors": [...]}`, or `{"detail": "..."}` |
| `401` | Missing, expired or wrong-role token, or bad credentials | `{"detail": "..."}` |
| `403` | Authenticated but not allowed (for example, messaging blocked) | `{"detail": "..."}`. `{"code": "ratings_pending", ...}` when a New Commitment waits for Ratings Due (see [Ratings Due](#ratings-due-rate-or-skip-first)) |
| `404` | Not found, **or not yours**. The API does not reveal other users' records. | `{"detail": "..."}` |
| `409` | Conflict with the current state (already used, wrong status, active trip…) | `{"detail": "..."}`, sometimes with a `code`, or `{"field": ["message"]}` |
| `429` | Rate limited | `{"detail": "Request was throttled. Expected available in N seconds."}` plus a `Retry-After` header |
| `502` | The payment gateway refused or failed a request (`v3/orders/{id}/pay/` only); try again | `{"detail": "..."}` |
| `503` | A dependency is not configured or not reachable (usually R2 file storage, road distance for Delivery Fees, or payments) | `{"detail": "..."}` |

Nested objects report nested errors, for example
`{"vehicle": {"body_type": ["Select a valid body type."]}}`.

**Codes beside words the app matches** (mobile-app-asks ticket 04, add-only).
These answers carry a stable `code` beside their unchanged message and
status, so an app can stop finding words in the text. Read `code`; keep
showing the message. `code` is always a string at the top level of the body
(or of a batch item), beside `detail` or beside the field's list, never
inside the list, so a field named `code` (a list of messages) is not one.

| `code` | Status | Words it sits beside | Where |
|---|---|---|---|
| `verification_required` | 403 | `Account verification is required before login.` | `POST /api/farmers/login/` |
| `wrong_role_login` | 403 | `This account cannot use farmer login.` | `POST /api/farmers/login/` |
| `cannot_log_in_here` | 403 | `This account cannot log in here.` (not verified, or another role: one code, as one message) | `POST /api/businesses/login/`, `POST /api/movers/login/` |
| `map_pin_missing` | 400 | `This Farm has no map pin yet, …` or `Your Business address has no map pin yet, …` | [Delivery Fee errors](#orders-v3): `v3/listings/{id}/quote/`, `v3/orders/`, `v3/orders/batch/` |
| `map_pin_invalid` | 400 | `Delivery Fee cannot be worked out: The address map pin is not valid.` (reserved: a pin that doesn't read as a point is answered as `map_pin_missing` first) | the same |
| `no_road_route` | 400 | `Delivery Fee cannot be worked out: No road route was found between these places.` | the same |
| `road_distance_unavailable` | 503 | `Delivery Fee cannot be worked out: Road distance is unavailable right now.` or `… Road distance is not configured.` (try again later) | the same |
| `request_key_reused` | 409 | `This request key was already used for a different order.` (make a new `idempotency_key`) | `POST v3/orders/`, each item of `v3/orders/batch/`, `POST v2/orders/` |

Other codes: the Buyer's `payment_overdue`, `unpaid_block` (409) and
`ratings_pending` (403) on proposals; `repeat_order_confirmation_required`
on `v2/orders/`; the Trip refusals' codes under
[`POST /api/movers/v3/trips/`](#post-apimoversv3trips).

### Rate limits

Public endpoints that take credentials or create accounts are rate-limited per
client IP and, where a username or phone is in the body, per account. Defaults
(per hour, configurable with `THROTTLE_*` environment variables):

| Scope | Default | Applies to |
|---|---|---|
| `login_ip` / `login_account` | 100 / 10 | `login/`. `login_account` (keyed on `username`) also counts the other routes that take a username and password in the body: Buyer and Mover `code-requests/` and `v2/reapply/`, and the Farmer document-request routes (V1 and V2) |
| `code_ip` / `code_account` | 60 / 10 | `code_ip`: `verify-code/`, `recover/`, `code-requests/` and the Farmer V1 document-request routes. `code_account` (keyed on `phone_number`, then `username`): `verify-code/` (every role), Farmer `recover/` and Farmer `code-requests/` |
| `refresh_ip` | 600 | `token/refresh/` |
| `register_ip` | 20 | V1 `register/` |
| `buyer_register_v2` / `movers_register_v2`, `buyer_upload_v2` / `movers_upload_v2` | 20 / 60 | V2 registration, reapply and upload slots |
| `farmer_register_v2` / `farmer_upload` | 20 / 60 | Farmer `v2/register/`; Farmer `v2/register/upload-urls/` and the V2 document-request routes (per IP, fixed in code) |
| `farmer_sensitive_change` / `farmer_photo` | 10 / 120 per user | Farmer `v2/me/password/` and `v2/me/phone/`; Farmer photo routes (`v2/uploads/`, `v2/farms/`, farm and crop photos, stage photos) |
| `map_lookup_ip` | 300 | web map lookup |
| `arrival_photo` | 120 per user (`THROTTLE_ARRIVAL_PHOTO`) | v3 `photo-slot/` and `arrived/` for Movers and Farmers (one shared counter per Account) |
| `road_matrix` | 60 per user | Mover `v3/road-matrix/` (`THROTTLE_ROAD_MATRIX`) |
| `payment_webhook_ip` | 600 **per minute** | `POST /api/payments/xendit/webhook/` (`THROTTLE_PAYMENT_WEBHOOK_IP`) |
| `sms_inbound_ip` | 600 **per minute** | `POST /api/sms/inbound/` (`THROTTLE_SMS_INBOUND_IP`) |

On `429`, show "too many attempts, try again later" and do not retry
automatically.

### Compressed answers (gzip)

Since performance ticket 08 (2026-12-24), a JSON answer under `/api/` is
gzipped when the request sends `Accept-Encoding: gzip` (with a `q` above 0)
and the answer is at least 1 KB (1024 bytes), is not streamed and is not
already encoded. It then has `Content-Encoding: gzip`, and the body after
decompression is byte for byte the uncompressed one. Every JSON answer of
1 KB or more under `/api/` carries `Vary: Accept-Encoding`, compressed or
not. A request without the header gets the plain answer, as before.
Requests that carry the Django session cookie (the Staff routes under
`/api/`) are never compressed, and neither are HTML pages. A compressed
answer is kept only when it is smaller; an `ETag` becomes a weak one
(`W/"…"`). Code: `shared/middleware.py` (`ApiGZipMiddleware`).

- OkHttp, Dart's `HttpClient` and `fetch` send the header and decompress on
  their own. An app that sets `Accept-Encoding` by hand must decompress the
  body itself.
- The server can turn it off with `API_GZIP=off`.

### Pagination (opt-in)

List endpoints marked **Paginated** return a plain JSON array by default. Add
`?limit=N` (1–100) and optionally `?offset=M` (default 0) to get:

```json
{"count": 57, "limit": 20, "offset": 0,
 "next": "https://…?limit=20&offset=20", "previous": null,
 "results": [ … ]}
```

Bad values give `400` with `{"limit": "Must be a whole number from 1 to 100."}`
or `{"offset": "Must be a whole number of 0 or more."}`. New clients should
always send `limit` and follow `next`.

### Phone numbers

Numbers are stored as `+639XXXXXXXXX`. You may send `09XXXXXXXXX`,
`639XXXXXXXXX`, `+63 9XX XXX XXXX` and similar; the server converts them.
Lookups (verification, recovery) match any of these spellings.

**One phone number per Account.** Farmer, Buyer and Mover Manager
registration (V1 and V2) rejects a number that another **active** Account
already holds, in any of these spellings:
`400 {"<phone field>": ["This phone number is already used by another account."]}`.
The field is `phonenumber` for farmer registration and `phone_number` for the
others. Numbers held only by deleted Accounts can be reused.

### Map pins: registering without one, adding it later (capstone ticket 48)

An address's map pin is its `gps_coordinates`, `"lat,lng"`. Where a
registration asks for a pin, the app may leave it out **only by saying so**,
for someone whose map won't load or who can't use it:

| Where | The pin field | Say "no pin" with |
|---|---|---|
| Farmer `register/` and `v2/register/` (flat fields) | `personal_gps_coordinates`, `farm_gps_coordinates` | `personal_no_pin: true`, `farm_no_pin: true` |
| Buyer and Mover `register/` and `v2/register/`, the Farmer web `address-check/` (address objects) | `gps_coordinates` inside the address | `no_pin: true` inside the same address |

- With `no_pin: true` the pin field must be left out, `null` or blank; both
  together are `400` "Send a map pin or no_pin, not both." (for a Buyer or
  Mover address object, under its `non_field_errors`; for Farmer
  registration and the Farmer web `address-check/`, under
  `personal_address` / `farm_address`).
- The province, town or city and barangay (and the postal code) are still
  checked against Region III exactly as with a pin. Only the pin is skipped.
- Without `no_pin`, a missing pin is refused as before (except Farmer V1 `register/`, which fills it from the region text, and V1 `POST farms/`, which takes an address without a pin; that text never counts as a pin) ('You have not
  clicked "Confirm pin" yet. …'). `no_pin` is `false` when left out.
- The address is stored with `gps_coordinates: ""`. Adding a Farm later
  (`v2/farms/`) still needs a pin.

**What waits for a pin.** Only what needs a distance; everything else works:

| Without a pin | Refused with |
|---|---|
| A Farm can't be listed: `POST listings/` with `is_active: true`, `PATCH listings/{id}/` turning `is_active` on, and SMS `LIST` (refused before any Confirmation Code). A hidden Listing may be created. | `400 {"farm_id" / "crop_id" / "is_active": ["Add a map pin to this Farm before listing it."]}`; by text `FTH: <Farm> has no map pin yet, so it can't be listed. Add the pin in the app, or call Farm to Home and Staff will add it.` |
| A Business gets no Delivery quote: `v3/listings/{id}/quote/`, `v3/orders/` and `v3/orders/batch/` with `delivery_choice: "delivery"`. **Buyer Pickup works.** | `400 {"detail": "Your Business address has no map pin yet, so no Delivery Fee can be worked out. Add it with \"Add map pin\" in the app, or choose Buyer Pickup."}` (a proposal: under `delivery_choice`) |
| The same for a Listing whose Farm has no pin | `400 {"detail": "This Farm has no map pin yet, so no Delivery Fee can be worked out. Choose Buyer Pickup, or ask the Farmer to add the pin."}` |
| A Mover can't filter Open Deliveries by the straight-line distance from its company address (`max_km_to_pickup`, `max_km_from_dropoff`). Open Deliveries are still listed, and every other filter and sort works. | `400 {"<filter>": ["Your company address has no map pin yet, so the distance from it can't be worked out. Add it with \"Add map pin\" in the app; Open Deliveries still show without this filter."]}` |

Nothing guesses a point or a straight line for an address without a pin.
Every Delivery an Order makes already has both pins (its fee needed them), so
routing, the Suggested Stop Order and Ready Loads are not affected;
Consolidation Groups and Shared pickup use the town and province.

**Adding it later** (the "Add map pin" screen): see `map-pins/` below. Staff
may also add it from the dashboard (audited, with a reason).

**Reminder.** When an Account becomes Verified while one of its Farms, its
Business or its company address still has no pin, it gets one
`map_pin.missing` notification (see Notifications), never more than one.

#### GET {role}/map-pins/
`/api/farmers/map-pins/`, `/api/businesses/map-pins/`, `/api/movers/map-pins/`.
- **Auth:** the role's JWT (Bearer)
- **Response:** `200`
  ```json
  {"addresses": [{"kind": "home", "address_id": 11, "label": "Your home address", "farm_id": null,
                  "place": "Barangay I, Baler, Aurora", "has_pin": false, "needed": false},
                 {"kind": "farm", "address_id": 12, "label": "Hilltop", "farm_id": 3,
                  "place": "Barangay I, Baler, Aurora", "has_pin": false, "needed": true}],
   "needed": [{"kind": "farm", "address_id": 12, "label": "Hilltop", "farm_id": 3,
               "needed_for": "listing this Farm"}]}
  ```
  `kind` is `home`, `farm`, `business` or `company`. `needed` lists the
  addresses a distance waits for (each Farm, the Business, the company);
  show the "Add your map pin" banner while it is not empty. A home address
  is never needed, but may be pinned.

#### POST {role}/map-pins/
- **Auth:** the role's JWT (Bearer)
- **Request:** `{"address_id": 12, "gps_coordinates": "15.75999, 121.56087"}`
  for one of the Account's addresses that has **no** pin.
- **Response:** `200`, the same body as GET. The pin is stored as
  `"15.7599900, 121.5608700"`, and the holds above lift at once.
- **Errors:** `404` an address that is not the Account's; `400
  {"gps_coordinates": ["<message>"]}`: "This address already has a map pin."
  (changing a pin is not done here; a Farm's address is edited with `PATCH
  farms/{id}/`), "Give the pin as latitude, longitude, like 15.75999,
  121.56087.", "The pin is outside Region III.", "The pin's barangay cannot
  be determined reliably. Choose another pin.", or "The pin is in
  <barangay>, <town>, <province>, but this address is in <…>. Put the pin
  at the address, or ask Farm to Home to correct the address." Before those,
  the input itself is checked: `400 {"address_id": [...]}` (missing, not a
  whole number, or below 1) and `400 {"gps_coordinates": [...]}` (missing,
  blank, or over 255 characters), with DRF's messages.

### Verification Codes

Codes are 8 characters from `A–Z` (without I and O) and `2–9`. Every
`verify-code/` endpoint and farmer `recover/` ignore case, spaces and dashes,
so `k7p2-qw9m` matches `K7P2QW9M`. Codes from before the review workflow
(stored in plain text, with no code request) still need an exact match.
Wrong codes count towards the `code_*` throttles.

### File uploads (Cloudflare R2)

Files never pass through the API server. Every V2 upload has three steps:

1. **Request a slot** from the endpoint for that feature. The response holds
   `upload_url`, `upload_headers`, `upload_token`, `expires_in` (600 s) and
   `max_bytes`.
2. **`PUT` the file** to `upload_url` with exactly the `upload_headers`
   (the `Content-Type` must match the slot). Some slots also fix the byte
   size.
3. **Submit the `upload_token`** (valid 1 hour) to the feature's endpoint.
   The server checks the object's size, type and magic bytes, then copies it
   to permanent storage. Each token works once.

| Kind | Types | Max size |
|---|---|---|
| Documents | `image/jpeg`, `image/png`, `application/pdf` | 10 MB |
| Images (photos, message images, arrival photos) | `image/jpeg`, `image/png`, `image/webp` | 5 MB |

Stored files are only ever returned as short-lived (5 minute) presigned URLs.
If R2 is not configured on the server, upload endpoints return `503`.

### Enumerated values

Some fields take values from the `ENUMERATED_VALUES` table (roles, body types,
document types, crop types). Entries say whether a field takes the **value
name** (for example `"Other"`) or its **ordering number** (for example `1`).

---

## Farmer API (`/api/farmers/`)

Everything below is derived from `farmers/api_urls.py`, the views in `farmers/views.py`, `views_v2.py`, `profile_v2.py`, `photos_v2.py`, `marketplace.py`, `listings.py` (the Listing module), `orders_v3.py`, `analytics.py`, `mock_buyers.py`, `shared/payout_numbers.py`, their serializers and `farmers/r2.py`.

**Farmer-specific notes** (the general [Conventions](#conventions) also apply)

- **Farmer JWT (Bearer):** `Authorization: Bearer <access>`. The token must belong to a user whose role is Farmer, who is verified (`is_verified = 1`), not deleted, and whose password has not changed since the token was issued (tokens carry a `password_version` claim). Otherwise the response is `401`. A missing header also gives `401` `{"detail": "Authentication credentials were not provided."}`.
- **Staff session:** Django session cookie of an active staff user (`is_staff`). Superusers pass every staff check; other staff need the named permission (through a group or granted directly). Staff with no group and no permission pass none (deny by default). Unsafe methods (POST) need a CSRF token (DRF `SessionAuthentication`). Failing auth or permission gives `403` (not 401).
- **Errors:** validation errors are `400` with DRF's shape `{"field": ["message"]}` (or `{"non_field_errors": [...]}`). Other errors are `{"detail": "..."}`.
- **Throttling:** `429` `{"detail": "Request was throttled. Expected available in N seconds."}`. Configurable scopes (env var, default): `login_ip` (`THROTTLE_LOGIN_IP`, 100/hour), `login_account` (`THROTTLE_LOGIN_ACCOUNT`, 10/hour, keyed on `username` in the body), `code_ip` (60/hour), `code_account` (10/hour, keyed on `phone_number`, then `username`), `refresh_ip` (600/hour), `register_ip` (20/hour). Hard-coded scopes: `farmer_upload` 60/hour per IP, `farmer_register_v2` 20/hour per IP, `farmer_sensitive_change` 10/hour per user, `farmer_photo` 120/hour per user.
- **Opt-in pagination:** list endpoints marked "paginated" return a plain JSON array by default. With `?limit=N` (1–100) and optional `?offset=M` (≥ 0) they return `{"count", "limit", "offset", "next", "previous", "results"}`. Bad values give `400` `{"limit": "Must be a whole number from 1 to 100."}` / `{"offset": "Must be a whole number of 0 or more."}`.
- **Decimals:** fields produced by a DRF `DecimalField` are JSON **strings** (`"12.50"`); values the view builds by hand from model fields are JSON **numbers** (`12.5`). Each endpoint says which.
- **Dates:** dates are `YYYY-MM-DD`; datetimes are ISO 8601.
- **R2 storage unconfigured:** when any of `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`, `R2_ENDPOINT_URL` is missing, upload endpoints return `503`. Read endpoints then return `photo_url`/`image_url` as `null` instead of failing.

**V2 presigned upload flow (R2)**

1. Ask for a slot (`v2/register/upload-urls/`, `v2/document-requests/{id}/upload-url/` or `v2/uploads/`). You get `upload_url`, `upload_headers`, `upload_token`, `expires_in`, `max_bytes`.
2. `PUT` the raw file bytes to `upload_url` within `expires_in` (600 s), sending exactly the `upload_headers` (`Content-Type`). Do not send the bearer token to R2.
3. Send `upload_token` to the submit endpoint within 1 hour of issue. The server checks the object exists, that its size and `Content-Type` match what the slot was requested for, and that the file's first bytes match the type (JPEG/PNG/PDF/WebP signature). It then copies it to a permanent key and deletes the pending object.

| Slot kind | Allowed `content_type` | Max size |
|---|---|---|
| Documents (registration, document requests) | `image/jpeg`, `image/png`, `application/pdf` (`Profile_Photo` must be JPEG or PNG) | 10 MB (10 485 760 bytes) |
| Photos (farm, crop, stage) | `image/jpeg`, `image/png`, `image/webp` | 5 MB (5 242 880 bytes) |

Slot errors (`400`): `"Only JPG, PNG or PDF files are allowed."`, `"The profile photo must be a JPG or PNG image."`, `"Only JPG, PNG or WebP images are allowed."`, `"Provide the file size in bytes."` (size must be a JSON integer > 0), `"Files must be 10 MB or smaller."` / `"... 5 MB or smaller."`.
Submit errors (`400`): `"Upload token is invalid or expired."`, `"A document was not uploaded. Upload it again."`, `"Uploaded file size does not match."`, `"Uploaded file type does not match."`, `"An uploaded file does not match its file type."`, `"Document storage is unavailable. Try again."`.

---

### Farmer account and tokens

#### POST /api/farmers/login/
Exchanges a username and password for a JWT pair.
- **Auth:** None
- **Throttle:** `login_ip` + `login_account`
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| username | string | yes | max 150 |
| password | string | yes | |

- **Response:** `200`
```json
{"access": "<jwt>", "refresh": "<jwt>"}
```
Access token lifetime 15 minutes, refresh token 7 days. Claims include `user_id` and `password_version`.
- **Errors:** `400` validation; `401` `"Invalid username or password."`; `403` `{"detail": "Account verification is required before login.", "code": "verification_required"}` (checked before role); `403` `{"detail": "This account cannot use farmer login.", "code": "wrong_role_login"}`; `429`. The `code`s are new with mobile-app-asks ticket 04; the words are unchanged.

#### POST /api/farmers/token/refresh/
Exchanges a refresh token for a new access token and a new (rotated) refresh token.
- **Auth:** None (the refresh token is the credential)
- **Throttle:** `refresh_ip`
- **Request (JSON):** `refresh` (string, required).
- **Response:** `200` `{"access": "<jwt>", "refresh": "<jwt>"}`. Rotation is on: the submitted refresh token is revoked; store the new one.
- **Errors:** `400` `{"refresh": ["This field is required."]}`; `401` `{"detail": "Token is invalid.", "code": "token_not_valid"}` (malformed, expired or revoked) or `"Token is not for an active farmer account."` (user no longer an active verified farmer, or password changed since issue); `429`.

#### POST /api/farmers/logout/
Revokes the given refresh token.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON):** `refresh` (string, required) — must belong to the same farmer as the access token.
- **Response:** `204` no body. The access token itself stays valid until it expires (max 15 min); the client should discard it.
- **Errors:** `400` `"A valid refresh token is required."`; `401`; `403` `"Refresh token does not belong to the authenticated farmer."`.

#### GET /api/farmers/me/
Returns the signed-in farmer's profile and first active farm.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200`
```json
{
  "user_id": 12, "username": "juan", "first_name": "Juan", "middle_name": null,
  "last_name": "Cruz", "phone_number": "+639171234567", "is_verified": 1,
  "preferred_area_unit": "hectare",
  "farm": {
    "farm_id": 3, "farm_size_hectares": 1.5,
    "address": {"street_address": "12 Rizal St", "barangay": "...", "municipality_city": "...",
                "province": "...", "postal_code": "2000", "country": "Philippines",
                "gps_coordinates": "15.1,120.6"}
  }
}
```
`phone_number` is the farmer's first phone (or `null`). `farm` is the lowest-ID non-deleted farm or `null`; its `address` may be `null`. `farm_size_hectares` here is a number. `preferred_area_unit` is `hectare`, `square_meter` or `square_yard` or `null` (set at V2 registration; `null` for accounts created another way).
- **Errors:** `401`.

#### PATCH /api/farmers/me/
Partially updates the profile; optionally changes the password.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON, all optional):**

| field | type | required | rules |
|---|---|---|---|
| username | string | no | max 150; must not be used by another user ("This username is already in use."). No character rules here (unlike registration). |
| first_name | string | no | max 255, not blank |
| middle_name | string/null | no | max 255, blank or null allowed |
| last_name | string | no | max 255, not blank |
| new_password | string | no | Django password validators. **No current password is required here**; prefer `POST v2/me/password/`. |

Read-only fields (`user_id`, `phone_number`, `is_verified`, `preferred_area_unit`, `farm`) are ignored.
- **Response:** `200` the same shape as `GET me/`. If `new_password` was set, the body also contains `"access"` and `"refresh"`: all earlier tokens (including the one used for this request) stop working, so replace them.
- **Errors:** `400` validation; `401`.

#### POST /api/farmers/v2/me/password/
Changes the password after checking the current one; signs out other devices.
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `farmer_sensitive_change` (10/hour per user)
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| current_password | string | yes | max 128; must match ("The current password is incorrect.") |
| new_password | string | yes | max 128; Django password validators |

- **Response:** `200`
```json
{"detail": "Password updated. Other devices are signed out.", "access": "<jwt>", "refresh": "<jwt>"}
```
All earlier tokens stop working; use the returned pair.
- **Errors:** `400` validation; `401`; `429`.

#### POST /api/farmers/v2/me/phone/
Changes the phone number and sends the account back through staff verification.
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `farmer_sensitive_change` (10/hour per user)
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| current_password | string | yes | max 128; must match |
| phone_number | string | yes | max 25; regex `^\+?[0-9\s().-]{7,25}$`; PH mobiles normalised to `+639XXXXXXXXX`; must differ from the current number ("This is already your phone number."); must not belong to another user ("This phone number is already in use.") |

- **Response:** `200`
```json
{"detail": "Phone number updated. Staff must verify it again before you can sign in.", "reverification_required": true}
```
Side effects: the account becomes unverified, any outstanding code is cleared, and a verification code request is opened (if none is open). From now on every token returns `401` and login returns `403` until staff verify the account again (see `verify-code/`).
- **Errors:** `400` validation; `401`; `429`.

---

### Registration and verification

#### POST /api/farmers/register/
V1 registration with four document URLs (no file upload). Creates an unverified farmer, phone, residence and farm addresses, farm, documents and a verification code request.
- **Auth:** None
- **Throttle:** `register_ip`
- **Request (JSON object; anything else is treated as `{}`):**

| field | type | required | rules |
|---|---|---|---|
| phonenumber | string | yes | regex `^\+?[0-9\s().-]{7,25}$`, max 25; normalised to `+639…`; must not be held by another active Account ("This phone number is already used by another account.") |
| username | string | yes | regex `^[A-Za-z0-9_.-]+$`, max 150 |
| password | string | yes | no strength validation in V1 |
| role | string | yes in effect | must equal `"Farmer"` (`{"role": ["Must be Farmer."]}`) |
| firstname, lastname | string | yes | max 255 |
| region, province, municipality, baranggay | string | yes | max 255 each (note spelling `baranggay`) |
| house_number, street | string | no | max 255 each; may be missing, blank or spaces (capstone ticket 46) |
| postal_code, farm_postal_code | string | yes | regex `^[A-Za-z0-9][A-Za-z0-9 -]{2,19}$`, max 20 |
| farm_size | decimal | yes | ≥ 0, max 10 digits, 2 decimals; hectares |
| farm_region, farm_province, farm_municipality, farm_barangay | string | yes | max 255 each |
| farm_house_number, farm_street | string | no | max 255 each; may be missing, blank or spaces (capstone ticket 46) |
| documents | list of strings (or a single string) | yes* | at least 4 non-blank http/https URLs; only the first 4 are stored |
| document_1 … document_4 | string | * | used instead of `documents` when `documents` is absent |
| document_types (alias `document_type`) | list or string | no | each one of `Utility Bills`, `Valid_ID`, `Owner_Address`, `Farm_Ownership`; missing positions default to that order |
| middle_name (aliases `midle_name`, `middlename`) | string | no | |
| language / preferred_language, payment_method / preferred_payment_method, onboarding_status | string | no | numeric string used as an enum ID; otherwise matched by name (case-insensitive); unknown → `null`. `onboarding_status` defaults to `Profile_Created` |
| country, farm_country | string | no | default `Philippines` |
| personal_gps_coordinates, farm_gps_coordinates | string | no | max 255. When absent, GPS is filled from `farm_region` / `region` (legacy behaviour), unless `personal_no_pin` / `farm_no_pin` says there is none (then `""`, capstone ticket 48) |
| personal_no_pin, farm_no_pin | boolean | no | `true`: registered without a map pin (see "Map pins") |
| municipality_city, barangay | string | no | aliases; never used in practice because `municipality`/`baranggay` are required |

- **Response:** `201`
```json
{
  "message": "Registration successful.", "user_id": 12, "username": "juan", "phone_id": 9,
  "farm_id": 3, "code_request_id": 41, "language_order_id": 1, "role_order_id": 2,
  "onboarding_status_order_id": 1, "payment_method_order_id": null,
  "document_type_order_ids": [1, 2, 3, 4], "document_count": 4
}
```
The account cannot log in until staff issue and mail a code and the farmer submits it to `verify-code/`.
- **Errors:** `400` validation (`documents`: "Provide at least four document URLs.", "Document N must be a valid HTTP or HTTPS URL."; `document_types`: "Select a supported document type."; `phonenumber`: "This phone number is already used by another account."); `429`. A duplicate username is **not** pre-validated in V1; the database unique constraint then fails, which most likely surfaces as `500` (not tested).

#### POST /api/farmers/v2/register/upload-urls/
Step 1 of V2 registration: returns one presigned upload slot per registration document.
- **Auth:** None
- **Throttle:** `farmer_upload` (60/hour per IP)
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| files | list | yes | non-empty; each `doc_type` at most once ("Send each document type only once.") |
| files[].doc_type | string | yes | `Utility Bills`, `Valid_ID`, `Owner_Address`, `Farm_Ownership`, `Profile_Photo` |
| files[].content_type | string | yes | document types table above |
| files[].size | integer | yes | ≥ 1, ≤ 10 MB |

- **Response:** `200`
```json
{"uploads": [{"doc_type": "Valid_ID", "upload_url": "https://...", "upload_headers": {"Content-Type": "image/jpeg"},
              "upload_token": "<signed>", "expires_in": 600, "max_bytes": 10485760}]}
```
Then PUT each file (step 2) and pass all five tokens to `v2/register/`.
- **Errors:** `400` validation or `{"detail": "<slot error>"}`; `503` `{"detail": "Document storage is not available: Missing environment variables: ..."}`; `429`.

#### POST /api/farmers/v2/register/
Step 3 of V2 registration: creates the farmer from form fields plus five uploaded documents.
- **Auth:** None
- **Throttle:** `farmer_register_v2` (20/hour per IP)
- **Request (JSON):** the V1 fields above, with these differences:

| field | type | required | rules |
|---|---|---|---|
| uploads | list of strings | yes | exactly one valid `upload_token` for each of the five doc types (incl. `Profile_Photo`): "Upload one file for each of the five document types." |
| username | string | yes | V1 regex; must be unused ("This username is already taken.", case-sensitive check) |
| password | string | yes | max 128; Django password validators |
| password_confirm | string | no | if sent, must equal `password` ("The passwords do not match.") |
| house_number, farm_house_number | string | no | max 30; may be missing, blank or spaces (capstone ticket 46) |
| street, farm_street | string | no | max 220; may be missing, blank or spaces (capstone ticket 46) |
| farm_size | decimal | yes | ≥ 0, max 14 digits, 2 decimals, in `farm_size_unit`; converted to hectares and must be 0.1–1000 ha |
| farm_size_unit | string | no | `hectare` (default), `square_meter`, `square_yard`; saved as the farmer's `preferred_area_unit` |
| role, documents, document_1..4, document_types | — | no | accepted but ignored in V2 |
| personal_gps_coordinates, farm_gps_coordinates | string | yes, unless skipped | `"lat,lng"` of the confirmed map pin; V1's fallback to the region does not apply |
| personal_no_pin, farm_no_pin | boolean | no | `true` registers that address without a map pin (capstone ticket 48, see "Map pins"); the province, town and barangay are still checked |

Both addresses are checked against the Region III catalogue (Delimitation 1; capstone ticket 22), as in `v2/farms/` and Buyer and Mover V2 registration: country Philippines, a province, city or municipality and barangay from the catalogue, a pin inside Region III that resolves to that same barangay, and the city's postal code (or any 4 digits where the city has none or several). The residence is `province`, `municipality`, `baranggay`, `house_number` + `street`, `postal_code`, `country`, `personal_gps_coordinates`; the Farm is the `farm_` fields. The house number and street are optional (capstone ticket 46): the stored `street_address` is the two joined with a space, just one of them, or `""` when both are left out (never `null`); the barangay, town, province, postal code and confirmed pin are still required. Both are checked before the uploads are read, and both errors are returned together. A neighbouring area the catalogue does not cover cannot register here; Staff-assisted registration (capstone ticket 19) will be the way in.
- **Response:** `201`, same shape as V1 `register/` with `document_count: 5`.
- **Errors:** `400` validation; `400` `{"personal_address": ["<message>"], "farm_address": ["<message>"]}` (either or both) when an address fails the Region III check, with the same messages as `v2/farms/`: "Select a valid Region III province, city or municipality, and barangay.", "The pin is outside Region III.", "The pin does not match the selected province, city, and barangay.", "The postal code for Baler is 3200.", "Enter the 4-digit postal code.", or 'You have not clicked "Confirm pin" yet. …' when a pin is missing; `400` `{"uploads": ["<submit error>"]}` when a file is missing or does not match; `400` `{"username": ["This username is already taken."]}` on a race; `503` storage unavailable; `429`.

#### POST /api/farmers/verify-code/
Submits the mailed verification code; on success the account becomes verified.
- **Auth:** None
- **Throttle:** `code_ip` + `code_account`
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| phone_number | string | yes | max 255; any common PH spelling (`09…`, `+639…`, `639…`) matches |
| verification_code | string | yes | max 32; case, spaces and dashes are ignored (see [Verification Codes](#verification-codes)) |

- **Response:** always `200` once the body is valid:
  - `{"valid": true}` — verified; the farmer can now log in. All the Account's phone numbers and email addresses are marked verified too.
  - `{"valid": false}` — no unverified account with that phone has a matching, unexpired (14-day) verification code whose request was marked mailed (a deleted Account never matches).
  - `{"valid": false, "detail": "Additional documents were requested. Submit them before verifying."}` — staff asked for more documents first.
- **Errors:** `400` validation; `429`.
- Note: this view does not check the account's role; it matches any unverified user with a verification-purpose code.

---

### Recovery and code requests

#### POST /api/farmers/code-requests/
Asks staff for a verification or recovery code. The response never reveals whether an account matched.
- **Auth:** None
- **Throttle:** `code_ip` + `code_account`
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| phone_number | string | yes | max 255 |
| first_name | string | yes | max 255, matched case-insensitively |
| last_name | string | yes | max 255, matched case-insensitively |
| purpose | string | yes | `verification` (account must be unverified) or `recovery` (account must be verified) |

- **Response:** `202` `{"detail": "If the account is eligible, the request will be reviewed."}`. If eligible: any already-issued or mailed code for that purpose is expired, and a new request (status `pending_review`) is created unless one is still open.
- **Errors:** `400` validation; `429`.

#### POST /api/farmers/recover/
Signs a verified farmer in with a mailed recovery code (for a forgotten password).
- **Auth:** None
- **Throttle:** `code_ip` + `code_account`
- **Request (JSON):** `phone_number` (string, max 255, required), `verification_code` (string, max 32, required; case, spaces and dashes are ignored).
- **Response:** `200` `{"access": "<jwt>", "refresh": "<jwt>"}`. The code is consumed. The client should then set a new password with `PATCH me/` (`new_password`), which does not need the old one.
- **Errors:** `400` validation; `400` `"The recovery code is invalid or expired."`; `429`.

---

### Document requests

Staff can ask an (often unverified) farmer for more documents. Unverified farmers cannot log in, so these endpoints authenticate with `username` + `password` in the body. They work for any non-deleted farmer account, verified or not.

#### POST /api/farmers/document-requests/
Lists the farmer's pending document requests.
- **Auth:** None (body credentials)
- **Throttle:** `code_ip` + `login_account`
- **Request (JSON):** `username`, `password` (strings, required).
- **Response:** `200`
```json
{"requests": [{"request_id": 5, "doc_type": 6, "doc_type_label": "National ID",
               "message": "Please upload a clearer ID.", "requested_at": "2026-12-01T08:00:00Z"}]}
```
Ordered oldest first. `doc_type` is the document-type enum ID.
- **Errors:** `401` `"Invalid username or password."` (also for non-farmer accounts); `429`.

#### POST /api/farmers/document-requests/{request_id}/submit/
V1: answers a pending request with a file URL.
- **Auth:** None (body credentials)
- **Throttle:** `code_ip` + `login_account`
- **Request (JSON):** `username`, `password`, `file_url` (must start with `http://` or `https://`).
- **Response:** `200` `{"request_id": 5, "status": "submitted"}`
- **Errors:** `400` `"Provide a valid HTTP or HTTPS file URL."`; `401`; `404` `"Request not found."` (not this farmer's); `409` `"This request is no longer pending."`; `429`.

#### POST /api/farmers/v2/document-requests/{request_id}/upload-url/
V2 step 1: presigned upload slot for answering one pending request.
- **Auth:** None (body credentials)
- **Throttle:** `farmer_upload` (60/hour per IP) + `login_account`
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| username, password | string | yes | farmer credentials |
| content_type | string | yes | `image/jpeg`, `image/png`, `application/pdf` |
| size | integer | yes | JSON integer > 0, ≤ 10 MB (a numeric string is rejected) |

- **Response:** `200` one slot: `{"doc_type": "request:5", "upload_url", "upload_headers", "upload_token", "expires_in": 600, "max_bytes": 10485760}`.
- **Errors:** `400` `{"detail": "<slot error>"}`; `401`; `404` (request not found, not this farmer's, or not pending); `503`; `429`.

#### POST /api/farmers/v2/document-requests/{request_id}/submit/
V2 step 3: submits the uploaded file for the request.
- **Auth:** None (body credentials)
- **Throttle:** `farmer_upload` + `login_account`
- **Request (JSON):** `username`, `password`, `upload_token` (from the slot for this same request).
- **Response:** `200` `{"request_id": 5, "status": "submitted"}`
- **Errors:** `400` `{"detail": "<submit error>"}` or `"Upload token is for a different request."`; `401`; `404` `"Request not found."`; `409` `"This request is no longer pending."`; `503`; `429`.

---

### Farms

Farm object (from `FarmSerializer`; `farm_size_hectares` is a **string**):
```json
{"farm_id": 3, "farm_name": "North field", "farm_size_hectares": "1.50",
 "address": {"street_address": "12 Rizal St", "barangay": "...", "municipality_city": "...",
             "province": "...", "postal_code": "2000", "country": "Philippines", "gps_coordinates": "15.1,120.6"},
 "photo_url": "https://...presigned (valid 5 min)... or null"}
```

#### GET /api/farmers/farms/
Lists the farmer's non-deleted farms (by `farm_id`).
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` array of farm objects. Paginated (opt-in).
- **Errors:** `400` bad pagination; `401`.

#### POST /api/farmers/farms/
Creates a farm (V1; no Region III address check).
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| farm_name | string/null | no | max 100; blank becomes `null` |
| farm_size_hectares | decimal | yes | ≥ 0, max 10 digits, 2 decimals |
| address | object | yes | |
| address.barangay, municipality_city, province | string | yes | max 255, not blank |
| address.street_address | string | no | max 255; blank allowed, stored as `""` when left out on create (capstone ticket 46) |
| address.postal_code | string | yes | max 20, not blank |
| address.country | string | no | max 255; default `Philippines` |
| address.gps_coordinates | string/null | no | max 255 |
| farm_id | — | must be absent | sending it gives `400` ("Farm IDs are assigned automatically. Clear the ID to add a farm." or, if it is one of yours, "This farmer already has a farm with this ID. Use Update farm.") |

- **Response:** `201` farm object.
- **Errors:** `400`; `401`.

#### PATCH /api/farmers/farms/{farm_id}/
Partially updates a farm. Any field from `POST farms/` may be sent; address sub-fields not sent keep their old values.

Changing the `address` (capstone ticket 30) moves every crop calendar of this Farm whose pickup address was the Farm's old address to the new one, in the same request, so Buyers order from where the Farm now is (for example once its map pin is added). A calendar with a pickup address of its own is left alone. The address keeps its row when nothing else uses it; when something does (an Order made before, which keeps where its produce was collected, or another Farm), the Farm gets a new row and the old one is not changed. The response is the same either way.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` farm object.
- **Errors:** `400`; `401`; `404` `"Active farm not found for this farmer."`.

#### POST /api/farmers/v2/farms/
Adds a farm with the same address rules and area units as the web registration.
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `farmer_photo` (120/hour per user)
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| farm_name | string | no | max 100 |
| house_number | string | no | max 30 |
| street | string | no | max 220 (capstone ticket 46) |
| barangay, municipality_city, province | string | yes | max 255; must exist in the Region III catalogue |
| postal_code | string | yes | max 20; must equal the catalogue code for the city, else exactly 4 digits |
| gps_coordinates | string | yes | max 255; `"lat,lng"` inside Region III, resolving to the same province, city and barangay |
| farm_size | decimal | yes | ≥ 0, max 14 digits, 2 decimals |
| farm_size_unit | string | no | `hectare` (default), `square_meter`, `square_yard`; result must be 0.1–1000 ha |

Country is always set to `Philippines`. `street_address` is stored as `"<house_number> <street>"`, just the one sent, or `""` when neither is.
- **Response:** `201` farm object.
- **Errors:** `400` validation, `{"farm_size": ["Farm size must be between 0.1 and 1000 hectares."]}`, `{"address": ["<message>"]}` (e.g. "The pin is outside Region III.", "The postal code for X is NNNN."); `401`; `429`.

---

### Crops and photos

#### GET /api/farmers/crop-types/
Lists the crop types a Farmer may list (for the listing form).
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` `[{"crop_type_id": 1, "crop_name": "Rice", "category": "grain", "proposal_status": "approved", "category_name": "Grain", "reference_price": null}]`, sorted by name. Not paginated. `category` is the key of the crop type's **Produce Category** and `category_name` its name: group the picker by `category` and label each group with `category_name`. Fruit, vegetable, grain and legume are seeded (paper Delimitation 3: fresh fruits and vegetables, grains and legumes), and nut ("Nuts": Cashew, Pili Nut) since capstone ticket 44; Staff may add more and rename them, so never hard-code the list (capstone ticket 25). A fresh database has the 128 Region III crop types (ticket 44), so expect a long list: offer search or grouping in the picker. A key never changes; a name may. A crop type with no Produce Category, or in one Staff retired, is left out: it cannot be listed. `reference_price` (capstone ticket 33) is the crop type's latest **Reference Price**, the same object as on [`listings/{id}/pricing/`](#get-apifarmerslistingslisting_idpricing), or `null` when Staff recorded none. `proposal_status` (capstone ticket 43) is `approved` for every ordinary crop type, or `waiting` for one **this** Farmer proposed that Staff have not decided yet: they may add a Crop of it ([`POST crops/`](#post-apifarmerscrops)), but not list it (mark it "Waiting for Staff" in the picker). Other Farmers' proposals, and this Farmer's rejected ones, are never in the list.
- **Errors:** `401`.

#### GET /api/farmers/crop-types/proposals/
The crop types this Farmer proposed (capstone ticket 43; GLOSSARY: Proposed Crop Type), newest first, whatever Staff decided. Not paginated.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200`
```json
[{"crop_type_id": 41, "crop_name": "Sweet Potato Tops", "proposed_name": "Kamote Tops",
  "category": "vegetable", "category_name": "Vegetable", "status": "approved",
  "rejection_reason": "", "matched_to": null,
  "proposed_at": "2026-12-20T01:15:00Z", "decided_at": "2026-12-20T06:02:11Z"}]
```
`status` is `waiting` (Staff have not decided; only this Farmer sees it, and it can't be listed), `approved` (an ordinary crop type now, which every Farmer and Buyer sees; `crop_name` is the name Staff approved, `proposed_name` what the Farmer typed), `rejected` (`rejection_reason` is Staff's reason; the Farmer's Crops keep it, but it can never be listed: offer to change their crop type with [`PATCH crops/{id}/`](#patch-apifarmerscropscrop_id)) or `matched` (Staff found it is an existing crop type, `matched_to` `{"crop_type_id", "crop_name"}`; the Farmer's Crops now use that one, and the proposed name finds it from then on). `decided_at` is `null` while waiting.
- **Errors:** `401`.

#### POST /api/farmers/crop-types/proposals/
Proposes a new crop type (capstone ticket 43). It waits for Staff, who approve it, reject it with a reason, or match it to an existing crop type; the Farmer is notified of the decision (`crop_type.approved`, `crop_type.rejected`, `crop_type.matched`). Proposing by SMS is not possible.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON):** `crop_name` (string, required; spaces inside are collapsed and outer ones dropped; 1–60 characters), `category` (string, required: the key of an active Produce Category, from `GET /api/businesses/v3/produce-categories/` or the categories in `GET crop-types/`).
- **Response:** `201` a proposal object as in `GET crop-types/proposals/`, `status` `waiting`.
- **Errors:**
  - `409` when the name already means a crop type this Farmer sees (case and outer spaces ignored): `{"detail": "Tomato is already a crop type: use it.", "crop_type": {"crop_type_id": 3, "crop_name": "Tomato", "category": "vegetable", "category_name": "Vegetable", "proposal_status": "approved"}}`. The same for a **Crop Alias** (`"Kamatis is another name for Tomato: use it."`, with Tomato), and for the Farmer's own waiting or rejected proposal of that name (`"You already proposed Kamote Tops."`, `proposal_status` `waiting` or `rejected`). Offer the returned crop type instead. Another Farmer's proposal is never returned.
  - `400` `{"detail": "You have 5 crop types waiting for Staff. Propose more once Staff decide on one."}` (at most 5 waiting per Farmer; decided ones don't count).
  - `400` `{"crop_name": ["This field may not be blank."]}` (blank or only spaces), `{"crop_name": ["Use at most 60 characters."]}` (61–255 characters after spaces are collapsed), `{"crop_name": ["Ensure this field has no more than 255 characters."]}`, `{"category": ["This field may not be blank."]}` / `["Ensure this field has no more than 40 characters."]` / `["This field is required."]`, `{"category": ["Choose one of the Produce Categories Farm to Home sells."]}` (unknown or retired); `401`.

#### GET /api/farmers/crop-types/{crop_type_id}/reference-price/
A crop type's latest **Reference Price** (capstone ticket 33), for the price screen before a Listing of it exists. Another Farmer's Proposed Crop Type, waiting or rejected, is `404`, and so is the Farmer's own proposal that Staff matched to an existing crop type (use `matched_to`); the Farmer's own waiting and rejected ones are answered (ticket 43).
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200`
```json
{"crop_type_id": 3, "crop_name": "Tomato",
 "reference_price": {"low": "40.00", "high": "55.00", "market": "Balintawak Market, Quezon City",
                     "observed_on": "2026-12-18", "source": "DA Bantay Presyo", "is_old": false}}
```
`reference_price` is the same object as on `listings/{id}/pricing/`, chosen the same way (not retired, the latest `observed_on`, then the latest recorded; `is_old` after 14 days), or `null` when there is none. Show it with its date and source, and say it is **a reference, not a set price**.
- **Errors:** `401`; `404` unknown crop type.

#### GET /api/farmers/crop-types/{crop_type_id}/calendar/
A crop type's **Regional Crop Calendar** (capstone ticket 08; another Farmer's Proposed Crop Type is `404`, and so is the Farmer's own matched one, ticket 43): the seasons Staff recorded for when it is usually planted, harvested and available in Central Luzon. Show it beside the Farmer's own crop calendar while they plan. It is informational only: always show `disclaimer` with it, never present it as a guarantee of yield.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200`
```json
{"crop_type_id": 3, "crop_name": "Tomato",
 "disclaimer": "Typical seasons in Central Luzon, for planning only: not a guarantee of yield.",
 "seasons": [{"season_id": 1, "area": "Pampanga",
              "planting": {"from_month": 10, "to_month": 11},
              "harvest": {"from_month": 1, "to_month": 4},
              "available": {"from_month": 1, "to_month": 5},
              "note": "Lowland, dry season", "source": "DA Region III",
              "summary": "Tomato is usually planted in Pampanga from October to November and harvested from January to April.",
              "availability": "Usually available from January to May (Pampanga)."}]}
```
Months are `1`–`12`; a range may run across the new year (`{"from_month": 11, "to_month": 2}` is November to February). `planting` is `null` when Staff did not record it; `available` is the harvest months when Staff did not record availability. `summary` and `availability` are ready-made English sentences (one month reads "in July"). `seasons` is `[]` when there are none, sorted by the first harvest month then area.
- **Errors:** `401`; `404` unknown crop type.

#### GET /api/farmers/crops/
Lists the farmer's crops on non-deleted farms (by `crop_id`).
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200`, paginated (opt-in). Decimals are **numbers**.
```json
[{"crop_id": 7, "farm_id": 3, "crop_type_id": 1, "crop_name": "Rice", "batch_number": "B-01",
  "available_stock_kg": 120.0, "price_per_kg": 45.5, "image_url": "https://... or null"}]
```
`image_url` is a 5-minute presigned R2 link when a photo was uploaded, otherwise the legacy stored URL, otherwise `null`.
- **Errors:** `400` bad pagination; `401`.

#### POST /api/farmers/crops/
Adds a Crop to one of the Farmer's Farms **without listing it** (capstone ticket 43), for example of a Proposed Crop Type still waiting for Staff. Its photos ([`v2/crops/{id}/photo/`](#put-apifarmersv2cropscrop_idphoto), stage photos) and its crop calendar ([`crops/{id}/calendar/`](#get-apifarmerscropscrop_idcalendar)) work as for any Crop; list it later with `POST listings/` mode A (`crop_id`) once its crop type may be listed.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON):** `farm_id` (integer, required: an active Farm of yours), `crop_type_id` (integer, required: one `GET crop-types/` lists for you, so approved or your own waiting proposal, in an active Produce Category), `batch_number` (string, optional, max 255, blank allowed). No stock or price: those come with the Listing.
- **Response:** `201` a crop object as in `GET crops/` (`available_stock_kg` and `price_per_kg` `null`).
- **Errors:** `400` `{"crop_type_id": ["Choose one of your crop types."]}` (unknown, another Farmer's proposal, your rejected one, or no active category), field validation; `401`; `404` Farm not found.

#### PATCH /api/farmers/crops/{crop_id}/
Changes the crop type of a Crop that has never been listed (capstone ticket 43), for example away from a Proposed Crop Type Staff rejected.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON):** `crop_type_id` (integer, required; the same choices as `POST crops/`).
- **Response:** `200` crop object.
- **Errors:** `400` `{"crop_type_id": ["A Crop that has been listed keeps its crop type."]}`, `{"crop_type_id": ["Choose one of your crop types."]}`; `401`; `404` Crop not found.

#### GET /api/farmers/crops/{crop_id}/calendar/
A Crop's own crop calendar (capstone ticket 43): its latest calendar, the one a new Listing of the Crop (`POST listings/` mode A) starts from. Same object as [`listings/{id}/calendar/`](#get-apifarmerslistingslisting_idcalendar) (every field `null` when it has none).
- **Auth:** Farmer JWT (Bearer)
- **Errors:** `401`; `404` Crop not found.

#### PATCH /api/farmers/crops/{crop_id}/calendar/
Updates the Crop's own calendar, creating it (pickup at the Farm's address) when it has none. Same fields, rules and errors as [`PATCH listings/{id}/calendar/`](#patch-apifarmerslistingslisting_idcalendar), including reporting `crop_stage` `harvesting` or `ready_for_delivery`. A calendar a Listing or an Order already uses is copied first and never changed from here, so **`calendar_id` may change**.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` calendar object.
- **Errors:** as `PATCH listings/{id}/calendar/`; `404` Crop not found.

#### PUT /api/farmers/v2/farms/{farm_id}/photo/
Sets (or replaces) the farm photo from an uploaded image (step 3 of the flow; slot purpose `farm_photo`).
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `farmer_photo`
- **Request (JSON):** `upload_token` (string, required) — from a `v2/uploads/` slot with purpose `farm_photo` issued to this farmer.
- **Response:** `200` `{"photo_url": "https://..."}`. The previous photo is no longer shown; it is a soft delete: its file is kept in storage and recorded as a past photo of this farm (soft deletes ticket 01).
- **Errors:** `400` `{"upload_token": ["<submit error>"]}` (wrong purpose or another farmer's token gives "Upload token is invalid or expired."); `401`; `404` `"Active farm not found for this farmer."`; `503` `"Photo storage is not available. Try again later."`; `429`.

#### DELETE /api/farmers/v2/farms/{farm_id}/photo/
Removes the farm photo. This is a soft delete: the farm has no photo any more, but the file is kept in storage and recorded as a past photo of this farm (soft deletes ticket 01).
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `farmer_photo`
- **Response:** `204` (also when there was no photo).
- **Errors:** `401`; `404`; `429`.

#### PUT /api/farmers/v2/crops/{crop_id}/photo/
Sets (or replaces) a crop's main photo (slot purpose `crop_photo`). Same request, response and errors as the farm photo; `404` is `"Active crop not found for this farmer."`. As for the farm photo, the previous one is kept in storage and recorded (a soft delete).
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `farmer_photo`

#### DELETE /api/farmers/v2/crops/{crop_id}/photo/
Removes the crop's uploaded photo. `204`; `401`; `404`; `429`. A soft delete: the file is kept in storage and recorded as a past photo of this crop.
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `farmer_photo`

#### GET /api/farmers/v2/crops/{crop_id}/stage-photos/
Lists the crop's growth-stage photos, ordered by `taken_on` then `photo_id`. Photos the Farmer deleted are not listed.
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `farmer_photo`
- **Query:** `stage` (optional filter; an unknown value just returns `[]`).
- **Response:** `200`, not paginated.
```json
[{"photo_id": 4, "stage": "planting", "stage_label": "Planting", "taken_on": "2026-11-02",
  "caption": "", "photo_url": "https://... or null"}]
```
- **Errors:** `401`; `404` `"Active crop not found for this farmer."`; `429`.

#### POST /api/farmers/v2/crops/{crop_id}/stage-photos/
Adds a stage photo (slot purpose `stage_photo`).
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `farmer_photo`
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| upload_token | string | yes | `stage_photo` slot issued to this farmer |
| stage | string | yes | `land_preparation`, `planting`, `growing`, `harvesting`, `packing` |
| taken_on | date | yes | not in the future |
| caption | string | no | max 255 |

- **Response:** `201` one stage photo object.
- **Errors:** `400` validation, `{"stage": ["A crop can have at most 10 photos per stage."]}` (deleted photos don't count), `{"upload_token": [...]}`; `401`; `404`; `503`; `429`.

#### DELETE /api/farmers/v2/crops/{crop_id}/stage-photos/{photo_id}/
Deletes one stage photo for the Farmer. This is a soft delete (soft deletes ticket 01): nothing is erased, the photo and its file stay stored, but it leaves `GET stage-photos/`, the Buyers' feeds and the Staff pages, and a second `DELETE` answers `404` as for a photo never there.
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `farmer_photo`
- **Response:** `204`.
- **Errors:** `401`; `404` `"Active crop not found for this farmer."` / `"Photo not found for this crop."`; `429`.

---

### Uploads

#### POST /api/farmers/v2/uploads/
Step 1 for farm, crop and stage photos: returns a presigned slot bound to the signed-in farmer.
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `farmer_photo` (120/hour per user)
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| purpose | string | yes | `farm_photo`, `crop_photo`, `stage_photo` |
| content_type | string | yes | `image/jpeg`, `image/png`, `image/webp` |
| size | integer | yes | ≥ 1, ≤ 5 MB |

- **Response:** `200`
```json
{"purpose": "crop_photo", "upload_url": "https://...", "upload_headers": {"Content-Type": "image/png"},
 "upload_token": "<signed>", "expires_in": 600, "max_bytes": 5242880}
```
Then PUT the file and send `upload_token` to the matching photo endpoint. The token only works for that purpose and that farmer.
- **Errors:** `400` validation or `{"detail": ["<slot error>"]}` (note: a list here); `401`; `503` `"Photo storage is not available. Try again later."`; `429`.

---

### Listings, calendars, expenses and pricing

Listing object (hand-built; decimals are **numbers**):
```json
{"listing_id": 11, "farm_id": 3, "crop_id": 7, "crop_type_id": 1, "crop_name": "Rice",
 "batch_number": "B-01", "title": "Fresh rice", "available_stock_kg": 120.0, "price_per_kg": 45.5,
 "is_active": true, "farmer_delivers": false, "calendar_id": 20, "image_url": "https://... or null",
 "freshness": {"harvested_at": "...", "good_until": "2026-12-26", "best_before": "2026-12-27", "days_left": 7, "level": "fresh"}}
```
**Freshness object** (capstone tickets 01 and 23; on Listings, v3 Orders and Mover Deliveries):
```json
{"harvested_at": "2026-12-20T07:30:00+08:00", "good_until": "2026-12-26", "best_before": "2026-12-27", "days_left": 7, "level": "fresh"}
```
An estimate from the harvest time and the crop type's shelf life (`base_shelf_life_days`, set by Staff), **not proof of quality**: every app must show it with that wording. `good_until` (added 2026-12-20, ticket 23) is the **last good day**, the last day the harvest is offered (`YYYY-MM-DD`, a Philippine date): the harvest's Philippine day plus the shelf life, less one. A 7-day shelf life harvested on Dec 18 is good until Dec 24, 7 days on sale; from 00:00 on Dec 25 in Manila the harvest is `past`. Show it as "Good until Thu, Dec 24". `best_before` is **deprecated**: it is the day after `good_until`, the first day the harvest is gone, kept only for apps written before ticket 23; do not show it. `days_left` counts the Philippine days on sale from today, today included (`1` on the last good day, `0` once past). `level` is `fresh`, `use_soon` (the last third of the shelf life: `days_left` at most a third of it) or `past`. The whole field is `null` when there is no harvest time or the crop type has no shelf life.

A **harvest** starts when the Farmer enters stock for a Crop that has none (`POST listings/` mode B with stock above 0, or `PATCH listings/{id}/` with `available_stock_kg` above 0 when the Crop's stock is 0 or unset), or reports the Crop Stage `harvesting` or `ready_for_delivery`. It is set once per harvest: stock entered after reporting the stage keeps the harvest time; topping up or selling part of the stock changes nothing; only stock entered after the last harvest's stock ran out starts a new harvest. A Crop past its `good_until` is not offered in `v3/listings/` and cannot be ordered.

The listing object also has `freshness` (above). `available_stock_kg` is the crop's stock; `price_per_kg` is the listing price. `farmer_delivers` is `true` when the Farmer carries Orders from this Listing themselves ("Farmer delivers"); otherwise a Mover carries delivered Orders. Only listings whose crop and farm are not deleted, and that the Farmer has not deleted ([`DELETE listings/{id}/`](#delete-apifarmerslistingslisting_id)), are visible; others give `404`.

**Listing refusals** (architecture ticket 05). Posting, changing, taking down and deleting a Listing are checked by one Listing module, for the app and SMS alike, in this order: a negative amount, then [Ratings Due](#ratings-due-rate-or-skip-first) (`403 ratings_pending`; taking down and deleting never wait), then what isn't yours, then the crop type and the map pin. Each refusal has a code, listed here for reference: **the responses don't carry it** and are the same as before.

| code | when | answer |
|---|---|---|
| `price_negative` | `price_per_kg` below 0 | `400 {"price_per_kg": ["Ensure this value is greater than or equal to 0."]}` |
| `stock_negative` | `available_stock_kg` below 0 | `400 {"available_stock_kg": ["Ensure this value is greater than or equal to 0."]}` |
| `farm_not_found` | `farm_id` not one of your active Farms | `404 {"detail": "No Farm matches the given query."}` |
| `crop_type_not_found` | `crop_type_id` not a crop type you see | `404 {"detail": "No CropType matches the given query."}` |
| `crop_not_found` | `crop_id` not one of your Crops | `404 {"detail": "No Crop matches the given query."}` |
| `listing_not_found` | the Listing isn't yours (or its Crop or Farm is deleted) | `404 {"detail": "No MarketplaceListing matches the given query."}` |
| `crop_has_no_type` | mode A, a Crop with no crop type | `400 {"crop_id": "This crop has no crop type and cannot be listed."}` (a string) |
| `crop_type_waiting` | your Proposed Crop Type, not decided yet | `400 {"<field>": ["<crop type> can't be listed until Staff approve it."]}` |
| `crop_type_rejected` | your Proposed Crop Type, rejected | `400 {"<field>": ["<crop type> can't be listed: Staff did not approve it. Change the Crop's crop type to list it."]}` |
| `crop_type_not_supported` | the crop type has no Produce Category | `400 {"<field>": ["<crop type> can't be listed: Farm to Home sells fresh fruits, vegetables, grains and legumes only."]}` |
| `category_retired` | Staff retired its Produce Category | `400 {"<field>": ["<crop type> can't be listed: <Produce Category> takes no new Listings."]}` |
| `farm_no_pin` | a visible Listing on a Farm without a map pin: posting it with `is_active: true`, or turning `is_active` on | `400 {"farm_id" / "crop_id" / "is_active": ["Add a map pin to this Farm before listing it."]}` |

`<field>` is `crop_type_id` in mode B and `crop_id` in mode A. A price or stock of `0` is accepted. One refusal is answered at a time: a body with a field error (a missing `title`, a bad number) gets that first, and a negative amount only once the body is otherwise well formed.

#### GET /api/farmers/listings/
Lists the farmer's listings (by `listing_id`). A Listing the Farmer deleted is not listed.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` array of listing objects, each with one more field, `calendar` (mobile-app asks ticket 02, 2026-12-23): exactly the body [`GET listings/{id}/calendar/`](#get-apifarmerslistingslisting_idcalendar) answers for that Listing, with the same field names (`calendar_id`, `land_preparation_*`, `planting_*`, `harvesting_*`, `packing_duration_days`, `expected_quantity_kg`, `actual_harvested_kg`, `preorder_lead_time_days`, `delivery_date`, `crop_stage`; decimals as **strings**, every field `null` when the Listing has no calendar). `calendar` is `null` only when the Listing's calendar belongs to another Crop, a data inconsistency for which the per-Listing route answers `400`. Paginated (opt-in). The list asks the database the same number of times however many Listings there are, so read the schedules from here instead of calling `listings/{id}/calendar/` once per Listing; that route stays as it is.
- **Errors:** `400` bad pagination; `401`.

#### POST /api/farmers/listings/
Creates a listing, either for an existing crop or for a new crop.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON):**

| field | type | required | rules |
|---|---|---|---|
| title | string | yes | max 255 |
| price_per_kg | decimal | yes | ≥ 0, max 12 digits, 2 decimals |
| is_active | boolean | yes | |
| farmer_delivers | boolean | no | default `false`; `true` means the Farmer carries delivered Orders from this Listing |
| batch_number | string | no | max 255, blank allowed |
| crop_id | integer | mode A | existing crop of yours (≥ 1). Must not be sent with `farm_id`/`crop_type_id` or `available_stock_kg` |
| farm_id, crop_type_id | integer | mode B | both required when `crop_id` is absent |
| available_stock_kg | decimal | mode B: yes | ≥ 0, max 12 digits, 2 decimals |

Mode A copies the crop's latest calendar (or makes an empty one) and does not change the crop's own price. Mode B creates a crop with the given stock and price, plus an empty calendar.
- **Response:** `201` listing object.
- **Errors:** `400` `{"non_field_errors": ["Choose an existing crop or a farm and crop type, not both."]}`, `"Update existing crop stock separately after creating the listing."`, `"Provide an existing crop ID, or both a farm ID and crop type ID."`, `{"available_stock_kg": ["Enter available stock for the new crop."]}`, `{"crop_id": "This crop has no crop type and cannot be listed."}` (a string, not a list), `{"crop_type_id": ["<crop type> can't be listed: Farm to Home sells fresh fruits, vegetables, grains and legumes only."]}` (the crop type has no Produce Category), `{"crop_type_id": ["<crop type> can't be listed: <Produce Category> takes no new Listings."]}` (Staff retired its Produce Category, capstone ticket 25), `{"crop_type_id": ["<crop type> can't be listed until Staff approve it."]}` (your own Proposed Crop Type, still waiting; capstone ticket 43), `{"crop_type_id": ["<crop type> can't be listed: Staff did not approve it. Change the Crop's crop type to list it."]}` (your rejected one); in mode A the same messages come under `crop_id`; `401`; `403 {"code": "ratings_pending", …}` while [Ratings Due](#ratings-due-rate-or-skip-first) (after the field checks and a negative amount, before the rest); `404` crop, farm or crop type not found. Listings already made of such a crop type stay as they are and can still be edited.

#### PATCH /api/farmers/listings/{listing_id}/
Partially updates a listing and its crop.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON, all optional):** `title` (max 255), `batch_number` (max 255, blank ok; sets the crop's batch), `available_stock_kg` (decimal ≥ 0; sets the crop's stock; accepted Preorders on the Crop take their share of it first, and the response shows what is left; see "Preorders at harvest" under [v3 Orders](#orders-v3)), `price_per_kg` (decimal ≥ 0; sets both the listing and crop price), `is_active` (boolean), `farmer_delivers` (boolean). Unknown fields are ignored; an empty body returns `200` unchanged (but `403 ratings_pending` while [Ratings Due](#ratings-due-rate-or-skip-first); only `{"is_active": false}` passes then). Changing `farmer_delivers` does not affect Orders already proposed: each v3 Order fixes who carries it at proposal.
- **Response:** `200` listing object.
- **Errors:** `400`; `401`; `403 {"code": "ratings_pending", …}` while [Ratings Due](#ratings-due-rate-or-skip-first), unless the body only takes the Listing down (after the field checks and a negative amount, before the `404`); `404`.

#### DELETE /api/farmers/listings/{listing_id}/
Deletes one of the Farmer's Listings for the Farmer (mobile-app asks ticket 01, 2026-12-23). This is a soft delete: nothing is erased, the Listing and its calendar, expenses, pricing and Orders stay stored and still count in the Farmer's sales statistics. It is taken off sale, as `PATCH` with `{"is_active": false}`, and marked deleted, so it no longer appears in `GET listings/`, in the marketplace feeds (`v3/listings/`, `listings/`) or anywhere a Listing is chosen, and can't be changed or put back on sale (its `calendar/`, `expenses/` and `pricing/` routes answer `404` too). Its Orders, past and under way, are kept and carry on exactly as after taking it down (a proposed one can still be accepted or declined); Order, Payout and history screens still show its crop and title. Like taking down, deleting starts nothing new: it is **not** a New Commitment and works while [Ratings Due](#ratings-due-rate-or-skip-first). There is no undo: to sell the Crop again, post a new Listing (`POST listings/` with its `crop_id`).
- **Auth:** Farmer JWT (Bearer)
- **Request:** no body.
- **Response:** `204`, no body.
- **Errors:** `401`; `404` `{"detail": "No MarketplaceListing matches the given query."}` (the same as `PATCH`) for a Listing that isn't yours or doesn't exist, and for one already deleted.

#### GET /api/farmers/listings/{listing_id}/calendar/
Returns the listing's crop calendar.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` (decimals are **strings**; when the listing has no calendar every field, including `calendar_id`, is `null`):
```json
{"calendar_id": 20, "land_preparation_start": "2026-10-01", "land_preparation_end": "2026-10-10",
 "planting_start": null, "planting_end": null, "harvesting_start": null, "harvesting_end": null,
 "packing_duration_days": 2, "expected_quantity_kg": "500.00", "actual_harvested_kg": null,
 "preorder_lead_time_days": 7, "delivery_date": null, "crop_stage": "growing"}
```
`crop_stage` is the Crop Stage the Farmer last reported: `land_preparation`, `planting`, `growing`, `harvesting`, `packing`, `ready_for_delivery`, `delivered`, or `null` when none was reported. It is never worked out from the dates.

A calendar with `expected_quantity_kg` > 0 and both harvesting dates, on a Crop with no stock, makes the Listing take **Preorders** (see [v3 Orders](#orders-v3)).
- **Errors:** `400` `{"calendar": "The listing calendar does not belong to its crop."}` (a string, not a list; data inconsistency); `401`; `404`.

#### PATCH /api/farmers/listings/{listing_id}/calendar/
Updates calendar fields; creates the calendar if missing.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON, at least one field):**

| field | type | rules |
|---|---|---|
| land_preparation_start/_end, planting_start/_end, harvesting_start/_end | date/null | per stage, end must not be before start (checked against stored values too) |
| delivery_date | date/null | |
| packing_duration_days, preorder_lead_time_days | integer/null | 0–32767 |
| expected_quantity_kg, actual_harvested_kg | decimal/null | ≥ 0, max 12 digits, 2 decimals |
| crop_stage | string/null | one of the seven stage keys above; `null` clears it |

If the calendar is shared with another listing or already used by order items, the server copies it first and links this listing to the copy, so **`calendar_id` in the response may change**. Editing dates keeps the reported `crop_stage`. Reporting `crop_stage` `harvesting` or `ready_for_delivery` starts the Crop's harvest, and so its Freshness, unless one is under way (see the Freshness object above).
- **Response:** `200` calendar object.
- **Errors:** `400` `["Provide at least one schedule field."]` (bare list), `{"<stage>_end": ["The end date must not be before the start date."]}`, `{"crop_stage": ["\"x\" is not a valid choice."]}`, `{"crop_stage": ["Crop stages are not configured."]}` (enum rows missing), field validation; `401`; `403 {"code": "ratings_pending", …}` while [Ratings Due](#ratings-due-rate-or-skip-first): asked once the Listing is found and the body is valid, as for every New Commitment (since 2026-12-24; before, this route asked it first); `404`.

#### GET /api/farmers/listings/{listing_id}/expenses/
Lists the listing's operating expenses (by `expense_id`).
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` `[{"expense_id": 1, "tag": "Fertilizer", "amount": "1500.00", "expense_date": "2026-11-01"}]` (`amount` is a string). Not paginated.
- **Errors:** `401`; `404`.

#### POST /api/farmers/listings/{listing_id}/expenses/
Adds an operating expense.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON):** `tag` (string, required, max 255), `amount` (decimal, required, ≥ 0, max 12 digits, 2 decimals), `expense_date` (date, optional, nullable).
- **Response:** `201` expense object.
- **Errors:** `400`; `401`; `404`.

#### PATCH /api/farmers/listings/{listing_id}/expenses/{expense_id}/
Partially updates an expense (same fields as POST, all optional).
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` expense object.
- **Errors:** `400`; `401`; `404` (expense not on this listing or listing not yours).

#### DELETE /api/farmers/listings/{listing_id}/expenses/{expense_id}/
Deletes an expense for the Farmer. This is a soft delete (soft deletes ticket 01): nothing is erased, the line stays stored, but it leaves `GET expenses/`, the `pricing/` total and the `EXP` text's total, and `PATCH` or a second `DELETE` of it answers `404`.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `204`.
- **Errors:** `401`; `404`.

#### GET /api/farmers/listings/{listing_id}/pricing/
Returns the suggested price: total expenses ÷ calendar `expected_quantity_kg` + markup, rounded half-up to 2 decimals.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` (all amounts are **strings** or `null`):
```json
{"listing_id": 11, "markup_per_kg": "5.00", "total_expenses": "1500.00", "expected_quantity_kg": "500.00",
 "suggested_price_per_kg": "8.00", "unavailable_reason": null,
 "reference_price": {"low": "40.00", "high": "55.00", "market": "Balintawak Market, Quezon City",
                     "observed_on": "2026-12-18", "source": "DA Bantay Presyo", "is_old": false}}
```
`unavailable_reason` is `"no_expenses"` (no expenses), `"missing_quantity"` (no calendar, or quantity null or ≤ 0) or `null`; `suggested_price_per_kg` is `null` when a reason is set. The suggestion is not applied to the listing.

`reference_price` (capstone ticket 03) is the latest **Reference Price** Staff recorded for the Crop's type: not retired, the latest `observed_on`, then the latest recorded; `null` when there is none. `low` and `high` are prices per kg (strings); `market` is the market or area; `source` where Staff read it (for example the Department of Agriculture's Bantay Presyo, entered by hand). `is_old` is `true` when it was observed more than 14 days ago (setting `REFERENCE_PRICE_OLD_AFTER_DAYS`). Show it beside the suggestion with its date and source, and say it is **a reference, not a set price**: Farm to Home does not set or enforce prices. `PATCH pricing/` returns it too.
- **Errors:** `400` `{"calendar": "The listing calendar does not belong to its crop."}` (a string; data inconsistency); `401`; `404`.

#### PATCH /api/farmers/listings/{listing_id}/pricing/
Sets the listing's markup per kg.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON):** `markup_per_kg` (decimal, required, ≥ 0, max 12 digits, 2 decimals).
- **Response:** `200` pricing object as in GET.
- **Errors:** `400`; `401`; `403 {"code": "ratings_pending", …}` while [Ratings Due](#ratings-due-rate-or-skip-first): asked once the Listing is found and the body is valid, as for every New Commitment (since 2026-12-24; before, this route asked it first); `404`.

---

### Orders

#### GET /api/farmers/orders/
Lists non-deleted v1/v2 orders whose reservation is for one of the farmer's crops, newest first. v3 Orders never appear here; use `v3/orders/`.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200`, paginated (opt-in). Decimals are **numbers**.
```json
[{"order_id": 30, "total_payment": 2275.0, "delivery_date": "2026-12-10", "order_status": 1,
  "reservation_status": "...", "created_at": "2026-12-01T09:00:00Z",
  "delivery_company_id": null, "trip_id": null, "crop_name": "Rice", "farm_name": "North field",
  "farmer_id": 12, "buyer_id": 40, "delivery_manager_id": null,
  "items": [{"calendar_id": 20, "quantity_kg": 50.0, "price_per_kg": 45.5}],
  "crop_id": 7, "delivery_status": "not_assigned"}]
```
`order_status` is an integer enum ID (values not defined in this module). `reservation_status` is the reservation's status string. `delivery_status` is `not_assigned`, `awaiting_trip`, `planned`, `in_transit`, `completed` or `unknown`. `delivery_company_id` is the assigned Mover's id. `delivery_manager_id` is set only when that Mover's Manager is verified and not deleted.
- **Errors:** `400` bad pagination; `401`.

#### GET /api/farmers/v3/orders/
Lists v3 Orders proposed on the Farmer's own Listings, newest first (`-order_id`). See the [v3 Order flow](#orders-v3) for statuses and the Order object.
- **Auth:** Farmer JWT (Bearer)
- **Query:** `status` (optional): `proposed`, `accepted`, `picked_up`, `arrived`, `completed`, `declined`, `withdrawn`, `lapsed`, `cancelled`, `unpaid`. An unknown value returns an empty list. Paginated (opt-in).
- **Response:** `200` `[v3 order, ...]` or a paginated envelope.
- **Errors:** `400` bad pagination; `401`.

**Group pooling (capstone ticket 12).** The Farmer's v3 Order (list, detail and every Farmer v3 response) adds:
- `open_to_shared_pickup` (boolean): the Farmer said they are open to a shared pickup (set with [`shared-pickup/`](#put-apifarmersv3ordersorder_idshared-pickup)). Consolidation Groups with such an Order are listed first to Movers.
- `pooling`: for an **Accepted** Order a Mover carries, how many **other Farms** with a pickup in the **same town** (municipality and province) ship Accepted, Mover-carried Orders (chosen or not) to the **same drop-off area** with Pickup Dates within one window of this one's (3 days, or the shortest shelf life of the two Crops if shorter):
  ```json
  {"nearby_farms": 3, "total_kg": 120.0, "window_start": "2026-12-21", "window_end": "2026-12-23",
   "dropoff_area": {"municipality_city": "City of San Fernando", "province": "Pampanga"}}
  ```
  `total_kg` is theirs (not this Order's); `window_start` and `window_end` span this Order's and their Pickup Dates; `dropoff_area` is this Order's Buyer's town. **Counts only:** no other Farmer's name, Farm, address or pin is ever shown. `null` in any other status, for Buyer Pickups and Farmer-delivered Orders, when the pickup address has no town and province, and when no other Farm is shipping so. An estimate of who is going, not a promise that a Mover carries them together.

#### PUT /api/farmers/v3/orders/{order_id}/shared-pickup/
Say whether the Farmer is open to a shared pickup with nearby Farms (capstone ticket 12). Only for an **Accepted** Order a Mover carries.
- **Auth:** Farmer JWT (Bearer)
- **Request:** `{"open_to_shared_pickup": true}` (or `false`).
- **Response:** `200` v3 order object.
- **Errors:** `400 {"open_to_shared_pickup": [...]}` (missing or not a boolean); `401`; `404` (not an Order on your Listings); `409 {"detail": "Only an accepted Order a Mover carries can be shared, before it is picked up."}`.
- **Screen copy (capstone ticket 28):** the Shared pickup panel says "Orders open to shared pickup are shown to Movers first, so yours may be picked up sooner." Never promise a faster or certain pickup. SMS Farmers say the same with `SHARE <order>` / `NOSHARE <order>` ([SMS Commands](#sms-commands-farmers-by-text)).
- **Nudge:** `order.shared_pickup_suggested` (below) is sent once per Order when nearby Farms ship the same way and the Farmer has not said yes.

#### GET /api/farmers/v3/orders/{order_id}/
One v3 Order on the Farmer's Listings, with its full status history.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` v3 order object.
- **Errors:** `401`; `404` (not an Order on your Listings, or deleted).

#### POST /api/farmers/v3/orders/{order_id}/accept/
Accepts a Proposed Order: it becomes **Accepted**, the Pickup Date is set and the Delivery Fee is fixed. Nothing is paid yet: the Buyer pays once the produce reaches them (ADR 0005). A Mover-carried Order is an Open Delivery from now on.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON):** `pickup_date` (date, required; today or later; for a Preorder, within the Crop's harvesting window, inclusive).
- **Effect:**
  - Ordinary Order: the quantity is taken from the Crop's `available_stock_kg` now (stock is held).
  - Preorder: no stock is taken while the Crop has none yet. The Crop's Preorders that are Accepted or further on (Picked Up, Arrived, Completed or Unpaid) may total at most 80% of the calendar's `expected_quantity_kg`; this is checked again here under a lock. If the Farmer has already entered the harvest (stock above 0), the Preorder's quantity is taken now like an ordinary Order (`409` if there is not enough).
  - Delivered Orders: the Delivery Fee is re-priced from the **current** Rate Card using the distance stored at proposal, then fixed. Later Rate Card edits do not change it. `total` changes if the Rate Card changed since proposal.
  - The Buyer gets an `order.accepted` notification saying what they will pay once it has arrived (or once collected, for a Buyer Pickup).
- **Response:** `200` v3 order object (`status: "accepted"`).
- **Errors:** `400` `{"pickup_date": ["This field is required."]}` or a date format error (this and the past-date check run before the Order is looked up, so a bad date on an unknown Order gives `400`, not `404`); `400` `{"pickup_date": ["Pickup date cannot be in the past."]}`; `400` `{"pickup_date": ["For a Preorder the pickup date must fall within the harvesting window."]}`; `400` `{"detail": "Orders over <N> kg cannot be delivered; choose Buyer Pickup instead."}` (the Rate Card lost the band since proposal); `401`; `404` `{"detail": "Order not found."}`; `409` `{"detail": "Only a proposed Order can be accepted."}`; `409` `{"quantity_kg": ["The Crop no longer has enough stock for this Order."]}` (also when the Crop was deleted or its harvest is past `good_until`); `409` `{"quantity_kg": ["Accepting this Preorder would take more than 80% of the expected harvest."]}`.

#### POST /api/farmers/v3/orders/{order_id}/decline/
Declines a Proposed Order. Nothing was held, so nothing is released.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON):** `reason` (string, optional, max 255, blank allowed). It is shown to the Buyer and stored as `decline_reason`.
- **Response:** `200` v3 order object (`status: "declined"`). The Buyer gets an `order.declined` notification with the reason.
- **Errors:** `400` validation; `401`; `404` `{"detail": "Order not found."}`; `409` `{"detail": "Only a proposed Order can be declined."}`.

**Carrying an Order yourself.** The next four endpoints are for Orders the
Farmer carries (`fulfilment: "farmer_delivers"`) and, for `picked-up/` only,
Buyer Pickups. Orders a Mover carries return `404` here; the Mover marks them
under [`/api/movers/v3/deliveries/`](#v3-deliveries-picked-up-arrived-release).

#### POST /api/farmers/v3/orders/{order_id}/picked-up/
- **Farmer delivers:** Accepted → **Picked Up** (the Farmer set off with the produce), with no Payment needed (ticket 40). The Buyer gets `order.picked_up`.
- **Buyer Pickup** (paid at pickup, ticket 39): the Buyer collected the produce at the Farm. An **Accepted** Order becomes **Picked Up** with no Payment needed; this **requests the Payment** (produce only, no Delivery Fee): `payment_requested_at` is set and the Buyer gets `order.payment_requested`. The Order becomes **Completed** when the Buyer's Payment clears (Buyer Pickups have no Arrived step). No Delivery Fee Payout is made for a Buyer Pickup.
- **Auth:** Farmer JWT (Bearer)
- **Request:** no body.
- **Response:** `200` v3 order object.
- **Errors:** `401`; `404` (not your Order, or a Mover carries it); `409` `{"detail": "Only an Accepted Order can be marked Picked Up."}` (Farmer delivers); `409` `{"detail": "Only an Accepted Buyer Pickup can be marked Picked Up."}` (Buyer Pickup, for example marked twice).

#### POST /api/farmers/v3/orders/{order_id}/photo-slot/
An upload slot for the arrival photo ([File uploads](#file-uploads-cloudflare-r2), image kind). The slot is bound to this Order, this user and the exact size.
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `arrival_photo` (120/hour per user by default, `THROTTLE_ARRIVAL_PHOTO`; shared with `arrived/`)
- **Request:** `content_type` (`image/jpeg`, `image/png` or `image/webp`), `size` (bytes, integer ≥ 1, at most 5 MB).
- **Response:** `200` `{"purpose": "arrival:<order_id>", "upload_url", "upload_headers", "upload_token", "expires_in", "max_bytes"}`.
- **Errors:** `400` validation, `{"detail": "Only JPG, PNG or WebP images are allowed."}` or a size message; `401`; `404` (not an Order you deliver); `429`; `503` `{"detail": "Photo storage is unavailable."}`.

#### POST /api/farmers/v3/orders/{order_id}/arrived/
Picked Up → **Arrived**. **A photo is required.**
- **Auth:** Farmer JWT (Bearer)
- **Throttle:** `arrival_photo` (120/hour per user by default, `THROTTLE_ARRIVAL_PHOTO`; shared with `photo-slot/`)
- **Request:** `photo` (string, required): the `upload_token` from `photo-slot/`, after the file was `PUT` to R2.
- **Effect:** the server checks the token was issued for this Order and this user and is an image, verifies the object, and moves it to private storage at `deliveries/<order_id>/<uuid>.<ext>`. The Order's status is checked first, before the token: an Order not Picked Up (or already Arrived) gets the `409` and nothing is read or copied. If marking the Order Arrived still fails after the copy (another request marked it first), that copy is deleted and the uploaded file is kept, so the same `photo` token can be sent again while it is valid (1 hour). Arriving **requests the Payment** (produce plus Delivery Fee; ticket 40): `payment_requested_at` is set and the Buyer gets `order.payment_requested`. The Order becomes **Completed** when the Buyer's Payment clears, and both Payouts follow (yours for the produce and, as you carried it, the Delivery Fee).
- **Response:** `200` v3 order object (`status: "arrived"`, `has_arrival_photo: true`).
- **Errors:** `400` `{"photo": ["This field is required."]}`; `400` `{"photo": ["Upload token is invalid or expired."]}` / `["This photo upload is not for this Order."]` / `["The uploaded file changed. Upload it again."]` (the file was replaced after `photo-slot/`) / another object-check message; `401`; `404`; `409` `{"detail": "Only a Picked Up Order can be marked Arrived."}`; `429`; `503` photo storage unavailable.

#### GET /api/farmers/v3/orders/{order_id}/photo/
A short-lived (5 minute) link to the arrival photo of any v3 Order on the Farmer's Listings, whoever carried it.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` `{"url": "https://…"}`.
- **Errors:** `401`; `404` (not your Order) or `404` `{"detail": "No arrival photo yet."}`; `503` `{"detail": "Photo storage is unavailable."}`.

---

### Analytics

#### GET /api/farmers/analytics/
The Farmer's basic analytics (capstone tickets 04 and 26; the paper's Farmer 8), from their own v3 Orders only. Deleted Orders and v1/v2 Orders are not counted.
- **Auth:** Farmer JWT (Bearer)
- **Query:** `from`, `to` (optional, `YYYY-MM-DD`, Philippine days, both included). `to` defaults to today; `from` to 89 days before `to` (so the default is the last 90 days). At most 366 days.
- **Which day counts** (changed 2026-12-20, ticket 26): `kg_sold` and `revenue` count on the day each Order was **completed** (`completed_at`, Philippine time), so a sale counts in the range and the month it happened; a Completed Order from before completion times were recorded counts on the day it was proposed. `orders`, `orders_by_status` and `estimated_revenue` count on the day the Order was **proposed** (`proposed_at`). So an Order proposed in October and completed in January is one of October's `orders` (and `completed` there), and its revenue is January's. `counted_on` in the answer names the date each figure uses. Preorders are counted with the others and also on their own under `preorders`.
- **Figures** (in `totals`, each `by_crop` row and each `by_month` row):

| field | meaning |
|---|---|
| orders | Orders proposed in the period |
| orders_by_status | a count for every Order Status (`proposed` … `unpaid`), 0 when none |
| kg_sold | kilograms of the Orders completed in the period |
| revenue | Orders completed in the period: the produce at the Agreed Price, less the Farmer's share of a Problem Staff settled. This is what the Farmer's Payout is made of; Delivery Fees are not included, even when the Farmer delivered |
| estimated_revenue | Accepted, Picked Up and Arrived Orders: the produce at the Agreed Price. An estimate: these Orders may still end otherwise |
| preorders | `{orders, kg_sold, revenue, estimated_revenue}` for the Preorders among them |

  Money and kilograms are JSON **numbers** rounded half-up to 0.01 (per Order, then summed).
- **Response:** `200`
```json
{
  "from": "2026-10-01", "to": "2026-11-30",
  "counted_on": {"orders": "proposed_at", "orders_by_status": "proposed_at", "estimated_revenue": "proposed_at",
                 "kg_sold": "completed_at", "revenue": "completed_at"},
  "active_listings": 2,
  "totals": {"orders": 7, "kg_sold": 11.5, "revenue": 315.05, "estimated_revenue": 860.0,
             "orders_by_status": {"proposed": 1, "accepted": 1, "picked_up": 1, "arrived": 1, "completed": 2,
                                  "declined": 0, "withdrawn": 0, "lapsed": 0, "cancelled": 1, "unpaid": 0},
             "preorders": {"orders": 1, "kg_sold": 0.0, "revenue": 0.0, "estimated_revenue": 600.0}},
  "by_crop": [{"crop_id": 3, "crop_name": "Tomato", "farm_name": "Dela Cruz Farm", "active_listings": 1,
               "orders": 5, "kg_sold": 11.5, "revenue": 315.05, "estimated_revenue": 200.0,
               "orders_by_status": {"…": 0}, "preorders": {"…": 0}}],
  "by_month": [{"month": "2026-10", "orders": 2, "kg_sold": 1.5, "revenue": 15.05, "estimated_revenue": 0.0,
                "orders_by_status": {"…": 0}, "preorders": {"…": 0}}]
}
```
  `active_listings` counts the Farmer's active Listings now (on Farms and Crops that are not deleted), not over the range. `by_crop` has one row per Crop that has an active Listing, an Order proposed in the range or an Order completed in it, by crop name (`crop_name` is the crop type's name, or `"produce"`; `farm_name` may be `null`). `by_month` has every month the range touches, oldest first, including empty ones.
- **Errors:** `400` `{"from": ["Date has wrong format. Use one of these formats instead: YYYY-MM-DD."]}` (or `to`); `400` `{"to": ["The end date must be on or after the start date."]}`; `400` `{"to": ["Choose a range of at most 366 days."]}`; `401`.

---

### Payout number

Farmers and Mover Managers each have **one GCash Payout number**; every
[Payout](#payments-webhook-apipayments) goes to it. Buyers have none (no route
under `/api/businesses/`). `shared/payout_numbers.py` has one view per role,
each naming its own authentication: `FarmerPayoutNumberView` at
`/api/farmers/payout-number/` (Farmer JWT) and `MoverPayoutNumberView` at
`/api/movers/payout-number/` (Mover JWT); a token of the other role gets `401`.

**Payout number object:**
```json
{"gcash_number": "+639171234567",
 "pending_change": {"gcash_number": "+639181234567", "requested_at": "2026-12-15T02:00:00Z"}}
```
`gcash_number` is the number Payouts go to now (`null` if none). `pending_change` is a change waiting for Staff, or `null`.

#### GET /api/farmers/payout-number/
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` Payout number object.
- **Errors:** `401`.

#### PUT /api/farmers/payout-number/
Set the first number, or ask Staff to change it.
- **Auth:** Farmer JWT (Bearer)
- **Request:** `gcash_number` (string, max 32): a PH mobile number in any spelling (`0917 123 4567`, `+639…`); stored as `+639XXXXXXXXX`.
- **Outcomes** (the response is the Payout number object plus `outcome`):
  - **No number yet:** it takes effect at once. `200`, `"outcome": "set"`. Payouts held for want of a number are sent.
  - **A different number:** a change request for Staff. `202`, `"outcome": "requested"`, plus `detail` ("Staff will check the new number. Payouts go to your current number until it is approved."). A request for a different new number replaces a waiting one; asking again for the number already waiting answers `202 "requested"` but keeps that request and sends no new notification. The Account gets `payout_number.requested` (also by email); Staff approval or rejection sends `payout_number.approved` / `payout_number.rejected`.
  - **The current number:** nothing changes, and a waiting request is withdrawn. `200`, `"outcome": "unchanged"`.
- **Errors:** `400` `{"gcash_number": ["Enter a GCash mobile number, such as 0917 123 4567."]}`; `401`.

#### GET /api/farmers/payouts/
The caller's own Payouts (newest 200, by `payout_id` descending) and their totals. Read-only. `payments/my_payouts.py` has one view per role, each naming its own authentication: `FarmerPayoutsView` here and `MoverPayoutsView` at `/api/movers/payouts/` for Mover Managers (Delivery Fee Payouts).
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` (decimals are **numbers**: since ticket 27 every amount and total is a Decimal rounded half-up to 0.01, built the same way as the v3 Order's money fields and never from a float; DRF's JSON encoder writes it as a number, so the JSON looks the same as before)
```json
{"paid_out_total": 4200.0, "upcoming_total": 715.0,
 "payouts": [{"payout_id": 3, "order_id": 140, "kind": "farmer", "kind_label": "Farmer Payout",
              "amount": 4200.0, "currency": "PHP", "status": "succeeded",
              "status_label": "Paid out", "created_at": "…", "completed_at": "…"}]}
```
- `paid_out_total` sums `succeeded` Payouts; `upcoming_total` sums those still on their way (`no_number`, `pending`, `sending`, `sent`, `failed`); cancelled Payouts (old rows only) count in neither. `kind` is `farmer` or `delivery_fee`. `amount` is the whole share earned: Payouts are never reduced.
- Since ticket 47 there is no `owed`, `owed_total` or `deducted`: v3 records nothing a Farmer owes.
- **Errors:** `401`.

---

### Conversations and notifications

- `conversations/…` (8 routes, Farmer JWT) — see [Conversations](#conversations-all-roles).
- `notifications/…` (4 routes, Farmer JWT) — see [Notifications](#notifications-all-roles).
- Also mounted here, as under every role prefix: `sms-settings/` ([SMS](#sms-all-roles)), `map-pins/` ([Map pins](#map-pins-registering-without-one-adding-it-later-capstone-ticket-48)), `devices/` and `push-settings/` ([Push notifications](#push-notifications-all-roles)), and `ratings/…` ([Ratings](#ratings-all-roles)).

---

### Mock buyers (feature flag)

Test helpers that let a farmer chat with fake buyers. Every route returns `404` (before authentication) unless the `ENABLE_MOCK_BUYERS` environment flag is on. Responses are sent with no-cache headers.

#### GET /api/farmers/mock-buyers/
Lists the farmer's mock buyers.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `200` `[{"id": 2, "buyer_id": 55, "name": "Test buyer", "deleting": false}]`. Not paginated. `deleting: true` means a delete started but did not finish; retry the delete.
- **Errors:** `401`; `404` flag off.

#### POST /api/farmers/mock-buyers/
Creates a verified fake bulk-buyer account and a conversation with it.
- **Auth:** Farmer JWT (Bearer)
- **Request (JSON):** `name` (string, required, max 100).
- **Response:** `201` `{"id": 2, "conversation": { ...conversation object, see [Conversations](#conversations-all-roles)... }}`
- **Errors:** `400`; `401`; `404` flag off; `503` `"Buyer role is not configured."`.

#### DELETE /api/farmers/mock-buyers/{mock_id}/
Deletes a mock buyer, its conversations and their message images.
- **Auth:** Farmer JWT (Bearer)
- **Response:** `204`.
- **Errors:** `401`; `404` (not yours, or flag off); `409` `"Cannot delete this mock buyer; contact support."` (it has a conversation with someone else); `503` `"Could not delete the images. Retry deleting this mock buyer."`.

#### POST /api/farmers/mock-buyers/{mock_id}/replies/{message_id}/
Gets the mock buyer's canned reply to one of the farmer's messages in their conversation.
- **Auth:** Farmer JWT (Bearer)
- **Request:** no body.
- **Response:** `201` message object (see [Conversations](#conversations-all-roles)) the first time; `200` with the same reply on later calls (idempotent). The reply text is a random pick from five fixed questions.
- **Errors:** `401`; `403` `"Messaging is unavailable."` (blocked); `404` (mock buyer not yours or being deleted, conversation missing, or message not sent by you in it; or flag off); `409` `"The reply is not ready yet."` (less than 10 seconds since the message was sent — retry).

---

### Staff administration

All staff endpoints use **Staff session** auth (see conventions); POST needs CSRF. None are paginated.

#### GET /api/farmers/admin/code-requests/
Lists farmer code requests, oldest first.
- **Auth:** Staff session + permission `farmers.view_farmer_code_requests`
- **Query:** `status` (optional): `pending_review`, `approved`, `rejected`, `code_issued`, `mailed`, `completed`, `expired`.
- **Response:** `200`
```json
[{"request_id": 41, "purpose": "verification", "status": "pending_review",
  "requested_at": "...", "reviewed_at": null, "review_reason": "", "code_issued_at": null,
  "code_expires_at": null, "mailed_at": null,
  "farmer": {"user_id": 12, "username": "juan", "first_name": "Juan", "last_name": "Cruz", "phone_number": "+639171234567"}}]
```
- **Errors:** `400` `{"status": ["Select a valid request status."]}`; `403`.

#### GET /api/farmers/admin/code-requests/{request_id}/
Full detail of one request, with the farmer's documents and audit events.
- **Auth:** Staff session + permission `farmers.view_farmer_applications`
- **Response:** `200` — the list fields plus `reviewed_by`, `issued_by`, `mailed_by` (staff user IDs or `null`); `farmer` adds `middle_name`, `is_verified` (boolean) and `documents` (`[{"doc_id", "doc_title", "file_url", "verification_status"}]`, non-deleted only); `audit_events` is `[{"action", "reason", "created_at", "staff_user_id"}]`.
- **Errors:** `403`; `404`.

#### POST /api/farmers/admin/code-requests/{request_id}/review/
Approves or rejects a pending request; notifies the farmer.
- **Auth:** Staff session + permission `farmers.review_farmer_code_requests`
- **Request (JSON):** `decision` (`approve` or `reject`, case-insensitive), `reason` (string; required for `reject`).
- **Response:** `200` `{"request_id": 41, "status": "approved"}`
- **Errors:** `400` `"Choose approve or reject."` / `"A reason is required when rejecting a request."`; `403`; `404` `"Request not found."`; `409` `"Only pending requests can be reviewed."`.

#### POST /api/farmers/admin/code-requests/{request_id}/issue-code/
Generates the 8-character code for an approved request (valid 14 days). The plain code is returned here, to be mailed to the farmer. With `CODE_ENCRYPTION_KEY` set, an encrypted copy is kept while the code works, so Staff with `farmers.issue_farmer_codes` can **Show code** again and **Download letter (PDF)** from the dashboard's Code Requests pages (each look audited) until the code is used or expires (ADR 0011, capstone ticket 45). Without the key, this response is the only time the code is shown.
- **Auth:** Staff session + permission `farmers.issue_farmer_codes`
- **Request:** no body.
- **Response:** `200`, header `Cache-Control: no-store`:
```json
{"request_id": 41, "status": "code_issued", "code": "K7P2QW9M", "expires_at": "2026-12-22T08:00:00Z"}
```
- **Errors:** `403`; `404` `"Request not found."`; `409` `"Only approved requests can receive a code."`, `"The farmer has unanswered document requests. They must submit the documents or the requests must be revoked."` (verification only), `"The farmer account is not eligible for this code."` (the Account is deleted, is not a Farmer, is already verified for a verification code, or is not verified for a recovery code).

#### POST /api/farmers/admin/code-requests/{request_id}/mark-mailed/
Records that the code was mailed; only after this can the farmer use it.
- **Auth:** Staff session + permission `farmers.issue_farmer_codes`
- **Request:** no body.
- **Response:** `200` `{"request_id": 41, "status": "mailed"}`
- **Errors:** `403`; `404` `"Request not found."`; `409` `"Only issued codes can be marked as mailed."`, `"The code has expired; issue a new code request."` (the request is also set to `expired`).

#### GET /api/farmers/admin/farmers/{user_id}/document-requests/
Lists every document request for a farmer (newest first) and the requestable document types.
- **Auth:** Staff session + permission `farmers.view_farmer_applications`
- **Response:** `200` (an unknown `user_id` returns empty `results`, not 404):
```json
{"results": [{"request_id": 5, "doc_type": 6, "doc_type_label": "National ID", "message": "...",
              "status": "pending", "requested_at": "...", "submitted_at": null, "revoked_at": null, "revoke_reason": ""}],
 "document_types": [{"doc_type": 1, "label": "Utility Bills"}]}
```
`status` is `pending`, `submitted` or `revoked`. Types offered: Utility Bills, Valid ID, Owner Address, Farm Ownership, Birth Certificate, National ID, NBI Clearance (only those present in the enum table).
- **Errors:** `403`.

#### POST /api/farmers/admin/farmers/{user_id}/document-requests/
Requests one or more documents from a farmer; notifies the farmer (in-app and email).
- **Auth:** Staff session + permission `farmers.request_farmer_documents`
- **Request (JSON):** `doc_types` (list of `doc_type` IDs from `document_types`, required, non-empty; duplicates collapse), `message` (string, required, explains why).
- **Response:** `201` `{"results": [<document request>, ...]}` — only newly created ones; types already pending are skipped.
- **Errors:** `400` `"Provide doc_types as a list."`, `"A message explaining why the documents are needed is required."`, `"Choose valid document types."`, `"Choose at least one document type."`; `403`; `404` `"Farmer not found."` (also for a deleted Account); `409` `"Documents can only be requested from farmer accounts."`, `"Those documents have already been requested from this farmer."`.

#### POST /api/farmers/admin/document-requests/{request_id}/revoke/
Revokes a pending document request.
- **Auth:** Staff session + permission `farmers.request_farmer_documents`
- **Request (JSON):** `reason` (string, required).
- **Response:** `200` the document request object (status `revoked`).
- **Errors:** `400` `"A reason is required to revoke a request."`; `403`; `404` `"Document request not found."`; `409` `"Only pending requests can be revoked."`.

#### POST /api/farmers/admin/farmers/{user_id}/verify/
Manually verifies a farmer without a code.
- **Auth:** Staff session + permission `farmers.manually_verify_farmer`
- **Request (JSON):** `reason` (string, required).
- **Response:** `200` `{"user_id": 12, "is_verified": true}`
- **Errors:** `400` `"A reason is required for manual verification."`; `403`; `404` `"Farmer not found."` (also for a deleted Account); `409` `"Only farmer accounts can be manually verified."`, `"The farmer is already verified."`, the unanswered-document-requests message.

---

### Legacy aliases (/api/)

Mounted from `shared/api_urls.py`; same view functions as the farmer routes, so contracts and throttle counters are shared.

#### POST /api/register/
Alias of `POST /api/farmers/register/` (V1 registration). **Throttle:** `register_ip`.

#### POST /api/verify-code/
Alias of `POST /api/farmers/verify-code/`. **Throttle:** `code_ip` + `code_account`.

---

## Buyer API (`/api/businesses/`)

### Account and tokens

#### POST /api/businesses/login/
Exchange a username and password for a token pair.
- **Auth:** None
- **Throttle:** `login_ip`, `login_account`
- **Request:**

| field | type | required | rules |
|---|---|---|---|
| username | string | yes | max 150 |
| password | string | yes | whitespace is not trimmed |

- **Response:** 200 `{"access": "<jwt>", "refresh": "<jwt>"}`
- **Errors:** 400 missing fields. 401 `{"detail": "Invalid username or password."}` (unknown or deleted user, or wrong password). 403 `{"detail": "This account cannot log in here.", "code": "cannot_log_in_here"}` (the account is not verified yet, or it is not a `Bulk_Buyer`; `code` new with mobile-app-asks ticket 04).

#### POST /api/businesses/token/refresh/
Rotate a refresh token: you get a new access token and a new refresh token, and the old refresh token is revoked.
- **Auth:** None (the refresh token is in the body)
- **Throttle:** `refresh_ip`
- **Request:** `refresh` (string, required)
- **Response:** 200 `{"access": "<jwt>", "refresh": "<jwt>"}`. The new refresh token gets a fresh 7-day expiry, so the session slides forward with use.
- **Errors:** 400 when `refresh` is missing. 401 `{"detail": "A valid refresh token is required."}`: the token is invalid, expired or already used/revoked, the account is no longer a verified, non-deleted buyer, or the password changed since the token was issued. Store the new refresh token immediately: reusing the old one gives 401.

#### POST /api/businesses/logout/
Revoke one refresh token (normally this device's).
- **Auth:** Buyer JWT (Bearer)
- **Throttle:** none
- **Request:** `refresh` (string, required)
- **Response:** 204, no body. The access token stays valid until it expires (at most 15 minutes).
- **Errors:** 400 `{"detail": "A valid refresh token is required."}` (malformed, expired or already revoked). 403 `{"detail": "Token belongs to another account."}`. 401 auth.

#### GET /api/businesses/me/
The signed-in buyer's profile.
- **Auth:** Buyer JWT (Bearer)
- **Response:** 200
```json
{"user_id": 42, "username": "acme", "first_name": "Ana", "middle_name": null,
 "last_name": "Cruz", "phone_number": "+639171234567",
 "organization": {"business_id": 7, "business_name": "Acme Foods"}}
```
`phone_number` is the account's first phone row, or null. `organization` is the first non-deleted `BULK_BUYERS` row, or null.

#### GET /api/businesses/strikes/
The Buyer's own standing (UI refresh tickets 08 and 20): their Strikes, newest first, and the Orders closed as Unpaid that still keep them from proposing new Orders. Read-only; who recorded a Strike is not shown. Code: `businesses/standing.py`, reading the Strike module `businesses/strikes.py`. The Mover's counterpart is [`GET /api/movers/strikes/`](#strikes), with the same Strike items and Strike Review.
- **Auth:** Buyer JWT (Bearer)
- **Response:** 200
```json
{"count": 1,
 "strikes": [{"strike_id": 4, "order_id": 140, "reason": "late_payment",
              "reason_label": "Did not pay within 24 hours of the Payment request",
              "note": "",
              "next_step": "Pay within 24 hours of the Payment request on your next Orders. The Farmer and the Mover are paid only once you pay.",
              "created_at": "2026-12-19T02:05:00Z",
              "removed": false, "review": null, "can_ask_review": true,
              "review_until": "2027-01-18T02:05:00Z"}],
 "unpaid_blocks": [{"order_id": 152, "crop_name": "Tomato",
                    "next_step": "Contact Farm to Home to settle it."}]}
```
`reason` is `late_withdrawal`, `late_payment`, `staff_cancellation` or `uncollected_pickup`. `next_step` says what to do now for that reason; show it under the Strike. `count` counts only the Strikes that still count (`removed: false`); the list also keeps the ones Staff removed after a Strike Review (show them as "Removed after review"). `review` is `null` or `{"state": "asked" | "removed" | "kept", "reason", "asked_at", "reply" ("" until Staff decide), "decided_at"}`. `can_ask_review` is `true` while no review was asked and it is not yet `review_until` (30 days after the Strike; UI refresh ticket 20). `unpaid_blocks` lists each Order closed as Unpaid whose block Staff have not lifted; while it is not empty, `POST v3/orders/` answers 409. Its `next_step` adds Farm to Home's phone or email when the server has them (`CONTACT_PHONE`, `CONTACT_EMAIL`).
- **Errors:** 401.

#### POST /api/businesses/strikes/{strike_id}/review/
Ask Staff to look again at one of the Buyer's own Strikes (a **Strike Review**, UI refresh ticket 20): once per Strike, within 30 days of it. Code: `businesses/standing.py`, `businesses/strikes.py`. Movers ask the same way at [`POST /api/movers/strikes/{strike_id}/review/`](#post-apimoversstrikesstrike_idreview).
- **Auth:** Buyer JWT (Bearer). Ratings Due does not block it.
- **Request:** `reason` (string, required): spaces around it are dropped, then 1–500 characters.
```json
{"reason": "I paid on time; GCash was down that evening."}
```
- **Response:** 201 with the Strike item as in `GET strikes/`, now with `"review": {"state": "asked", "reason": "I paid on time; GCash was down that evening.", "asked_at": "…", "reply": "", "decided_at": null}` and `"can_ask_review": false`. Asking sends no notification.
- **Errors:** 400 `{"reason": ["This field is required."]}`, `{"reason": ["Tell Staff why you think this Strike was a mistake."]}` (blank or only spaces), `{"reason": ["Keep the reason to 500 characters."]}`. The reason is checked first, so a blank reason gives 400 even for another Buyer's Strike. 404 `{"detail": "Strike not found."}` (not this Buyer's Strike). 409 `{"detail": "You already asked for a review of this Strike."}`. 409 `{"detail": "A review can be asked within 30 days of a Strike, and that time has passed for this one."}`. 401.
- **Then:** Staff with `businesses.review_strikes` decide on the dashboard's Strike Reviews page: they **remove** the Strike or **keep** it with a reply. A removed Strike stops counting everywhere, including the `buyer_record.strikes` Farmers and Movers see. Either way the Buyer gets [`strike.reviewed`](#notification-kinds), in the app and by email.

#### PATCH /api/businesses/me/
Partly update the profile and/or change the password.
- **Auth:** Buyer JWT (Bearer)
- **Request** (every field is optional; omitted fields stay as they are):

| field | type | required | rules |
|---|---|---|---|
| username | string | no | max 150, not blank, must be unique |
| first_name | string | no | max 255, not blank |
| middle_name | string/null | no | max 255, blank or null allowed |
| last_name | string | no | max 255, not blank |
| new_password | string | no | write-only, not trimmed. Must pass Django's validators (similarity to user attributes, minimum length 8, common-password list, not all digits) |

`user_id`, `phone_number` and `organization` are read-only and ignored if sent. There is no current-password check: the bearer token is enough.
- **Response:** 200 with the same shape as GET. If `new_password` was set, the body also contains `"access"` and `"refresh"`: every earlier token (including the one used for this request) stops working, so replace them.
- **Errors:** 400 `{"username": ["This username is already in use."]}` or a validator message. 409 with the same username body when a concurrent request takes the name first (IntegrityError). 401 auth.

### Registration (V1 and V2) and reapply

New accounts start with `is_verified = 0` and an `AccountCodeRequest` (`kind = "businesses"`, status `pending_review`). Staff review the request and mail a verification code. The user enters it through `verify-code/`, then logs in.

Common nested **address object** (`AddressInputSerializer`):

| field | type | required | rules |
|---|---|---|---|
| street_address | string | no | max 255; the house number and street, may be missing, blank or spaces and is then stored as `""` (capstone ticket 46) |
| barangay | string | yes | max 255 |
| municipality_city | string | yes | max 255 |
| province | string | yes | max 255 |
| postal_code | string | yes | max 20 |
| country | string | no | max 255, default `"Philippines"` |
| gps_coordinates | string | no (V1) / **yes (V2)**, unless `no_pin` | max 255 |
| no_pin | boolean | no | `true`: no map pin, said explicitly (capstone ticket 48, see "Map pins"); the pin must then be left out or blank |

#### POST /api/businesses/register/
Legacy (V1) registration. Documents are sent as URLs that the client already hosts.
- **Auth:** None
- **Throttle:** `register_ip`
- **Request:**

| field | type | required | rules |
|---|---|---|---|
| username | string | yes | max 150, unique |
| password | string | yes | **no strength validation in V1**; outer spaces are trimmed here but not at login, so a password with outer spaces can't be used to sign in |
| first_name / last_name | string | yes | max 255 |
| middle_name | string | no | max 255, blank allowed |
| date_of_birth | date | yes | `YYYY-MM-DD` |
| phone_number | string | yes | max 255. A PH mobile is stored as `+639XXXXXXXXX`; other input is stored trimmed. Must not be held by another active Account ("This phone number is already used by another account.") |
| business_name | string | yes | max 255 |
| role | string | yes in practice | must be exactly `"Bulk_Buyer"` (`validate()` rejects a missing value) |
| personal_address | address | yes | see above |
| business_address | address | yes | see above |
| documents | list of `{type, url}` | yes | `type` max 100 (lower-cased, spaces become `_`), `url` max 500. Must include all of `birth_certificate`, `business_utility_bill`, `business_permit`, `national_id` |

- **Response:** 201 with an **empty body**.
- **Errors:** 400 validation (`{"role": ["Must be Bulk_Buyer."]}`, `{"documents": ["Provide all required document types and URLs."]}`, `{"phone_number": ["This phone number is already used by another account."]}`, or `{"role": ["This role is not configured."]}` when the role enum is missing). 409 `{"username": ["This username is already in use."]}` or `{"non_field_errors": ["Registration conflicts with an existing record."]}`. 429.

#### POST /api/businesses/v2/register/upload-urls/
Step 1 of V2: get one presigned R2 PUT slot per document.
- **Auth:** None
- **Throttle:** `buyer_upload_v2` (60/hour per IP)
- **Request:** `files`: a non-empty list of at most 4 items, each document type at most once.

| field | type | required | rules |
|---|---|---|---|
| files[].doc_type | string | yes | `birth_certificate`, `business_utility_bill`, `business_permit` or `national_id` |
| files[].content_type | string | yes | `image/jpeg`, `image/png` or `application/pdf` |
| files[].size | int | yes | bytes, 1 to 10 MB (10485760) |

- **Response:** 200
```json
{"uploads": [{"doc_type": "national_id", "upload_url": "https://…", "upload_headers": {"Content-Type": "image/jpeg"},
  "upload_token": "…", "expires_in": 600, "max_bytes": 10485760}]}
```
Then `PUT` the file bytes to `upload_url` with the `upload_headers`. The URL is valid for 600 s and is signed for the exact `Content-Length = size`. The `upload_token` is valid for 1 hour.
- **Errors:** 400 validation, `{"files": ["Send each document type only once."]}`, or `{"detail": "Only JPG, PNG or PDF files are allowed."}` / `"Files must be 10 MB or smaller."`. 503 `{"detail": "Document storage is unavailable."}` (R2 not configured). 429.

#### POST /api/businesses/v2/register/
Step 2 of V2: create the account from the form plus the 4 upload tokens.
- **Auth:** None
- **Throttle:** `buyer_register_v2` (20/hour per IP)
- **Request:** the same fields as V1, with these differences:

| field | type | required | rules |
|---|---|---|---|
| documents | — | — | not used (ignored) |
| uploads | list of strings | yes | exactly 4 `upload_token`s, one per required document type, all distinct |
| password | string | yes | max 128, not trimmed, must pass Django's password validators |
| password_confirm | string | yes | must equal `password` |
| role | string | yes in practice | `"Bulk_Buyer"` |
| personal_address / business_address | address | yes | also checked against the Region III catalogue: `gps_coordinates` required (the pin) unless the address says `no_pin: true` (capstone ticket 48), country Philippines, valid province/city/barangay, postal code must match the city (or be 4 digits when unknown) |

- **Response:** 201 `{"user_id": 42}`
- **Errors:** 400 field errors, including `{"password_confirm": ["The passwords do not match."]}`, an address message under `personal_address` / `business_address`, `{"uploads": ["Upload token is invalid or expired."]}` or `["Upload one file for each required document."]`, and verification failures such as `{"uploads": ["A document was not uploaded. Upload it again."]}`, `"Uploaded file size does not match."`, `"Uploaded file type does not match."`, `"An uploaded file does not match its file type."`, `"The uploaded file changed. Upload it again."`, or `"Document storage is unavailable. Try again."` (storage did not answer while the files were checked). 409 `{"username": ["This username is already in use."]}` or `{"detail": "Registration conflicts with an existing record."}` (this includes reusing an upload token that was already claimed). 503 `{"detail": "Buyer role is not configured."}` or `{"detail": "Document storage is unavailable."}`. 429.

#### POST /api/businesses/v2/reapply/
After staff **reject** an application and the rejected documents are purged, submit 4 new documents and reopen review.
- **Auth:** None (username and password in the body)
- **Throttle:** `buyer_register_v2`, `login_account`
- **Request:**

| field | type | required | rules |
|---|---|---|---|
| username | string | yes | max 150 |
| password | string | yes | not trimmed |
| uploads | list of strings | yes | exactly 4 tokens from `v2/register/upload-urls/`, one per document type |

- **Response:** 201 `{"detail": "Replacement documents submitted for review."}`. The replaced documents' rows are kept, marked deleted, but their stored files are removed from storage (R2) once the new ones are saved; a new `pending_review` code request is created.
- **Errors:** 400 upload-token or verification errors (same messages as V2 register, under `uploads`). 401 `{"detail": "Invalid username or password."}`. 409 `{"detail": "This account cannot submit replacement documents."}` when the account is already verified, its latest request is not `rejected`, or its documents need no replacement: none of the required documents was ever removed, or every required document type still has a file on record (reapply is open once at least one is missing). 409 `{"detail": "A document upload was already used."}`. 503 role not configured / storage unavailable. 429.

### Verification and code requests

#### POST /api/businesses/verify-code/
Enter the code staff mailed. On success the account becomes verified and can log in.
- **Auth:** None
- **Throttle:** `code_ip`, `code_account`
- **Request:** `phone_number` (string; any PH spelling is matched), `verification_code` (string; case, spaces and dashes are ignored). Both are trimmed. Missing values just give `valid: false`.
- **Response:** **always 200** `{"valid": true|false}`. True only when a buyer with that phone, not deleted and not yet verified, has a `mailed` code request whose code has not expired (codes live 14 days) and the code matches. Accounts created before the review workflow (with no code requests) are checked against their legacy plain code, which must match exactly. Success verifies the Account (its Business has no separate verified flag) and all its phone numbers and email addresses, completes the request and sends an `account.verified` notification; a Business still without a map pin also gets `map_pin.missing` (see Map pins).
- **Errors:** 429 only.

#### POST /api/businesses/code-requests/
Ask for a new verification code, for example after the previous one expired.
- **Auth:** None (credentials in the body)
- **Throttle:** `code_ip`, `login_account`
- **Request:** `username` (string, max 150), `password` (string)
- **Response:** **always 202** `{"detail": "If the account is eligible, the request will be reviewed."}`. The response never reveals whether anything happened. A new request is created only when the credentials match an unverified buyer that already has at least one code request, has no purged documents (otherwise use `v2/reapply/`), and has no request in progress (`pending_review` / `approved`, or an issued or mailed code that has not expired; an expired one is marked `expired` and replaced).
- **Errors:** 400 missing fields. 429.

### Marketplace

#### GET /api/businesses/listings/
The marketplace listings that are available now, ordered by `listing_id`.
- **Auth:** Buyer JWT (Bearer)
- **Pagination:** opt-in `?limit=&offset=`
- **Filter (server side):** the listing is active, the crop and farm exist and are not deleted, the Farmer's Account is not deleted (Staff "Delete Farmer", a soft delete), the Farmer has not deleted the Listing (`DELETE listings/{id}/`), the crop has stock > 0 and has not expired, the price is ≥ 0, and the listing's calendar belongs to the same crop. A Farmer blocked with the Buyer, either way (a [Block](GLOSSARY.md) set from chat, business blocks ticket 01), is left out: none of their Listings is on this Buyer's feed, as if they weren't there, and they all show again on the next request once neither blocks the other.
- **Response:** 200 `[listing, ...]`
```json
{"listing_id": 5, "title": "Fresh tomatoes", "crop_name": "Tomato", "farm_name": "Green Acres",
 "farmer_id": 12, "calendar_id": 9, "price_per_kg": 45.5, "available_stock_kg": 120.0,
 "image_url": "https://… (presigned, ~5 min) | legacy url | null",
 "stage_photos": [{"stage": "planting", "stage_label": "Planting", "taken_on": "2026-10-01",
                   "caption": "", "photo_url": "https://…|null"}]}
```
`farmer_id` is null unless the farmer is a verified, non-deleted `Farmer`. Use it as `recipient_id` to start a conversation. `stage` is one of `land_preparation`, `planting`, `growing`, `harvesting`, `packing`; growth photos the Farmer deleted are left out. Photo URLs expire after 300 s and are null when R2 is not configured.

#### GET /api/businesses/delivery-companies/
Movers that can be chosen for a v1/v2 order, ordered by id.
- **Auth:** Buyer JWT (Bearer)
- **Response:** 200 (plain array, not paginated) `[{"company_id": 3, "mover_name": "FastHaul", "business_name": "FastHaul", "manager_id": 77}]`. A Mover is listed only if its Mover Manager is verified, not deleted and has the `Mover_Manager` role, and is not blocked with the Buyer, either way (a [Block](GLOSSARY.md) set from chat, business blocks ticket 02; it is listed again once neither blocks the other). `business_name` is the old key for `mover_name`, kept for older clients; read `mover_name`. `manager_id` can be used as a conversation `recipient_id`.
- **Errors:** 503 `{"detail": "Mover role is not configured."}`.

### Orders (v1 and v2)

These endpoints reserve stock straight away at the Listing price. The newer
[v3 flow](#orders-v3) replaces them with proposals at an Agreed Price; v1/v2
behave as before and never show v3 Orders.

**Order object** (`order_data`), returned by every v1/v2 order endpoint:
```json
{"order_id": 101, "total_payment": 455.0, "delivery_date": "2026-12-20", "order_status": null,
 "reservation_status": "reserved", "created_at": "2026-12-08T03:12:00Z",
 "delivery_company_id": 3, "trip_id": null, "crop_name": "Tomato", "farm_name": "Green Acres",
 "farmer_id": 12, "buyer_id": 42, "delivery_manager_id": 77,
 "items": [{"calendar_id": 9, "quantity_kg": 10.0, "price_per_kg": 45.5}]}
```
- `reservation_status` is `reserved`, `cancelled` or `delivered` (it becomes `delivered` when the Mover's trip is completed). It is the field to use for order state.
- `order_status` is a legacy integer column. No code in this API sets it, so expect `null`.
- `delivery_company_id` (the Mover's id) / `trip_id` are null when no Mover was chosen or no trip has been planned yet. `delivery_manager_id` is null unless the Mover Manager is verified and not deleted.
- `total_payment` = `quantity_kg × price_per_kg`, rounded half-up to 2 decimal places. Each order has exactly one item.

**Order input fields** (shared by V1 and V2):

| field | type | required | rules |
|---|---|---|---|
| listing_id | int | yes | ≥ 1. Must be an available listing (see Listings): on this Buyer's feed, so not a Farmer's blocked with them either way |
| quantity_kg | decimal | yes | max 12 digits, 2 decimal places, ≥ 0.01, ≤ the crop's available stock |
| delivery_date | date/null | no | `YYYY-MM-DD`, not before today (server local date) |
| delivery_company_id | int/null | no | ≥ 1. See requirements below |

**`delivery_company_id` requirements:** when it is set, the Mover must be in the `delivery-companies/` list (not deleted, with a verified, non-deleted Mover Manager, not blocked with the Buyer) and its Mover Manager must not be blocked with the Listing's Farmer either, each either way (business blocks ticket 02); otherwise 400 `{"delivery_company_id": ["Company is not available."]}`. The buyer must also have a non-deleted business with an address, and the listing's calendar must have a pickup address; otherwise 400 `{"delivery_company_id": ["Pickup and business addresses are required."]}`. The buyer's business address becomes the delivery destination, and the Mover gets a delivery assignment plus a `delivery.assigned` notification. When the field is omitted or null, the order has no destination and no Mover.

**Placing an order** reserves stock immediately: the crop's `available_stock_kg` drops by `quantity_kg`. The farmer gets an `order.placed` notification.

#### GET /api/businesses/orders/
The buyer's orders, newest first (`-order_id`). Soft-deleted orders and orders without a reservation are excluded.
- **Auth:** Buyer JWT (Bearer)
- **Pagination:** opt-in `?limit=&offset=`
- **Response:** 200 `[order, ...]` or a paginated envelope.

#### GET /api/businesses/v2/orders/
Identical to `GET orders/` (`OrdersV2View` inherits it).

#### POST /api/businesses/orders/
Place an order (V1, **no idempotency**: a retried request can create a duplicate order).
- **Auth:** Buyer JWT (Bearer)
- **Request:** order input fields (above).
- **Response:** 201 order object.
- **Errors:** 400 `{"listing_id": ["Listing is not available."]}` (also for a Listing of a Farmer blocked with the Buyer either way, as for one that isn't there; business blocks ticket 01), `{"quantity_kg": ["Requested stock is unavailable."]}`, `{"quantity_kg": ["Order total is too large."]}` (total ≥ 10,000,000,000), `{"delivery_date": ["Delivery date cannot be in the past."]}`, the two `delivery_company_id` errors, or field validation. 503 `{"detail": "Mover role is not configured."}` (only when `delivery_company_id` is set). Proposing is a New Commitment (architecture ticket 02), so the same waits as `POST v3/orders/` apply, after field validation and before the listing check: 403 `ratings_pending` while the Buyer has [Ratings Due](#ratings-due-rate-or-skip-first); 409 `{"detail": "Your Payment for an earlier Order is overdue. Pay for it before proposing a new Order.", "code": "payment_overdue"}`; 409 `{"detail": "An earlier Order of yours was closed as Unpaid. Contact Farm to Home before proposing a new Order.", "code": "unpaid_block"}` (the last two new here with ticket 02; v3 always had them). 401.

#### POST /api/businesses/v2/orders/
Place an order with retry safety and duplicate-order protection. **New clients should use this endpoint.**
- **Auth:** Buyer JWT (Bearer)
- **Request:** the order input fields plus:

| field | type | required | rules |
|---|---|---|---|
| idempotency_key | UUID string | yes | generate once per order attempt and reuse it on every retry of that attempt |
| confirm_repeat | bool | no | default `false`. Send `true` only after the user confirms a repeat order |

- **Idempotency contract:**
  - Keys are scoped per buyer. The server stores a SHA-256 **fingerprint** of `listing_id`, `quantity_kg` (as a decimal string), `delivery_date` and `delivery_company_id`. `confirm_repeat` is **not** part of the fingerprint.
  - When the key was already used with the **same** fingerprint, the response is **200** with the *current* state of the original order (it may now be cancelled). No new order is created. This check comes before the past-date, listing, stock and repeat checks, so a late retry still succeeds.
  - When the key was used with a **different** fingerprint: **409** `{"detail": "This request key was already used for a different order.", "code": "request_key_reused"}` (`code` new with mobile-app-asks ticket 04).
  - Requests from the same buyer are serialized (the buyer row is locked), so concurrent retries cannot create two orders.
  - The key is stored only when an order is created. A request that fails (400/409/503) can be retried with the same key.
- **Repeat-order guard** (skipped when `confirm_repeat: true`): when the buyer already has a non-deleted order with a `reserved` reservation for a crop **from the same farm** whose crop type matches (when the new crop has a type, existing crops with the same type or no type match; when it has none, any crop from that farm matches), the response is
  **409** `{"code": "repeat_order_confirmation_required", "detail": "You may already have an active reservation for this crop from this farm. Confirm to place another order.", "order_ids": [97, 88]}`.
  Show the user the existing orders, then resend the **same body and the same `idempotency_key`** with `confirm_repeat: true`. This guard runs after the listing check and before the stock check.
- **Response:** 201 order object (new order), or 200 order object (idempotent replay).
- **Errors:** the same as V1, plus 400 when `idempotency_key` is missing or not a UUID, and the two 409s above. An idempotent replay is answered before the New Commitment waits, as in v3. Tell the 409s apart by `code`: `repeat_order_confirmation_required`, `payment_overdue`, `unpaid_block`, `request_key_reused` (the reused key; it had no `code` before mobile-app-asks ticket 04).

#### POST /api/businesses/orders/{order_id}/cancel/
Cancel the buyer's own order and give the stock back to the crop. Works for V1 and V2 orders.
- **Auth:** Buyer JWT (Bearer)
- **Request:** no body.
- **Rules:** the order must belong to the caller and have a reservation, the reservation must still be `reserved`, and the order must not be on a Mover's trip yet (`trip_id` is null). On success the reserved quantity is added back to `available_stock_kg` (even if the crop has since expired), `reservation_status` becomes `cancelled`, and the farmer, plus the Mover Manager when a Mover was assigned, get an `order.cancelled` notification. The delivery assignment is kept, so `delivery_company_id` stays set. v3 Orders are not cancelled here; the Buyer withdraws them with `v3/orders/{id}/withdraw/`.
- **Response:** 200 order object (`reservation_status: "cancelled"`).
- **Errors:** 404 `{"detail": "Order not found."}` (not yours, or no reservation). 409 `{"detail": "Order cannot be cancelled."}` (already cancelled or delivered). 409 `{"detail": "Order is already assigned to a trip."}`. 409 `{"detail": "Stock cannot be restored automatically."}` (null stock or quantity). 409 `{"detail": "Restored stock would exceed the allowed maximum."}`. The view does not check the order's `deleted_at` (see open questions).

### Orders (v3)

In v3 a Buyer **proposes** an Order at an **Agreed Price** (which may differ
from the Listing price). Nothing is held until the Farmer **accepts** it and
sets the **Pickup Date**. The Buyer **pays on receipt** (ADR 0005), so nothing
is owed on acceptance. A delivered Order is carried by the Farmer or by a
Mover that chose it as an **Open Delivery** (open from acceptance); when it
**arrives** the Buyer is asked to pay through GCash (ticket 40). A **Buyer
Pickup** is paid once the Farmer marks it Picked Up (ticket 39). Paying is the
Buyer's only confirmation of receipt and completes the Order (there is no
separate confirm step, and nothing completes by itself); instead of paying,
the Buyer can report a Problem (short, damaged or wrong produce) while the
Payment is requested and unpaid, even once it is overdue, and Staff settle
what they pay (ticket 44). The Buyer has **24
hours** from the Payment request to pay and is reminded 4 hours before they
run out; after that the Payment is **overdue**: the Buyer gets a Strike and
can't propose new Orders until they pay, and Staff may close the Order as
**Unpaid** (ticket 43), which keeps them from proposing until Staff lift
that block. The Farmer's side is
under [`/api/farmers/v3/orders/`](#get-apifarmersv3orders) and the Mover's
under [`/api/movers/open-deliveries/`](#open-deliveries). Code:
`businesses/orders_v3.py`, `farmers/orders_v3.py`, `businesses/completion.py`,
`businesses/cancellation.py`, `payments/`, `movers/open_deliveries.py`,
`movers/trips_v3.py`, `movers/trips.py`, `movers/releases.py`, and `businesses/order_flow.py`,
through which every status change goes.

All three web portals have v3 screens. The Buyer portal proposes Orders
(with a live quote), pays (a Delivery once it has arrived, a Buyer Pickup
once collected), withdraws, reports problems and answers
the unchosen-Delivery choice. The Farmer portal accepts, declines and marks
Orders picked up or arrived. The Mover portal has Open Deliveries and My
deliveries. Staff browse every Order at `/dashboard/marketplace-orders/all/`.

**Order Status** (`status`):

| Status | Set by | Meaning |
|---|---|---|
| `proposed` | Buyer (`POST v3/orders/`) | Waiting for the Farmer. No stock held. |
| `accepted` | Farmer (`accept/`) | Pickup Date set, stock held (not for a Preorder), Delivery Fee fixed. Nothing is owed yet. A Mover-carried Order is an Open Delivery. |
| `declined` | Farmer (`decline/`) | Ends the Order. |
| `withdrawn` | Buyer (`withdraw/`), from `proposed` or `accepted` | Ends the Order; held stock and any Delivery a Mover chose are released. |
| `lapsed` | System (`process_order_deadlines`), from `accepted` | A Buyer Pickup the Buyer didn't collect within 3 days after its Pickup Date, or, if they switched an unchosen Delivery to Buyer Pickup later than that, within the day of the switch and 3 more (ticket 45). Ends the Order; held stock goes back to the Crop and the Buyer gets an `uncollected_pickup` Strike. Audited as `ORDER_LAPSED` (ticket 37). Nothing was paid, so nothing is owed. Older Orders may show `lapsed` from ticket 10's unpaid lapse. |
| `picked_up` | Mover or Farmer (`picked-up/`) | The produce left the Farm. For a Buyer Pickup, the Buyer collected it and is asked to pay (`payment_requested_at`). |
| `arrived` | Mover or Farmer (`arrived/`, with a photo) | The produce reached the Business, and the Buyer is asked to pay (`payment_requested_at`). They pay, or report a problem within the 24 hours to pay. |
| `completed` | System, when the Buyer's Payment clears (an Arrived Order, or a Picked Up Buyer Pickup); Staff, settling a reported problem at nothing | The Farmer's Payout and the Delivery Fee Payout (to whoever carried it) are sent, less any shortfall Staff put on them. Settled at nothing: no Payment, no Payouts. |
| `cancelled` | Staff (any Order before it is Completed, but not while a Payment started in the last hour is pending at the gateway), the Buyer cancelling an unchosen Delivery (free, no Strike), or the system when that Buyer doesn't answer within 2 days (free, no Strike; audited `ORDER_CANCELLED_UNANSWERED`) | Moves no money: nothing was paid, so nothing is refunded or owed, and whoever carried it is paid nothing. Held stock goes back if cancelled before pickup. Staff decide whether the Buyer gets a Strike (see [Marketplace Orders](#web-pages-dashboard-and-health-check)). |
| `unpaid` | Staff, from `arrived` (or `picked_up` for a Buyer Pickup) once the Payment is overdue (ticket 43) | Ends the Order: the Buyer never paid. It can't be paid any more and nobody is paid. The Buyer can't propose new Orders until Staff lift the block. |

**Who carries it** (`fulfilment`, fixed when the Order is proposed; the one change is a Buyer's switch of an unchosen Delivery to Buyer Pickup with `unchosen-choice/`, which makes it `buyer_pickup` with `delivery_fee` 0 and `distance_km` and `travel_minutes` `null`):
`buyer_pickup` (the Buyer chose Buyer Pickup), `farmer_delivers` (the Listing
says the Farmer delivers and the Buyer chose delivery) or `mover` (a Mover will
carry it).

**Preorders.** A Listing whose Crop has no stock, but whose calendar has an
`expected_quantity_kg` above 0 and both harvesting dates, takes Preorders
(`is_preorder: true`). Preorders on one Crop that are Accepted or further on
(Picked Up, Arrived, Completed or Unpaid) may total at most 80% of the
expected quantity. A Preorder's Pickup Date must fall within the harvesting
window. No stock is taken for a Preorder until the harvest is entered.

**Preorders at harvest.** When the Farmer enters stock for the Crop
(`PATCH /api/farmers/listings/{id}/` with `available_stock_kg`), accepted
Preorders take their quantity from it first, oldest acceptance first; the
response and the Listing show only what is left for ordinary Orders. Each
Preorder is taken once, however often the stock is edited. If the harvest is
smaller than the Preorders, stock goes to 0, the Farmer gets `preorder.short`
and Staff settle the shortfall by hand; a later stock entry finishes the short
Preorders first. A Preorder withdrawn, lapsed or cancelled before pickup
returns what it took.

**Delivery Fee.** For a delivered Order (`fulfilment` other than
`buyer_pickup`) the fee is `base_fee + per_km_rate × distance_km`, using the
smallest [Rate Card](#web-pages-dashboard-and-health-check) band whose maximum
weight fits `quantity_kg`. `distance_km` is the road distance (OpenRouteService,
else OSRM, in the server's `ROUTING_PROVIDERS` order; both route on OpenStreetMap
data; driving) from the Farm's map pin (the Listing calendar's pickup address, else
the Farm's address) to the map pin of the Buyer's first non-deleted Business
with an address. The fee is quoted at proposal and fixed when the Farmer
accepts. Buyer Pickup has no Delivery Fee and no distance lookup. Wherever a
`distance_km` is shown, `route_attribution` is `"© OpenStreetMap contributors"`;
show it next to the distance.

**Travel time and ETA** (capstone ticket 02). The same road route gives a
travel time, `travel_minutes` (whole minutes, rounded up), quoted and stored
with `distance_km` and fixed with it; `null` for a Buyer Pickup, for Orders
quoted before 2026-12-20, and when the routing source sent no time. From it,
every v3 Order (Buyer and Farmer) and every Mover Delivery carries `eta`, an
estimate of when the produce reaches the Business:
```json
{"estimate": true, "arrives_on": "2026-12-23", "arrives_at": null, "travel_minutes": 45}
```
- **Accepted:** the produce leaves on the Pickup Date at a time nobody set, so
  `arrives_on` is the Pickup Date and `arrives_at` is `null`: show "the same
  day as pickup". No clock time is invented.
- **Picked Up:** `arrives_at` = `picked_up_at` + `travel_minutes` (a datetime),
  and `arrives_on` is its Manila date.
- `eta` is `null` otherwise: Proposed, Arrived or later, ended, a Buyer Pickup,
  or no `travel_minutes`. It is never guessed.
- `estimate` is always `true`: label it as an estimate wherever it is shown
  (Delimitation 6). It leaves out loading time, traffic and stops on a Trip.

**Delivery Fee errors** (on `quote/` as `{"detail": "...", "code": "..."}`, on `POST v3/orders/`
as `{"delivery_choice": ["..."], "code": "..."}`). Nothing is ever guessed. The checks run in this order: the weight band, the Farm's map pin, the Business's map pin, then the road route. The `code` beside the message is new with mobile-app-asks ticket 04 (the words and statuses are unchanged); the weight band's refusal has none:

| Status | Message | `code` |
|---|---|---|
| `503` | `Delivery Fee cannot be worked out: Road distance is not configured.` (the server has no road-distance source; see ADR 0006) | `road_distance_unavailable` |
| `503` | `Delivery Fee cannot be worked out: Road distance is unavailable right now.` | `road_distance_unavailable` |
| `400` | `This Farm has no map pin yet, so no Delivery Fee can be worked out. Choose Buyer Pickup, or ask the Farmer to add the pin.` (the Listing calendar's pickup address, else the Farm's address, has no usable pin; capstone ticket 48) | `map_pin_missing` |
| `400` | `Your Business address has no map pin yet, so no Delivery Fee can be worked out. Add it with "Add map pin" in the app, or choose Buyer Pickup.` (see [Map pins](#map-pins-registering-without-one-adding-it-later-capstone-ticket-48)) | `map_pin_missing` |
| `400` | `Delivery Fee cannot be worked out: The address map pin is not valid.` (reserved: a pin that doesn't read as a point is answered by the two rows above first) | `map_pin_invalid` |
| `400` | `Delivery Fee cannot be worked out: No road route was found between these places.` | `no_road_route` |
| `400` | `Orders over <N> kg cannot be delivered; choose Buyer Pickup instead.` (`<N>` is the largest band with thousands separators, `5,000` with the starting Rate Card); with no Rate Card bands at all, `Orders cannot be delivered; choose Buyer Pickup instead.` | none |

**v3 Order object** (`terms_data`; hand-built, so decimals are **numbers**),
returned by every v3 order endpoint for both the Buyer and the Farmer:
```json
{"order_id": 140, "version": 3, "status": "accepted",
 "listing_id": 5, "listing_title": "Fresh tomatoes", "listing_price_per_kg": 45.5,
 "crop_id": 7, "crop_name": "Tomato", "farm_name": "Green Acres",
 "farm_area": {"barangay": "Sumacab Este", "municipality_city": "City of Cabanatuan", "province": "Nueva Ecija"},
 "farmer_name": "Juan Dela Cruz", "farmer_first_name": "Juan",
 "buyer_id": 42, "farmer_id": 12, "is_preorder": false, "fulfilment": "mover",
 "quantity_kg": 100.0, "agreed_price_per_kg": 42.0, "produce_total": 4200.0,
 "distance_km": 30.0, "travel_minutes": 45,
 "eta": {"estimate": true, "arrives_on": "2026-12-20", "arrives_at": null, "travel_minutes": 45},
 "delivery_fee": 715.0, "total": 4915.0,
 "route_attribution": "© OpenStreetMap contributors",
 "pickup_date": "2026-12-20", "proposed_at": "2026-12-15T02:00:00Z",
 "accepted_at": "2026-12-15T03:10:00Z", "decline_reason": null,
 "picked_up_at": null, "arrived_at": null, "has_arrival_photo": false,
 "payment_requested_at": null, "pay_by": null, "payment_overdue_at": null,
 "problem_kind": null, "problem_reported_at": null, "problem_note": null,
 "problem_settled_at": null, "farmer_shortfall": null, "delivery_fee_shortfall": null,
 "completed_at": null, "switched_to_pickup_at": null,
 "freshness": {"harvested_at": "...", "good_until": "2026-12-26", "best_before": "2026-12-27", "days_left": 7, "level": "fresh"},
 "mover": null,
 "history": [{"type": "status", "status": "proposed", "by": "buyer", "at": "2026-12-15T02:00:00Z", "note": null},
             {"type": "status", "status": "accepted", "by": "farmer", "at": "2026-12-15T03:10:00Z", "note": null}]}
```
- `farm_name` is the name of the Farm the Order's Crop grows on, so the Buyer and the Farmer see which Farm each Order comes from; `null` if the Farm has no name (added 2026-12-17, UI refresh ticket 04).
- `farm_area` is where the produce is collected, without the street: `{"barangay", "municipality_city", "province"}` of the Listing calendar's pickup address, else the Farm's address, as on [`v3/listings/`](#get-apibusinessesv3listings). `farmer_name` is the Farmer's first and last name and `farmer_first_name` their first name. Each may be `null` (UI refresh ticket 19).
- `produce_total` = `quantity_kg × agreed_price_per_kg`; `total` = `produce_total + delivery_fee` (the Payment due; for a Buyer Pickup, `produce_total` only), or, once Staff settled a reported problem, the settled amount (ticket 44). `ORDERS.total_payment` holds the same total.
- `payment_requested_at` is when the Buyer was asked to pay once the produce reached them: the Arrived time of a delivered Order (ticket 40), or a Buyer Pickup's Picked Up time (ticket 39). `null` until then.
- `pay_by` (for the Buyer, use the `pay` action's deadline instead: see `actions` below) is `payment_requested_at` + 24 hours while the Buyer is being asked to pay (Arrived, or a Picked Up Buyer Pickup, with no problem waiting for Staff); otherwise `null` (ticket 43). Settling a problem restarts it from the settlement (`payment_requested_at` is reset). The Buyer gets `order.payment_reminder` 4 hours before it.
- `payment_overdue_at` is when the 24 hours ran out without a Payment (the Buyer got a `late_payment` Strike and `order.payment_overdue`; Staff were emailed); `null` before. It stays set after a late Payment. Staff settling a reported problem at an amount above 0 clears it (`null`) and starts a fresh 24 hours to pay.
- `distance_km` and `route_attribution` are `null` and `delivery_fee` is `0` for a Buyer Pickup.
- `travel_minutes` and `eta`: see **Travel time and ETA** above (added 2026-12-20, capstone ticket 02). Switching an unchosen Delivery to Buyer Pickup clears `travel_minutes` with `distance_km`.
- `freshness` is a [Freshness object](#listings-calendars-expenses-and-pricing) or `null` (capstone ticket 01): once stock is held for the Order (accepted, or for a Preorder once the harvest that fills it is entered), the harvest that stock came from, which a later harvest of the same Crop does not change; before that, the Crop's current harvest. Show it as an estimate, not proof of quality.
- `switched_to_pickup_at` is when the Buyer switched an unchosen Delivery to Buyer Pickup (`unchosen-choice/`), else `null`. If that was after the Pickup Date, the Buyer has the day of the switch and the 3 days after it to collect, instead of the 3 days after the Pickup Date.
- There is no `confirm_by` (removed in ticket 41): paying is the confirmation. `problem_kind` (`short`, `damaged` or `wrong`), `problem_reported_at` and `problem_note` are set by `report-problem/`. Once Staff settle it, `problem_settled_at` is set, `total` is what the Buyer now owes, and `farmer_shortfall` / `delivery_fee_shortfall` say how much less the Farmer's Payout and the Delivery Fee Payout are (they add up to the full amount less `total`); all three are `null` until then (ticket 44). The arrival photo's storage key is never returned; use the photo endpoints.
- `mover` is `{"name": "<Mover name>", "user_id": <Mover Manager's user id>, "rating": <the Mover's [rating summary](#ratings-all-roles), information only, or null below 3>}` while a Mover holds the Order's Delivery (`fulfilment: "mover"`, chosen and not released), so the Buyer and Farmer can message them; otherwise `null`.
- `history` lists every status change, oldest first, and, since 2026-12-21 (architecture ticket 03), the switch to Buyer Pickup. Each entry's `type` says which: `"status"` for a change of Order Status, `"switched_to_buyer_pickup"` when the Buyer switched an unchosen Delivery to Buyer Pickup (`unchosen-choice/`; `by` `buyer`, `note` `"No Mover chose the Delivery"`, `at` equal to `switched_to_pickup_at`). A switch changes no Order Status, so its `status` is the one it was made in (`accepted`): leave entries whose `type` is not `"status"` out when working out when a status was reached, and show them by their `type` ("Switched to Buyer Pickup"). Entries written before then are status changes only and carry `type: "status"` too; more types may be added, so show an unknown one by its `note`. `by` is `buyer`, `farmer`, `mover`, `staff` or `system`. `note` holds, for example, the decline reason, `"Paid: Payment fth-order-…"` (completed by the Buyer's Payment), `"Collected by the Buyer"`, `"Not collected within 3 days after the Pickup Date"` or `"Not collected within 3 days after switching to Buyer Pickup"` (lapse, ticket 45) or a cancellation reason. Orders from before ticket 41 may also show a `paid` step (note `"Payment fth-order-…"`, the old pay-first flow) and notes such as `"Not paid within 24 hours"` (lapse), `"Confirmed by the Buyer"` and `"No problem reported within 24 hours"`.
- **Farmer views only** (every `/api/farmers/v3/orders/…` response) add `buyer_record`, the Buyer's record (ticket 48): `{"strikes": 2, "completed_orders": 3}`, the Buyer's Buyer Strikes (any reason, except those Staff removed after a Strike Review) and their v3 Orders in `completed` status (deleted Orders not counted). The Buyer pays on receipt, so the Farmer sees it before accepting. They also add `buyer_name`, the Buyer by their first Business's name (`null` without one), and `buyer_rating`: the Buyer's [rating summary](#ratings-all-roles), or `null` below 3 revealed Ratings (capstone ticket 37). Nothing else about the Buyer is added; `buyer_id` is still there for messaging. These three, `actions` (the Farmer's [Available Actions](#orders-v3), below) and the pooling fields (`open_to_shared_pickup`, `pooling`, below) are on every Farmer v3 Order response.
- **Buyer views only** (`GET v3/orders/`, `GET v3/orders/{id}/`, `report-problem/`, `unchosen-choice/`; not `POST v3/orders/`, `POST v3/orders/batch/` or `withdraw/`, which lack every Buyer-only field below: reload the Order to get them) add `payment`: the Order's current Payment (pending or succeeded), or `null`:
```json
{"payment_id": 9, "status": "pending", "amount": 4915.0, "currency": "PHP", "method": "gcash",
 "checkout_url": "https://checkout.xendit.co/…", "paid_at": null}
```
`checkout_url` is set only while the Payment is `pending`.
- **Buyer views only** also add `withdraw_free_until` (ISO datetime or `null`): for an Accepted Order, the moment from which [`withdraw/`](#post-apibusinessesv3ordersorder_idwithdraw) records a Buyer Strike (24 hours before the start of the Pickup Date); `null` in any other status (a Proposed Order is free to withdraw). Use the `withdraw` action's `free_until` deadline instead (see `actions` below).
- **Buyer views only** also add `consolidated_with` (whole number, capstone ticket 10): how many other Orders this one travels with to the same drop-off area. While it is an Open Delivery, the other Deliveries of its [Consolidation Group](#get-apimoversopen-deliveriesgroups); once a Mover chose the group together, the others of that choice the Mover still carries. `0` when it is in no group, was chosen on its own, or is not carried by a Mover. A count only: never whose Orders.
- **Buyer views only** also add `unchosen_choice_open` (boolean): `true` while the Buyer may answer [`unchosen-choice/`](#post-apibusinessesv3ordersorder_idunchosen-choice), that is, the Order is an Accepted Mover Delivery, the Pickup Date offer was made, and no Mover holds it; and `unchosen_choice_until` (datetime or `null`): while the choice is open, when it closes (2 days after the offer). Unanswered by then, the Order is cancelled for the Buyer, free and with no Strike. (Use the `unchosen_choice` action instead: see `actions`, next.)
- **`actions`: the viewer's Available Actions** (added 2026-12-21, architecture ticket 01). Every Buyer and Farmer v3 Order response that carries the Buyer-only or Farmer-only fields, every Mover Delivery (Open, in a [Consolidation Group](#get-apimoversopen-deliveriesgroups), or chosen) and the Staff Order page carry the list of what the viewer may do with the Order **now**. It comes from the server's one Order policy (`businesses/order_policy.py`), the same rule the endpoints refuse by, so a button drawn from it never meets a 409 the screen didn't expect. Draw the list; keep no rules of your own.
  ```json
  "actions": [
    {"action": "pay", "available": true, "reason": null,
     "deadline": {"kind": "pay_by", "at": "2026-12-17T08:00:00Z"},
     "consequence": {"code": "late_strike", "text": "Not paid by 2026-12-17 16:00, it gives you a Strike."}},
    {"action": "report_problem", "available": false,
     "reason": {"code": "payment_in_progress", "text": "Your Payment for this Order is in progress. Report a problem only if it fails."},
     "deadline": null, "consequence": null},
    {"action": "photo", "available": true, "reason": null, "deadline": null, "consequence": null}]
  ```
  - `action`, in screen order for the viewer:

    | Viewer | Actions (the endpoint each stands for) |
    |---|---|
    | Buyer | `withdraw` ([`withdraw/`](#post-apibusinessesv3ordersorder_idwithdraw)), `unchosen_choice` ([`unchosen-choice/`](#post-apibusinessesv3ordersorder_idunchosen-choice)), `collect` (no endpoint: an Accepted Buyer Pickup the Buyer collects at the Farm, with its collect-by deadline), `pay` (`pay/`), `report_problem` ([`report-problem/`](#post-apibusinessesv3ordersorder_idreport-problem)), `photo` (`photo/`) |
    | Farmer | `accept`, `decline`, `picked_up` (an Order the Farmer delivers), `collected` (a Buyer Pickup: `picked-up/`), `arrived`, `photo` |
    | Mover | `choose` ([`choose/`](#post-apimoversopen-deliveriesorder_idchoose)), `add_to_trip` ([`v3/trips/`](#post-apimoversv3trips)), `picked_up`, `arrived`, `give_back` ([`release/`](#post-apimoversv3deliveriesorder_idrelease)), `photo` |
    | Staff (web only) | `settle_problem`, `lift_block`, `close_unpaid`, `record_no_show`, `cancel` |
  - `available`: `true` when it can be done now. `false` when it is out of reach only **for now**; then `reason` says why: `{"code", "text"}`, the text being the message the endpoint answers with. Codes: `payment_in_progress` (the Buyer started a Payment in the last hour: Report a problem, and Staff's Cancel and Close as Unpaid, wait for it to clear or fail), `ratings_due` (a Mover's `choose` and `add_to_trip` while it has [Ratings Due](#ratings-due-rate-or-skip-first)), `payment_overdue` (reserved for New Commitments; no per-Order action uses it yet). Draw it off, with the text. An action that can't be done at all (a Completed Order can't be withdrawn) is **left out**, not sent as `false`.
  - `deadline`: `null`, or `{"kind", "at"}` (ISO datetime): `pay_by` (when the 24 hours to pay run out), `free_until` (from when withdrawing, or giving a Delivery back, gives a Strike: 24 hours before the start of the Pickup Date, in Manila), `collect_by` (when an uncollected Buyer Pickup lapses: the start of the 4th day, in Manila, after the Pickup Date or a later switch to Buyer Pickup; so the last day to collect is the day before), `choice_until` (when the unchosen-Delivery choice closes).
  - `consequence`: `null`, or `{"code", "text"}`: what happens from `deadline.at`, in words ready to show (times are Manila times). `strike` (withdraw, give back), `late_strike` (pay, until the Payment is overdue), `lapses` (collect, collected), `cancelled` (the unchosen choice, unanswered).
  - The Buyer-only hints `withdraw_free_until`, `unchosen_choice_open`, `unchosen_choice_until` and `pay_by` stay, unchanged, for the mobile app; **use `actions` instead** in new code (the `withdraw`, `unchosen_choice` and `pay` actions carry the same times).

#### GET /api/businesses/v3/listings/
Listings a Buyer can order from in v3, ordered by `listing_id` unless filtered or sorted (capstone ticket 06). Includes Preorder Listings, which never appear in the v1 `listings/` feed.
- **Auth:** Buyer JWT (Bearer)
- **Pagination:** opt-in `?limit=&offset=`; `count` counts the filtered list and `next`/`previous` keep the filters.
- **Filter (server side):** as `listings/`, except that a Crop with no stock is included when its calendar has an expected quantity above 0 and both harvesting dates. As there, a Farmer blocked with the Buyer either way is left out, and `count` doesn't count them (business blocks ticket 01).
- **Query (all optional, combined with AND; an empty value counts as not sent; code: `businesses/listing_filters.py`):**

  | Parameter | Keeps Listings whose… |
  |---|---|
  | `category` | crop type's Produce Category is this one: the key of an active category from [`v3/produce-categories/`](#get-apibusinessesv3produce-categories) (`fruit`, `vegetable`, `grain`, `legume`, `nut` and any Staff added). A retired category is refused like an unknown one |
  | `crop_type_id` | crop type is this one (the `crop_type_id` each Listing item gives) |
  | `province` | produce is collected in this Region III province (where `farm_area` says: the calendar's pickup address, else the Farm's). The catalogue's names, as the registration address picker spells them; case is ignored |
  | `municipality_city` | produce is collected in this Region III city or municipality; with `province`, the town must be one of that province's |
  | `kind` | `available`: the Crop has stock to order now; `preorder`: a Preorder Listing |
  | `min_kg` | stock (`available_stock_kg`), or for a Preorder Listing the Preorder kg still open (`preorder_available_kg`), is at least this |
  | `max_price` | Listing price (`price_per_kg`) is at most this. The Buyer may still propose another Agreed Price |
  | `harvest_from`, `harvest_to` | **Preorder Listings only** (Listings with stock are left out): the harvesting window overlaps the range, that is `harvesting_end` is on or after `harvest_from` and `harvesting_start` on or before `harvest_to` (`YYYY-MM-DD`) |
  | `freshness` | `fresh` (the only value): the current harvest's [Freshness](#listings-calendars-expenses-and-pricing) `level` is `fresh`. An estimate, not proof of quality; a Listing with no Freshness is left out |

  `sort` is one of `price` (lowest Listing price first), `-price` (highest first), `newest` (the latest listed first) and `harvest` (ready soonest: Listings with stock first, the latest harvest first, then Preorder Listings by `harvesting_start`). Ties go by `listing_id` (`newest`: the latest first).

  Kg and prices are numbers of 0 or more with up to 2 decimal places.
- **Response:** 200 `[listing, ...]`: the `listings/` fields plus:

| field | meaning |
|---|---|
| `crop_type_id`, `category` | the crop type and its Produce Category's key (or `null`), as the filters take them (capstone ticket 06) |
| `category_name` | the Produce Category's name as Staff keep it, for example `"Vegetable"`, or `null` (capstone ticket 25) |
| `is_preorder` | `true` when the Crop has no stock and the Listing takes Preorders |
| `farmer_delivers` | `true` when the Farmer carries delivered Orders |
| `expected_quantity_kg` | calendar's expected harvest, or `null` |
| `preorder_available_kg` | Preorder kg still available (80% of the expected quantity minus accepted Preorders); `null` when not a Preorder Listing |
| `harvesting_start`, `harvesting_end` | the harvesting window (`YYYY-MM-DD` or `null`) |
| `farm_area` | where the produce is collected, without the street: `{"barangay", "municipality_city", "province"}` of the Listing calendar's pickup address, else the Farm's address; `null` when neither has one (added 2026-12-18, UI refresh ticket 08) |
| `freshness` | the Crop's current harvest as a [Freshness object](#listings-calendars-expenses-and-pricing), or `null`; a Crop past its last good day (`good_until`) is left out of the feed (capstone tickets 01, 23) |
| `regional_season` | Preorder Listings only: the season of the crop type's Regional Crop Calendar whose harvest or availability months include the month the Listing's harvest starts, in the shape of a `seasons` item of [`crop-types/{id}/calendar/`](#get-apifarmerscrop-typescrop_type_idcalendar); show its `availability` and say it is a typical season, not a guarantee of the harvest. `null` for other Listings or when no season matches (capstone ticket 08) |
| `farmer_rating` | The Farmer's [rating summary](#ratings-all-roles) (average, count and latest approved comments), or `null` below 3 revealed Ratings (capstone ticket 37) |

- **Errors:** `400` naming each refused filter, never an empty list for a value that names nothing: for example `{"category": ["\"meat\" is not a valid choice."]}`, `{"crop_type_id": ["No crop type has this id."]}` (also for a Farmer's Proposed Crop Type that Staff have not approved, ticket 43), `{"province": ["Not a Region III province."]}`, `{"municipality_city": ["Not a Region III city or municipality."]}` (or `"Not a city or municipality of Tarlac."` with `province=Tarlac`), `{"harvest_to": ["Must not be before harvest_from."]}`, or with `kind=available`, `{"harvest_from": ["Listings with stock have no harvest ahead: harvest dates are for Preorders."]}`. `400` bad pagination. 401.

#### GET /api/businesses/v3/produce-categories/
Every active **Produce Category**, by name, for the `category` filter of [`v3/listings/`](#get-apibusinessesv3listings) (capstone ticket 25). Staff keep the list: fruit, vegetable, grain, legume and nut ("Nuts", capstone ticket 44) are seeded and Staff may add, rename or retire one, so build the filter from this and never hard-code it.
- **Auth:** Buyer JWT (Bearer)
- **Response:** `200` `[{"category": "fruit", "category_name": "Fruit"}, {"category": "grain", "category_name": "Grain"}, …]`. Not paginated. `category` is the key the filter takes and never changes; `category_name` may change when Staff rename it. A retired category is left out.
- **Errors:** `401`.

#### GET /api/businesses/farmers/{farmer_id}/
A Farmer's profile for Buyers (mobile-app-asks ticket 03): the page the app opens from a Listing's `farmer_id`.
- **Auth:** Buyer JWT (Bearer)
- **Path:** `farmer_id` is the `farmer_id` of a `v3/listings/` (or `listings/`) item: the Farmer's user id, sent only for an active, Verified Farmer.
- **Response:** 200 (not paginated)
```json
{"farmer_id": 9, "name": "Ana Dela Cruz", "verified": true,
 "farms": [{"farm_name": "Dela Cruz Farm", "barangay": "Sto. Rosario",
            "municipality_city": "Angeles City", "province": "Pampanga"}],
 "farmer_rating": null,
 "listings": [<v3 listing item>, ...]}
```

| field | meaning |
|---|---|
| `name` | the Farmer's [Party name](GLOSSARY.md), the short form because the page names the Farms: first and last name, else their first Farm's name, else `"the Farmer"`. Never a username |
| `verified` | always `true`: only a Verified Farmer has a profile |
| `farms` | the Farmer's Farms (not removed), oldest first, by name and place only; a Farm with no address has `null` places |
| `farmer_rating` | the same as each Listing's `farmer_rating`: the [rating summary](#ratings-all-roles), or `null` below 3 revealed Ratings |
| `listings` | the Farmer's active Listings exactly as [`v3/listings/`](#get-apibusinessesv3listings) sends them, by `listing_id`, including Preorder Listings |

  It never carries a phone number, email, street, house number, map pin or GPS coordinates.
- **Errors:** 401. 404 `{"detail": "Farmer not found."}` when the id is not an active, Verified Farmer's (removed, not verified or rejected, or another role), and the same 404 for a Farmer blocked with the Buyer either way, so an old link opens as if the Farmer weren't there (business blocks ticket 01).

#### GET /api/businesses/v3/listings/{listing_id}/quote/
The full price of a quantity before proposing: produce at the Agreed Price plus the Delivery Fee.
- **Auth:** Buyer JWT (Bearer)
- **Query:**

| param | type | required | rules |
|---|---|---|---|
| quantity_kg | decimal | yes | ≥ 0.01, max 12 digits, 2 decimal places |
| agreed_price_per_kg | decimal | no | ≥ 0; defaults to the Listing price |
| delivery_choice | string | no | `delivery` (default) or `buyer_pickup` |

- **Response:** 200 (decimals are numbers)
```json
{"listing_id": 5, "quantity_kg": 100.0, "agreed_price_per_kg": 42.0, "fulfilment": "mover",
 "produce_total": 4200.0, "distance_km": 30.0, "travel_minutes": 45,
 "delivery_fee": 715.0, "total": 4915.0,
 "route_attribution": "© OpenStreetMap contributors"}
```
The quote does not check stock or Preorder room; proposing does. `travel_minutes` is the road travel time (ticket 02), `null` for a Buyer Pickup or when the source gave none.
- **Errors:** 400 query validation. 400/503 Delivery Fee errors (table above, as `{"detail": "...", "code": "..."}`). 401. 404 `{"detail": "No MarketplaceListing matches the given query."}` when the Listing is not in the v3 feed, including this Buyer's not having it because its Farmer is blocked with them either way (business blocks ticket 01).

#### GET /api/businesses/v3/orders/
The Buyer's v3 Orders, newest first (`-order_id`). v1/v2 orders are not included.
- **Auth:** Buyer JWT (Bearer)
- **Query:** `status` (optional, one of the statuses above; an unknown value returns an empty list). Opt-in `?limit=&offset=`.
- **Response:** 200 `[v3 order, ...]` or a paginated envelope.

#### POST /api/businesses/v3/orders/
Propose an Order. It starts **Proposed**, holds no stock, and the Farmer gets an `order.proposed` notification.
- **Auth:** Buyer JWT (Bearer)
- **Request:**

| field | type | required | rules |
|---|---|---|---|
| listing_id | int | yes | ≥ 1; a Listing in this Buyer's v3 feed (so not a Farmer's blocked with them either way) |
| quantity_kg | decimal | yes | ≥ 0.01, max 12 digits, 2 decimal places; at most the Crop's stock, or for a Preorder the Preorder room |
| agreed_price_per_kg | decimal | yes | ≥ 0, max 12 digits, 2 decimal places; may differ from the Listing price |
| idempotency_key | UUID string | yes | generate once per proposal and reuse it on every retry |
| delivery_choice | string | no | `delivery` (default) or `buyer_pickup` |

- **Idempotency:** keys are scoped per Buyer and stored with a SHA-256 fingerprint of `listing_id`, `quantity_kg`, `agreed_price_per_kg` and `delivery_choice`. The same key with the same payload returns **200** with the current state of the first Order, even if the Listing has since left the v3 feed; the same key with a different payload gives **409**. The key is stored only when an Order is created. The whole proposal is one transaction that locks the Buyer's row first, so two retries at the same moment cannot both create an Order.
- **Response:** 201 v3 order object (new), or 200 (idempotent replay).
- **Errors:** 400 field validation (`idempotency_key` must be a UUID, `delivery_choice` a valid choice). 400 `{"listing_id": ["Listing is not available."]}`, also for a Listing of a Farmer blocked with the Buyer either way (business blocks ticket 01: the same answer as for a Listing that isn't there; a replay of a proposal made before the block still gets its Order, and Orders already made carry on). 400 `{"listing_id": ["You cannot order from your own Listing."]}`. 400 `{"quantity_kg": ["The Listing does not have that much stock."]}`. 400 `{"quantity_kg": ["Preorders on this Crop are limited to 80% of the expected harvest; that much is not available."]}`. 400 `{"quantity_kg": ["Order total is too large."]}` (total ≥ 10,000,000,000). 400/503 Delivery Fee errors (table above, under `delivery_choice`, with their `code` beside it). 409 `{"detail": "This request key was already used for a different order.", "code": "request_key_reused"}` (`code` new with mobile-app-asks ticket 04: make a new key). Proposing is a New Commitment (architecture ticket 02): after field validation and an idempotent replay (a replay of a proposal already made still gets its Order), it waits with, in this order, 403 `{"code": "ratings_pending", …}` while the Buyer has [Ratings Due](#ratings-due-rate-or-skip-first); 409 `{"detail": "Your Payment for an earlier Order is overdue. Pay for it before proposing a new Order.", "code": "payment_overdue"}` while one of the Buyer's Orders is unpaid 24 hours after its Payment request (ticket 43; paying it lifts this); 409 `{"detail": "An earlier Order of yours was closed as Unpaid. Contact Farm to Home before proposing a new Order.", "code": "unpaid_block"}` once Staff closed such an Order as Unpaid, until Staff lift the block. The `code` on the two 409s is new with ticket 02; status and message are unchanged. 401.

#### POST /api/businesses/v3/orders/batch/
Propose several Orders together, possibly from different Farms (capstone ticket 07; the paper's Bulk Buyer 2). Each item is exactly the body of `POST v3/orders/` and becomes its own v3 Order; each Farmer then accepts or declines their own, and nothing else links the Orders.
- **Auth:** Buyer JWT (Bearer)
- **Request:** `{"items": [<item>, ...]}`, 1 to 20 items, each with its own `idempotency_key` (400 `{"items": ["Give each item its own idempotency_key."]}` otherwise).
- **All or nothing:** the items are proposed in order in one transaction, with the same checks as a single proposal (stock or Preorder room, the Listing, the Delivery Fee, the Overdue and Unpaid blocks); an item on a Listing of a Farmer blocked with the Buyer either way fails with `{"listing_id": ["Listing is not available."]}`, as for a Listing that isn't there. If any item fails, no Order is kept, no idempotency key is used up and no Farmer is told; the answer reports every item's error in its place.
- **Idempotency:** per item, as for `POST v3/orders/`. Sending the same items again returns the same Orders with **200**; an item's key reused with other terms is refused (409) for that item.
- **Response:** **201** (200 when every item was a replay)
```json
{"orders": [<v3 order object>, <v3 order object>], "total": 2865.0}
```
  `orders` are in the order of `items`; `total` adds up each Order's `total` (produce plus Delivery Fee), which the Buyer pays Order by Order as each one reaches them.
- **Errors:** 400 field validation, item by item: `{"items": [{}, {"quantity_kg": ["Ensure this value is greater than or equal to 0.01."]}]}`. When items fail their checks: `{"detail": "No Order was proposed. Fix the items marked and send them again.", "items": [{}, {"quantity_kg": ["The Listing does not have that much stock."]}]}`, where `{}` is an item that would have gone through and each failed item has the error `POST v3/orders/` gives (`{"field": ["message"]}` or `{"detail": "message"}`). When every item fails for the same reason (the Overdue or Unpaid block, say), `detail` is that message, and for a block the body also has its `code` (`{"detail": "Your Payment for an earlier Order is overdue. …", "code": "payment_overdue", "items": [{"detail": "…", "code": "payment_overdue"}, …]}`; each item stopped by a block carries the `code` too, new with architecture ticket 02). The same goes for the [codes beside words the app matches](#errors) (mobile-app-asks ticket 04): an item refused for a map pin, the road or a reused key carries its `code` (`{"delivery_choice": ["…"], "code": "map_pin_missing"}`, `{"detail": "…", "code": "request_key_reused"}`), and so does the body when every item failed with the same message. The status is the failed items' own status when they share one (400, 409 for the blocks and reused keys, 503 when road distance is unavailable), else 400. 403 `ratings_pending` while the Buyer has Ratings Due: the whole batch, answered as for `POST v3/orders/` (after field validation and any item that is an idempotent replay). 401.

#### GET /api/businesses/v3/orders/{order_id}/
One of the Buyer's v3 Orders, with its full status history.
- **Auth:** Buyer JWT (Bearer)
- **Response:** 200 v3 order object.
- **Errors:** 401. 404 `{"detail": "No OrderTerms matches the given query."}` (not yours, not a v3 Order, or deleted).

#### POST /api/businesses/v3/orders/{order_id}/withdraw/
Withdraw a Proposed or Accepted Order (anything before Picked Up). Held stock goes back to the Crop and the Farmer gets an `order.withdrawn` notification.
- **Auth:** Buyer JWT (Bearer)
- **Request:** no body.
- **Response:** 200 v3 order object (`status: "withdrawn"`) plus `"strike": true/false`.
- **Effect:** held stock goes back to the Crop. A Delivery a Mover already chose is released (and leaves its Trip); that Mover gets `order.withdrawn` too. Audited as `ORDER_WITHDRAWN_BY_BUYER` (ticket 37).
- **Strike (ticket 42):** withdrawing is free while the Order is Proposed, and once Accepted until **24 hours before the start of the Pickup Date** (midnight in the server's `TIME_ZONE`, Asia/Manila). Later, it records a **Buyer Strike** (`late_withdrawal`) and the response says `"strike": true`. The Buyer's order object gives the cut-off as `withdraw_free_until`.
- **Errors:** 401. 404 `{"detail": "Order not found."}`. 409 `{"detail": "Only a Proposed or Accepted Order can be withdrawn."}` (already declined, withdrawn, lapsed, Picked Up or further on).

#### POST /api/businesses/v3/orders/{order_id}/pay/
Start **one GCash Payment** for an **Arrived** delivered Order (ticket 40) or a **Picked Up Buyer Pickup** (ticket 39), and only then: the full `total` (produce at the Agreed Price plus the Delivery Fee; produce only for a Buyer Pickup). Paying is the Buyer's confirmation of receipt. Send the Buyer to `checkout_url`; the Order becomes **Completed** only when the gateway confirms the Payment through the [webhook](#payments-webhook-apipayments), and the Farmer's Payout and the Delivery Fee Payout (to whoever carried it) go out then.
- **Auth:** Buyer JWT (Bearer)
- **Request:** no body.
- **Response:** **201** payment object (above) with `status: "pending"` and `checkout_url`. Calling again while that Payment is still pending, has a `checkout_url` and is for the same amount returns **the same Payment with 200**; no second charge is made. Otherwise (the amount changed, say after Staff settled a reported problem, or the earlier Payment never reached the gateway) that one is marked failed and a new one is started (**201**). After a failed Payment, calling again starts a new one.
- **Return address:** after paying, the gateway sends the Buyer to the Buyer web dashboard with `?payment=success&order=<id>` or `?payment=failed&order=<id>`. The server's `PAYMENT_RETURN_URL` setting replaces the dashboard address (for example with a mobile deep link); the same two parameters are appended.
- **Errors:** 401. 404 `{"detail": "Order not found."}` (not yours). 409 `{"detail": "This Order is already paid."}`; 409 `{"detail": "A delivered Order is paid once it has arrived."}`; 409 `{"detail": "You reported a problem with this Order; Staff will settle it before you pay."}`; 409 `{"detail": "A Buyer Pickup is paid once you have collected it and the Farmer has marked it Picked Up."}`; 409 `{"detail": "Staff closed this Order as Unpaid; it can no longer be paid."}`. An overdue Order (past `pay_by`) can still be paid, and paying completes it as usual. 502 `{"detail": "The payment gateway refused the request."}` / `"The payment gateway is unavailable."` / `"The payment gateway gave no checkout page."` (the Payment is marked failed; try again). 503 `{"detail": "Payments are not configured."}`, or `"Live payments are switched off. …"` when a live Xendit key is set without `PAYMENTS_LIVE_MODE`, or `"Fake GCash only runs with DEBUG on."`, or `"Unknown payment gateway '<name>'."` (a `PAYMENTS_GATEWAY` the server doesn't know). The 503 checks run before the Order is looked up.

#### GET /api/businesses/v3/orders/{order_id}/arrival-photo/
A short-lived (5 minute) link to the photo taken when the Order arrived.
- **Auth:** Buyer JWT (Bearer)
- **Response:** 200 `{"url": "https://…"}`.
- **Errors:** 401. 404 `{"detail": "No OrderTerms matches the given query."}` (not yours) or 404 `{"detail": "No arrival photo yet."}`. 503 `{"detail": "Photo storage is unavailable."}`.

#### POST /api/businesses/v3/orders/{order_id}/report-problem/
Instead of paying, report a Problem, short, damaged or wrong produce, on an Order you are asked to pay for and haven't paid (Arrived, or a Picked Up Buyer Pickup), even once the 24 hours to pay have run out (ticket 44; a `late_payment` Strike already given stays). The Order keeps its status, the 24 hours stop (`pay_by` is `null`, `pay/` answers 409, no reminder or overdue Strike) and it waits for Staff. The Farmer and whoever carried it get `order.problem`. Staff then settle it: what you owe (from the full amount to nothing) and which Payout bears the shortfall. You get `order.problem_settled` and a fresh 24 hours to pay the settled amount (`total`); settled at nothing, the Order is Completed with nothing to pay. One report per Order.
- **Auth:** Buyer JWT (Bearer)
- **Request:** `kind` (required: `short`, `damaged` or `wrong`), `note` (string, required, 1–1000 characters).
- **Response:** 200 v3 order object with `payment` (`problem_kind`, `problem_reported_at` and `problem_note` set).
- **Errors:** 400 `{"kind": [...]}` / `{"note": [...]}`. 401. 404 `{"detail": "Order not found."}`. 409 `{"detail": "A problem was already reported for this Order."}`. 409 `{"detail": "You can report a problem once you are asked to pay for the Order."}`. 409 `{"detail": "Your Payment for this Order is in progress. Report a problem only if it fails."}` (a Payment started in the last hour is pending).

#### POST /api/businesses/v3/orders/{order_id}/unchosen-choice/
The Buyer's answer when no Mover chose an Accepted Delivery by its Pickup Date. Nothing has been paid yet (ADR 0005), so neither choice moves money (ticket 45). On that date `process_order_deadlines` sends the Buyer a `delivery.unchosen` notification (once per Order; the Farmer gets one too) and the Delivery leaves the Open Deliveries; this endpoint answers it. Unanswered 2 days after the offer (`unchosen_choice_until`), the Order is cancelled for the Buyer: by `system`, free, no Strike, stock returned, `order.cancelled` to the Buyer and Farmer.
- **Auth:** Buyer JWT (Bearer)
- **Request:** `choice` (required): `"cancel"` or `"buyer_pickup"`. (`"refund"`, its name before ticket 45, is now refused with 400.)
  - **`buyer_pickup`:** the Order becomes a Buyer Pickup (`fulfilment: "buyer_pickup"`, `delivery_fee: 0`, `distance_km: null`), so the Buyer no longer owes the Delivery Fee, and it leaves the Open Deliveries. Audited as `ORDER_SWITCHED_TO_BUYER_PICKUP` (ticket 37). The Buyer and the Farmer get `delivery.unchosen`: the Buyer is told to collect it within 3 days and that the Delivery Fee is no longer owed, and the Farmer is told to mark it Picked Up when the Buyer comes, which asks the Buyer to pay for the produce (ticket 39). It lapses with a Strike if not collected within 3 days after its Pickup Date or the day of the switch, whichever is later, so a late switch never lapses at once.
  - **`cancel`:** the Order is **Cancelled** (by `buyer`, note `"No Mover chose the Delivery; the Buyer cancelled it"`); held stock goes back to the Crop and the Buyer and Farmer get `order.cancelled`. It is free: no Strike, as it isn't the Buyer's fault. Audited as `ORDER_CANCELLED_BY_BUYER` (ticket 37). Nothing is refunded and the Farmer owes nothing, as nothing was paid.
- **Response:** 200 v3 order object with `payment`.
- **Errors:** 400 `{"choice": [...]}`. 401. 404 `{"detail": "Order not found."}`. 409 `{"detail": "This Order has no cancel or Buyer Pickup choice."}` (no offer was made, or the Order is not an Accepted Mover Delivery). 409 `{"detail": "A Mover has since chosen this Delivery."}`.

---

---

## Mover API (`/api/movers/`)

Routes: `movers/api_urls.py`. Views: `movers/views.py` (V1 register, verify-code), `movers/registration_v2.py` (V2), `movers/operations.py` (vehicles, Drivers, v1/v2 deliveries, trips), `movers/open_deliveries.py` (Open Deliveries, chosen Deliveries), `movers/trips_v3.py` (v3 Trips, Picked Up, Arrived, release), `movers/trips.py` (the Trip module: planning both kinds of Trip, and how a Trip follows its Deliveries), `shared/payout_numbers.py` (Payout number), `shared/account_api.py` (login, refresh, logout, me, code-requests), `shared/account_documents.py` (V2 document logic).

**`/api/logistics/` is a deprecated alias.** Every route below also answers under `/api/logistics/` with the same view, token and throttle counters. Those responses add `Deprecation: true` and `Link: </api/movers/...>; rel="successor-version"` (`shared/middleware.py`). Use `/api/movers/` in new code.

**Mover-specific notes** (the general [Conventions](#conventions) also apply)

- **Mover JWT (Bearer):** `Authorization: Bearer <access>`. `MoverAuthentication` accepts a token only if its user still exists, is not soft-deleted, has `is_verified = 1`, has role `Mover_Manager`, and the token's `password_version` claim matches the current password hash. Changing the password (see `PATCH /me/`) invalidates every token already issued for that account. A missing or invalid token gets `401 {"detail": "..."}`.
- **Token lifetimes** (`SIMPLE_JWT`): access 15 min, refresh 7 days. Refresh rotates, and the old refresh token is revoked.
- **Validation errors** (DRF): `400` with `{"field": ["message"], ...}`. Nested errors are nested, for example `{"vehicle": {"body_type": ["..."]}}`.
- **Throttles:** an exceeded limit returns `429 {"detail": "Request was throttled. Expected available in N seconds."}` (DRF default). The `*_ip`/`*_account` rates come from `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`, each overridable by an env var: `login_ip` 100/h (`THROTTLE_LOGIN_IP`), `login_account` 10/h, `code_ip` 60/h, `code_account` 10/h, `refresh_ip` 600/h, `register_ip` 20/h. Account throttles are keyed on a body field (`username`, or `phone_number` then `username` for `code_account`), lowercased. The V2 scopes `movers_register_v2` (20/h) and `movers_upload_v2` (60/h) are hard-coded per IP and env vars cannot change them.
- **Mover scoping:** every operations endpoint (vehicles, Drivers, deliveries, Open Deliveries, trips, Strikes) first loads the caller's non-deleted `Mover`. If it has none, the response is `404`. `payout-number/` and `payouts/` belong to the Mover Manager's Account and need no Mover. Objects belonging to another Mover also return `404`.
- **Opt-in pagination** (`shared/pagination.py`), on the list endpoints marked below. Without `?limit=` the response is a plain JSON array. With `?limit=N` (1–100) and optional `?offset=M` (≥0) the response is `{"count", "limit", "offset", "next", "previous", "results": [...]}`. A bad `limit`/`offset` returns `400 {"limit": "Must be a whole number from 1 to 100."}` / `{"offset": "Must be a whole number of 0 or more."}`.
- **Number formats in responses:** vehicle capacities come from a DRF `DecimalField` and are **strings** (`"1000.00"`). `quantity_kg` and `weight_utilization_pct` are raw Decimals that DRF's JSON encoder writes as **numbers**. Datetimes are ISO 8601 with an offset (see the top of this guide). Dates are `YYYY-MM-DD`.

**Address object** (`AddressInputSerializer`, used in registration):

| field | type | required | rules |
|---|---|---|---|
| street_address | string | no | max 255; the house number and street, may be missing, blank or spaces and is then stored as `""` (capstone ticket 46) |
| barangay | string | yes | max 255 |
| municipality_city | string | yes | max 255 |
| province | string | yes | max 255 |
| postal_code | string | yes | max 20 |
| country | string | no | max 255, defaults to `"Philippines"` |
| gps_coordinates | string | no (V1) / **yes (V2)**, unless `no_pin` | max 255; `"lat,lng"` |
| no_pin | boolean | no | `true`: no map pin, said explicitly (capstone ticket 48, see "Map pins") |

V2 additionally runs `check_address` (`farmers/web_views.py`) on each address. It requires non-blank `gps_coordinates`, unless the address says `no_pin: true`. The province, city and barangay must exist in the Region III catalogue and match the pin's point-in-polygon lookup. The country must be Philippines. The postal code must equal the catalogue code for the city, or be 4 digits if the catalogue has none. On failure the response is `400 {"personal_address": ["<message>"]}` (or `company_address`).

**Address output** (deliveries): `{street_address, barangay, municipality_city, province, postal_code, country, gps_coordinates}` or `null`. `street_address` is `""` when the house number and street were left out (capstone ticket 46; `null` on some older addresses), so join only the parts that are set.

### Account and tokens

#### POST /api/movers/login/
Exchanges username and password for a JWT pair.
- **Auth:** None
- **Throttle:** `login_ip`, `login_account`
- **Request:**

| field | type | required | rules |
|---|---|---|---|
| username | string | yes | max 150 |
| password | string | yes | not trimmed |

- **Response:** `200 {"access": "<jwt>", "refresh": "<jwt>"}`
- **Errors:** `400` missing fields. `401 {"detail": "Invalid username or password."}` (also for soft-deleted users). `403 {"detail": "This account cannot log in here.", "code": "cannot_log_in_here"}` when the account is not verified or its role is not `Mover_Manager` (`code` new with mobile-app-asks ticket 04). `429`.

#### POST /api/movers/token/refresh/
Rotates a refresh token: the old one is revoked and a new pair is returned.
- **Auth:** None (the refresh token is in the body)
- **Throttle:** `refresh_ip`
- **Request:** `refresh` (string, required)
- **Response:** `200 {"access": "...", "refresh": "..."}`. Store the new refresh token, because the old one no longer works.
- **Errors:** `400` field missing. `401 {"detail": "A valid refresh token is required."}` for an expired, revoked or malformed token, an account that is no longer active/verified/Mover_Manager, or a password changed since the token was issued. `429`.

#### POST /api/movers/logout/
Revokes the given refresh token.
- **Auth:** Mover JWT (Bearer)
- **Throttle:** none
- **Request:** `refresh` (string, required)
- **Response:** `204` (empty)
- **Errors:** `400 {"detail": "A valid refresh token is required."}`. `401` no or invalid access token. `403 {"detail": "Token belongs to another account."}`.

#### GET /api/movers/me/
Returns the caller's profile and Mover.
- **Auth:** Mover JWT (Bearer)
- **Response:** `200`
```json
{"user_id": 12, "username": "acme", "first_name": "Ana", "middle_name": null,
 "last_name": "Cruz", "phone_number": "+639171234567",
 "organization": {"company_id": 3, "mover_name": "Acme Haulers", "business_name": "Acme Haulers",
                  "contact_phone": "...", "contact_email": "..."}}
```
`phone_number` is the user's first phone record, or `null`. `organization` is `null` if the user has no non-deleted Mover. `company_id` is the Mover's id. `business_name` is the old key for `mover_name`, kept for older clients; read `mover_name`.

#### PATCH /api/movers/me/
Partial update of the caller's profile and/or password.
- **Auth:** Mover JWT (Bearer)
- **Request** (all optional):

| field | type | rules |
|---|---|---|
| username | string | max 150; unique (`400 "This username is already in use."`) |
| first_name | string | max 255 |
| middle_name | string/null | max 255, blank allowed |
| last_name | string | max 255 |
| new_password | string | write-only, not trimmed; Django password validators (min length, common, numeric, similarity to user) |

`user_id`, `phone_number` and `organization` are read-only and ignored on input.
- **Response:** `200` with the same shape as GET.
- **Errors:** `400` validation. `409 {"username": ["This username is already in use."]}` if a concurrent write takes the username.
- **Note:** if `new_password` was set, the body also contains `"access"` and `"refresh"`. Every earlier token (including the caller's) stops working, so replace them.

### Registration (V1 and V2) and reapply

New accounts are created unverified (`is_verified = 0`). Registration also creates the personal and company addresses, a phone record (PH mobiles normalised to `+639XXXXXXXXX`), the `Mover`, the first `Vehicle` (`current_health_status = 0`), and an `AccountCodeRequest` (kind `movers`, pending staff review). The account can log in only after staff review, code issue and mailing, and then `verify-code/`.

**Registration vehicle object** (`MoverVehicleInputSerializer`, V1 and V2):

| field | type | required | rules |
|---|---|---|---|
| model | string | yes | max 255 (stored as `truck_model`) |
| plate_number | string | yes | max 255 |
| max_weight_capacity_kg | decimal | yes | ≥ 0.01, max 10 digits, 2 decimal places |
| max_volume_capacity_m3 | decimal | yes | ≥ 0.01, max 10 digits, 2 decimal places. Information only: Trips check the weight cap, not volume |
| body_type | string | yes | max 255. The **enum value name** from `ENUMERATED_VALUES` type `body_type`, case-insensitive (e.g. `"Other"`). Unknown name → `400 {"vehicle": {"body_type": ["Select a valid body type."]}}` |
| is_refrigerated | **JSON boolean** | yes | `true`/`false` only; `0`/`1`/`"true"` → `"Must be a JSON boolean."` |

> Note: an all-digit string (e.g. `"3"`, or a JSON number, which the CharField turns into a string) is taken as the ordering integer, and is refused with `"Select a valid body type."` unless it is a configured body type. Send the value name.

**Shared top-level fields (V1 and V2):**

| field | type | required | rules |
|---|---|---|---|
| username | string | yes | max 150; must be unused (`409 {"username": ["This username is already in use."]}`) |
| password | string | yes | see V1/V2 differences |
| first_name | string | yes | max 255 |
| middle_name | string | no | max 255, blank allowed |
| last_name | string | yes | max 255 |
| date_of_birth | date | yes | `YYYY-MM-DD` |
| phone_number | string | yes | max 255; must not be held by another active Account (`400 {"phone_number": ["This phone number is already used by another account."]}`) |
| company_name | string | yes | max 255; stored as the Mover's `mover_name` |
| company_phone | string | yes | max 255 (stored as given, not normalised) |
| company_email | email | yes | max 255 |
| role | string | **effectively yes** | declared optional, but must be `"Mover_Manager"` (`400 {"role": ["Must be Mover_Manager."]}`). The legacy value `"Logistics_Manager"` from older clients is still accepted and saved as `Mover_Manager`. |
| personal_address | object | yes | address object |
| company_address | object | yes | address object |
| vehicle | object | yes | vehicle object |

#### POST /api/movers/register/
V1 registration with document URLs (no file upload).
- **Auth:** None
- **Throttle:** `register_ip`
- **Request:** shared fields plus `documents`. `password` has no length or strength validation in V1.

`documents[]` (list):

| field | type | required | rules |
|---|---|---|---|
| type | string | yes | max 100; normalised to lowercase with spaces → `_` |
| url | string | yes | max 500; trimmed; format not validated |

The set must include all 7 types: `ltfrb_franchise_for_trucking`, `vehicle_photo`, `vehicle_driver_license`, `national_id`, `official_receipt`, `certificate_of_registration`, `nbi_clearance`. Extra types are accepted and stored. The `vehicle_photo` document is linked to the new vehicle.
- **Response:** `201` with an empty body.
- **Errors:** `400` validation (missing doc types → `{"documents": ["Provide all required document types and URLs."]}`), `{"role": ["This role is not configured."]}` if the role enum is missing, invalid body type. `409` duplicate username, or `{"non_field_errors": ["Registration conflicts with an existing record."]}` on a DB integrity error. `429`.

#### POST /api/movers/v2/register/upload-urls/
Step 1 of V2: get presigned Cloudflare R2 PUT URLs for the registration documents.
- **Auth:** None
- **Throttle:** `movers_upload_v2` (60/hour per IP)
- **Request:** `{"files": [...]}`. 1–7 items, each `doc_type` at most once.

| field | type | required | rules |
|---|---|---|---|
| doc_type | choice | yes | one of the 7 document types above |
| content_type | string | yes | `image/jpeg`, `image/png` or `application/pdf` |
| size | integer | yes | bytes, ≥1, ≤ 10 MB (10485760) |

- **Response:** `200`
```json
{"uploads": [{"doc_type": "national_id", "upload_url": "https://...",
  "upload_headers": {"Content-Type": "image/jpeg"}, "upload_token": "<signed>",
  "expires_in": 600, "max_bytes": 10485760}]}
```
Then `PUT` each file to `upload_url` with `upload_headers`. The URL is signed with the exact `Content-Length` = `size` and expires in 600 s. The `upload_token` is valid for 1 hour.
- **Errors:** `400` validation, or `{"detail": "Only JPG, PNG or PDF files are allowed."}` / `{"detail": "Files must be 10 MB or smaller."}`. `503 {"detail": "Document storage is unavailable."}` when R2 is not configured. `429`.

#### POST /api/movers/v2/register/
Step 3 of V2: create the account from the form plus the 7 upload tokens.
- **Auth:** None
- **Throttle:** `movers_register_v2` (20/hour per IP; the counter is shared with `v2/reapply/`)
- **Request:** shared fields (no `documents`) plus:

| field | type | required | rules |
|---|---|---|---|
| password | string | yes | max 128, not trimmed, Django password validators |
| password_confirm | string | yes | must equal `password` (`"The passwords do not match."`) |
| uploads | string[] | yes | exactly 7 `upload_token`s, one per document type, distinct objects |

Both addresses go through the Region III `check_address` (see above).
- **Response:** `201 {"user_id": 42}`
- **Errors:** `400`: validation, or `{"uploads": ["Upload token is invalid or expired."]}`, `{"uploads": ["Upload one file for each required document."]}`. Object checks may also fail with `{"uploads": ["A document was not uploaded. Upload it again."]}`, `"Uploaded file size does not match."`, `"Uploaded file type does not match."`, `"An uploaded file does not match its file type."`, `"The uploaded file changed. Upload it again."` or `"Document storage is unavailable. Try again."`. `409` duplicate username, or `{"detail": "Registration conflicts with an existing record."}` (for example an upload token already claimed). `503` storage not configured. `429`.
- Files are copied to `logistics/<user_id>/documents/` in R2 (the folder kept its old name so the purge of rejected applicants' documents still finds older files), the pending objects are deleted, and the `vehicle_photo` document is linked to the first vehicle.

#### POST /api/movers/v2/reapply/
After a rejected review whose documents were purged, submits 7 replacement documents and reopens review.
- **Auth:** None (username and password in the body)
- **Throttle:** `movers_register_v2` (shared with V2 register), `login_account`
- **Request:**

| field | type | required | rules |
|---|---|---|---|
| username | string | yes | max 150 |
| password | string | yes | not trimmed |
| uploads | string[] | yes | exactly 7 tokens from `v2/register/upload-urls/`, one per type |

- **Response:** `201 {"detail": "Replacement documents submitted for review."}`. The replaced documents' rows are kept, marked deleted, but their stored files are removed from storage (R2) once the new ones are saved; a new pending `AccountCodeRequest` is created.
- **Errors:** `400` validation or upload errors (as in V2 register, under `uploads`). `401 {"detail": "Invalid username or password."}`. `409 {"detail": "This account cannot submit replacement documents."}`: the account is already verified, the latest Mover code request is not `REJECTED`, or the documents need no replacement: none of the required documents was ever removed, or every required document type still has a file on record (reapply is open once at least one is missing). `409 {"detail": "A document upload was already used."}`. `503` role not configured or storage unavailable. `429`.

### Verification and code requests

#### POST /api/movers/verify-code/
Verifies the account with the code that staff mailed.
- **Auth:** None
- **Throttle:** `code_ip`, `code_account` (keyed on `phone_number`)
- **Request:** `phone_number` (string, any PH mobile spelling is matched), `verification_code` (string, trimmed; case, spaces and dashes are ignored; issued codes are 8 characters from `A–Z` without I/O and `2–9`). Missing values are not a 400; they produce `valid: false`.
- **Response:** always `200 {"valid": true|false}`. `true` only if a Mover Manager account with that phone has a **mailed**, unexpired (14-day) code that matches. On success the Account (its Mover has no separate verified flag) and all its phone numbers and email addresses are marked verified, the request becomes `COMPLETED`, and a "verified" notification is sent. Legacy accounts with no code requests compare against their stored plain code, which must match exactly.
- **Errors:** `429` only.

#### POST /api/movers/code-requests/
Asks staff for a new verification code (for example after expiry).
- **Auth:** None (credentials in the body)
- **Throttle:** `code_ip`, `login_account`
- **Request:** `username` (string, max 150), `password` (string)
- **Response:** always `202 {"detail": "If the account is eligible, the request will be reviewed."}`, whether or not anything happened. A new request is created only when: the credentials are valid, the account is unverified, the documents were not purged (purged accounts must use `v2/reapply/`), the account has at least one earlier Mover code request, and no request is pending/approved or holding an unexpired issued/mailed code. An expired active code is marked `EXPIRED` first.
- **Errors:** `400` missing fields. `429`.

### Vehicles

All vehicle endpoints need **Mover JWT (Bearer)**, have no throttle, and are scoped to the caller's Mover. Soft-deleted vehicles are invisible.

**Vehicle object** (`VehicleSerializer`):

| field | type | in request | rules |
|---|---|---|---|
| vehicle_id | int | read-only | |
| truck_model | string | required on POST | max 255, not blank/null |
| plate_number | string | required on POST | max 255, not blank/null (no uniqueness check) |
| max_weight_capacity_kg | decimal | required on POST | must be > 0 (`"Capacity must be positive."`); max 10 digits, 2 dp; **string in responses**. The weight cap, set by the Mover Manager (never a Driver). It limits each Trip, and it is what Open Deliveries and Consolidation Groups use to show which Vehicles they fit (`fits_vehicles`, the `fits_my_vehicles` filter; capstone ticket 34). Say so on the Vehicle form |
| max_volume_capacity_m3 | decimal | required on POST | must be > 0 (`"Capacity must be positive."`); max 10 digits, 2 dp; string in responses. **Information only:** no Trip checks it (Orders carry no volume); only `max_weight_capacity_kg` limits a Trip |
| body_type | **integer** | required on POST | the enum **ordering integer** (`ENUMERATED_VALUES.ordering`/legacy `order_id` for type `body_type`), **not** the value name; must be configured, else `"Select a configured body type."` |
| is_refrigerated | **integer 0/1** | optional (default 0) | `0` or `1` (`"Use 0 or 1."`); JSON `true`/`false` is rejected as not an integer |
| is_air_conditioned | integer/null | optional | `0`, `1` or `null` (`"Use 0, 1, or null."`) |

> body_type and is_refrigerated use **different formats** in registration and on these endpoints. Registration takes the value **name** (`"Other"`) and a JSON boolean. `/vehicles/` takes the ordering **integer** and `0/1`. The web portal reads the name ↔ integer map from the `body_type` enum rows that the server renders into the page.

#### GET /api/movers/vehicles/
Lists the Mover's vehicles, ordered by `vehicle_id`.
- **Response:** `200 [vehicle, ...]`. **Supports opt-in pagination.**
```json
[{"vehicle_id": 7, "truck_model": "Isuzu Elf", "plate_number": "ABC 1234",
  "max_weight_capacity_kg": "2000.00", "max_volume_capacity_m3": "12.50",
  "body_type": 3, "is_refrigerated": 1, "is_air_conditioned": null}]
```
- **Errors:** `401`, `404` (no Mover), `400` bad pagination params.

#### POST /api/movers/vehicles/
Adds a vehicle to the Mover.
- **Request:** vehicle object (without `vehicle_id`).
- **Response:** `201` vehicle object.
- **Errors:** `400` validation, `401`, `404` (no Mover).

#### PATCH /api/movers/vehicles/{vehicle_id}/
Partially updates a vehicle. The same field rules apply to the fields sent.
- **Response:** `200` vehicle object.
- **Errors:** `400`, `401`, `404` (not this Mover's vehicle or deleted). `409 {"detail": "Vehicle has an active trip."}` while the vehicle has a trip with status 1 or 2.

#### DELETE /api/movers/vehicles/{vehicle_id}/
Soft-deletes the vehicle (`deleted_at` set).
- **Response:** `204`
- **Errors:** `401`, `404`, `409 {"detail": "Vehicle has an active trip."}`.

### Drivers

**Drivers** are records the Mover Manager keeps for their own Mover. They are
not Accounts and cannot sign in. A Driver with a Vehicle is a Trip's
**Carrier**. All endpoints need **Mover JWT (Bearer)** and are scoped to the
caller's Mover; another Mover's Driver, or a removed one, gives `404`.

**Driver object** (`DriverSerializer`, all strings except the id):

| field | in request | rules |
|---|---|---|
| driver_id | read-only | |
| full_name | required on POST | max 255, trimmed, not blank (`"Enter the Driver's name."`) |
| phone_number | required on POST | max 32; PH mobiles are stored as `+639XXXXXXXXX` (`"Enter the Driver's phone number."`) |
| licence_number | required on POST | max 64; trimmed and stored upper-case, not blank (`"Enter the licence number."`); unique among this Mover's current Drivers (`"Another Driver has this licence number."`). Two Movers may list the same person. |
| licence_expiry | optional | date `YYYY-MM-DD` or `null` |

#### GET /api/movers/drivers/
The Mover's current Drivers, ordered by name. **Supports opt-in pagination.**
- **Response:** `200 [driver, ...]`
- **Errors:** `400` bad pagination, `401`, `404` (no Mover).

#### POST /api/movers/drivers/
- **Request:** driver object (without `driver_id`).
- **Response:** `201` driver object.
- **Errors:** `400` validation (including a duplicate licence number), `401`, `404`.

#### GET /api/movers/drivers/{driver_id}/
- **Response:** `200` driver object.
- **Errors:** `401`, `404`.

#### PATCH /api/movers/drivers/{driver_id}/
Partial update; the same rules apply to the fields sent.
- **Response:** `200` driver object.
- **Errors:** `400`, `401`, `404`.

#### DELETE /api/movers/drivers/{driver_id}/
Soft-deletes the Driver.
- **Response:** `204`
- **Errors:** `401`, `404`, `409 {"detail": "Driver has an active trip."}` while the Driver is on a Planned or In-transit Trip.

### Payout number

`GET` and `PUT /api/movers/payout-number/` with the **Mover JWT**: the Mover
Manager's GCash Payout number, where Delivery Fee Payouts go. Same request,
response and rules as the [Farmer Payout number](#payout-number).

`GET /api/movers/payouts/` with the **Mover JWT**: the Mover Manager's own
Delivery Fee Payouts and totals, same response as
[`GET /api/farmers/payouts/`](#get-apifarmerspayouts).

### Strikes

#### GET /api/movers/strikes/
The Mover's own Strikes (ticket 23), newest first, each with what to do now and its Strike Review (architecture ticket 07), the same items as the [Buyer's](#get-apibusinessesstrikes). Read-only; who recorded a no-show is not shown. Code: `movers/strikes.py`, reading the Strike module `businesses/strikes.py`.
- **Auth:** Mover JWT (Bearer)
- **Response:** `200`
```json
{"count": 1,
 "strikes": [{"strike_id": 4, "order_id": 140, "reason": "no_show",
              "reason_label": "Did not show up at the Farm",
              "note": "Never came",
              "next_step": "Collect each Delivery you choose at the Farm on its Pickup Date. If you can't, give it back at least 24 hours before so another Mover can choose it.",
              "created_at": "2026-12-19T02:05:00Z",
              "removed": false, "review": null, "can_ask_review": true,
              "review_until": "2027-01-18T02:05:00Z"}]}
```
`reason` is `late_release` (`reason_label` "Released within 24 hours of the Pickup Date"; `next_step` "If you can't carry a Delivery, give it back at least 24 hours before the Pickup Date. That leaves time for another Mover to choose it.") or `no_show`; `order_id` may be `null`. `count` counts only the Strikes that still count (`removed: false`); the list also keeps the ones Staff removed after a Strike Review (show them as "Removed after review"). `review`, `can_ask_review` and `review_until` are as for the Buyer: `review` is `null` or `{"state": "asked" | "removed" | "kept", "reason", "asked_at", "reply", "decided_at"}`; a review may be asked once, until `review_until` (30 days after the Strike). Since architecture ticket 07 (add-only: the older fields are unchanged).
- **Errors:** `401`; `404` when the Account has no Mover company.

#### POST /api/movers/strikes/{strike_id}/review/
Ask Staff to look again at one of the Mover's own Strikes (a **Strike Review**, architecture ticket 07), exactly as a Buyer does at [`POST /api/businesses/strikes/{strike_id}/review/`](#post-apibusinessesstrikesstrike_idreview): once per Strike, within 30 days of it. Code: `movers/strikes.py`, `businesses/strikes.py`.
- **Auth:** Mover JWT (Bearer). Ratings Due does not block it.
- **Request:** `reason` (string, required): spaces around it are dropped, then 1–500 characters.
```json
{"reason": "The Farm was closed when our Driver came."}
```
- **Response:** `201` with the Strike item as in `GET strikes/`, now with `"review": {"state": "asked", …}` and `"can_ask_review": false`. Asking sends no notification.
- **Errors:** `400` `{"reason": ["This field is required."]}`, `{"reason": ["Tell Staff why you think this Strike was a mistake."]}`, `{"reason": ["Keep the reason to 500 characters."]}`. `404` `{"detail": "Strike not found."}` (not this Mover's Strike), or the Account has no Mover company. `409` `{"detail": "You already asked for a review of this Strike."}`, `409` `{"detail": "A review can be asked within 30 days of a Strike, and that time has passed for this one."}`. `401`.
- **Then:** Staff with `businesses.review_strikes` **remove** the Strike or **keep** it with a reply, on the dashboard's Strike Reviews page or the Mover's own Staff page. A removed Strike stops counting everywhere Staff count Mover Strikes. Either way the Mover Manager gets [`strike.reviewed`](#notification-kinds), in the app and by email (to the Mover's contact email when the Account has none).

### Deliveries

#### GET /api/movers/deliveries/
Lists **v1/v2** orders assigned to the caller's Mover (`DeliveryAssignment`), ordered by assignment id. Includes only non-deleted orders whose reservation status is `reserved` or `delivered` (cancelled orders are excluded). v3 Deliveries are under [`open-deliveries/`](#open-deliveries) and `v3/deliveries/`.
- **Auth:** Mover JWT (Bearer)
- **Response:** `200 [delivery, ...]`. **Supports opt-in pagination.**
```json
[{"order_id": 101, "trip_id": null, "delivery_date": "2026-12-12",
  "reservation_status": "reserved", "buyer_id": 55, "farmer_id": 9,
  "pickup_address": {"street_address": "...", "barangay": "...", "municipality_city": "...",
                     "province": "...", "postal_code": "2000", "country": "Philippines",
                     "gps_coordinates": "15.03,120.69"},
  "destination_address": { "...": "same shape" },
  "quantity_kg": 250.0}]
```

| field | meaning |
|---|---|
| order_id | order id (use it in `POST /trips/`) |
| trip_id | trip the order is on, or `null` if not yet planned |
| delivery_date | `YYYY-MM-DD` or `null` |
| reservation_status | `"reserved"` or `"delivered"` |
| buyer_id | buyer's user id (or `null`) |
| farmer_id | user id of the crop's farm owner, or `null` if the crop has no farm |
| pickup_address / destination_address | address output or `null` |
| quantity_kg | sum of the order items' `quantity_ordered_kg` (number), or `null` if the order has no items |

- **Errors:** `401`, `404` (no Mover), `400` bad pagination params.

### Trips

**Trip status integers:** `1` planned, `2` in transit, `3` completed. "Active" (in progress) means status 1 or 2. A v1 Trip moves only `1 → 2` and `2 → 3`, by hand (`PATCH trips/{id}/`). A v3 Trip follows its Deliveries instead (see [v3 Trips](#post-apimoversv3trips)).

**No double-booking:** a Driver, and a Vehicle, can be on only one Trip in progress at a time. Creating a Trip (v1 or v3) locks the Driver and then the Vehicle; a busy one gives `409 {"detail": "Driver has an active trip.", "code": "carrier_busy"}` or `409 {"detail": "Vehicle has an active trip.", "code": "carrier_busy"}`. The database also refuses a second in-progress Trip for one Driver (`uq_driver_one_trip_in_progress`).

**Refusal codes when planning a Trip** (added 2026-12-22, architecture ticket 04): `POST trips/` and `POST v3/trips/` add a `code` to each of their refusals. The status and the English are as before; read `code` rather than matching the text.

| code | status | when | body |
|---|---|---|---|
| `carrier_not_yours` | 404 | the Driver or the Vehicle is not one of the Mover's own (or was removed) | `{"detail": "No Driver matches the given query."}` (or `No Vehicle …`) |
| `carrier_busy` | 409 | the Driver or the Vehicle is on a Trip in progress | `{"detail": "Driver has an active trip."}` (or `Vehicle …`) |
| `not_your_delivery` | 400 | an Order is not a Delivery of this Mover's that may go on a Trip | `{"order_ids": [<the route's message>]}` |
| `already_on_trip` | 400 | an Order is already on a Trip (a picked-up Delivery is on one) | `{"order_ids": [<the route's message>]}` |
| `over_weight` | 400 | the total weight is over the Vehicle's weight cap (a load exactly at the cap fits) | `{"order_ids": [<the route's message>]}` |

Each body also carries `"code"`, e.g. `400 {"order_ids": ["These Deliveries exceed the vehicle's weight cap."], "code": "over_weight"}`. The checks run in the order of the table; the first that fails answers. `not_your_delivery` and `already_on_trip` keep the one message each route always gave for both, so only `code` tells them apart. One weight rule holds every Trip and the "Fits your …" hints (`movers/vehicle_fit.py`): at or under the cap, weight only. Code: the Trip module, `movers/trips.py`.

**Trip object** (`trip_data`):
```json
{"trip_id": 5, "vehicle_id": 7, "driver_id": 3, "driver_name": "Juan Dela Cruz",
 "planned_by": 12, "flow": "v3", "route_attribution": "© OpenStreetMap contributors",
 "trip_status": 1, "eta": "2026-12-12T08:00:00Z", "eta_is_estimate": false,
 "weight_utilization_pct": 62.5,
 "order_ids": [101, 103],
 "stops": [{"order_id": 101, "dropoff_sequence": 1, "pickup_sequence": 2,
            "eta": {"estimate": true, "arrives_on": "2026-12-12", "arrives_at": null, "travel_minutes": 45}},
           {"order_id": 103, "dropoff_sequence": 2, "pickup_sequence": 1, "eta": null}],
 "pickup_order_ids": [103, 101],
 "stop_order_source": "suggested",
 "route": {"suggestion": true, "estimate": true, "suggested_at": "2026-12-11T09:00:00Z",
           "total_km": 70.0, "total_minutes": 70,
           "stops": [{"kind": "pickup", "sequence": 1, "order_id": 103, "minutes_from_start": 0, "arrives_at": null},
                     {"kind": "pickup", "sequence": 2, "order_id": 101, "minutes_from_start": 20, "arrives_at": null},
                     {"kind": "dropoff", "sequence": 1, "order_id": 101, "minutes_from_start": 50, "arrives_at": null},
                     {"kind": "dropoff", "sequence": 2, "order_id": 103, "minutes_from_start": 70, "arrives_at": null}]}}
```
`route_attribution` is `"© OpenStreetMap contributors"` on a v3 Trip, whose Deliveries are priced by road distance, and `null` on a v1 Trip. Show it with the Trip's route.
`driver_id` is the **Driver record** (`null` for Trips made before Drivers existed) and `driver_name` its name. `planned_by` is the Mover Manager's user id. (**Changed:** before Drivers, `driver_id` held the Mover Manager's user id; that value is now `planned_by`.) `flow` is `"v3"` when the Trip carries chosen v3 Deliveries, else `"v1"`. `order_ids` are in drop-off sequence: the order given at creation, until a v3 Trip's stop order is suggested ([`optimize/`](#post-apimoversv3tripstrip_idoptimize)) or saved by the Mover ([`stops/`](#put-apimoversv3tripstrip_idstops)), which rewrite it. `weight_utilization_pct` is a number (2 dp).
`stops` (added 2026-12-20, capstone ticket 02) lists the drop-offs in the same order, each with its Order's `eta` (the [v3 ETA object](#orders-v3), an estimate; `null` for a v1 Order or when unknown).
**Suggested Stop Order** (added 2026-12-20, capstone ticket 13): `pickup_order_ids` (the Orders in pickup order) and `route` are `null` until the server suggested a stop order ([`optimize`](#post-apimoversv3tripstrip_idoptimize)); each stop's `pickup_sequence` is `null` then too. (`pickup_order_ids` is also set once the Mover saves their own pickup order, below.) `route` lists every pickup, then every drop-off (one entry per Order; Orders at the same place follow each other with the same `minutes_from_start`), with `minutes_from_start` along the route from the first pickup and, once the Trip's first Delivery is Picked Up, `arrives_at` = that pickup time + `minutes_from_start`. On such a Trip each drop-off's `eta.arrives_at` also follows the route (`eta.travel_minutes` is then the minutes from the first pickup). `total_km` (may be `null` if the router sent no distances) and `total_minutes` cover the drive from the first pickup to the last drop-off. It is a **suggestion** and an estimate (Delimitation 6): driving time only, no time for loading or traffic. A Delivery leaving the Trip clears the suggestion (`route` and `pickup_order_ids` back to `null`); the drop-off order stays.
**The Mover's own stop order** (added 2026-12-20, capstone ticket 31): the Mover can save their own pickup order (and drop-off order) with [`PUT v3/trips/{trip_id}/stops/`](#put-apimoversv3tripstrip_idstops); `pickup_order_ids` and each stop's `pickup_sequence` then hold it, and `route` stays `null` (it is not a suggestion, so it has no minutes). `stop_order_source` says whose order the Trip has: `"suggested"` (a Suggested Stop Order, `route` set) or `"mover"` (the Mover's own: the drop-off order given when planning, and the pickup order if one was saved). A Delivery leaving the Trip keeps the Mover's own pickup order for the rest.
`eta` is the ETA the Mover typed when planning the Trip; when none was typed, it defaults to the last stop's `eta.arrives_at` once that has a clock time (after pickup), with `eta_is_estimate: true`; label it as an estimate then. `eta` is `null` when neither is known; `eta_is_estimate` is `false` for a typed ETA or none.

#### GET /api/movers/trips/
Lists trips that contain at least one of the Mover's v1 assignments or v3 Deliveries, newest first (`-trip_id`). Removed Trips (a Planned v3 Trip whose Deliveries all left it) are not listed.
- **Auth:** Mover JWT (Bearer)
- **Response:** `200 [trip, ...]`. **Supports opt-in pagination.**
- **Errors:** `401`, `404` (no Mover), `400` bad pagination params.

#### POST /api/movers/trips/
Plans a **v1** trip: puts reserved v1/v2 orders on one of the Mover's Carriers (a Driver with a vehicle). For v3 Deliveries use [`v3/trips/`](#post-apimoversv3trips).
- **Auth:** Mover JWT (Bearer)
- **Request:**

| field | type | required | rules |
|---|---|---|---|
| driver_id | int | **yes** | ≥1; the Mover's own current Driver. **Breaking:** requests without it get `400`. |
| vehicle_id | int | yes | ≥1; the Mover's own non-deleted vehicle |
| order_ids | int[] | yes | 1–100 items, each ≥1, **unique** (`"Order IDs must be unique."`); list order = drop-off sequence 1..n |
| eta | datetime | no | ISO 8601, nullable |

Creation rules, checked in a transaction with row locks:
1. The Driver and the vehicle must belong to the Mover and not be deleted (else `404`, `code` `carrier_not_yours`), and neither may have an **active trip** (else `409 {"detail": "Driver has an active trip."}` / `{"detail": "Vehicle has an active trip."}`, `code` `carrier_busy`).
2. Every order must have a `DeliveryAssignment` to **this Mover**, a reservation in status `reserved`, no trip yet, and must not be deleted. Otherwise `400 {"order_ids": ["Orders are not available to this company."]}`, with `code` `not_your_delivery`, or `already_on_trip` when an order is on a trip.
3. Total `quantity_ordered_kg` across the orders (orders without items count as 0) must be ≤ the vehicle's `max_weight_capacity_kg`. Otherwise `400 {"order_ids": ["Orders exceed vehicle weight capacity."], "code": "over_weight"}`. Volume is **not** checked.
- **Effect:** creates the trip with status 1, `weight_utilization_pct = total / capacity × 100`, links each assignment to the trip, creates `TripManifest` rows with `dropoff_sequence`, and sends a "trip planned" notification to each order's buyer and farmer.
- **Response:** `201` trip object.
- **Errors:** `400` (validation and the rules above), `401`, `403 {"code": "ratings_pending", ...}` while Ratings are Due (see [Ratings Due](#ratings-due-rate-or-skip-first)), `404`, `409`.

#### PATCH /api/movers/trips/{trip_id}/
Advances a trip's status.
- **Auth:** Mover JWT (Bearer)
- **Request:** `trip_status`, a choice of `2` or `3` (strings `"2"`/`"3"` are also accepted). Any other value (including `1`) → `400`.
- **Rules:** only `1 → 2` and `2 → 3`. Anything else → `409 {"detail": "Invalid trip status transition."}`. The trip must contain one of the Mover's v1 assignments, else `404`, so **v3 Trips cannot be changed here** (they follow their Deliveries).
- **Effect:** on `3` (completed), every `OrderReservation` for orders on the trip is set to `delivered`. Every successful change sends an "in transit" / "delivered" notification to each order's buyer and farmer.
- **Response:** `200` trip object.
- **Errors:** `400`, `401`, `404`, `409`.

### Open Deliveries

An **Open Delivery** is an Accepted v3 Order (ticket 40; the Buyer pays once it arrives) that a Mover carries
(`fulfilment: "mover"`) and that no Mover has chosen. Buyer Pickups and
Farmer-delivered Orders never appear. A Mover **chooses** one; it is then that
Mover's alone until it is released. Buyers never pick a Mover for v3 Orders.

**Open Delivery object** (`open_delivery_data`; decimals are **numbers**). Only
the **area** of the pickup and drop-off is shown; street addresses appear
once a Mover chooses the Delivery:
```json
{"order_id": 140, "pickup_date": "2026-12-20",
 "pickup_area": {"barangay": "San Jose", "municipality_city": "City of Tarlac", "province": "Tarlac"},
 "dropoff_area": {"barangay": "...", "municipality_city": "...", "province": "..."},
 "crop_name": "Tomato", "weight_kg": 100.0, "distance_km": 30.0, "travel_minutes": 45,
 "eta": {"estimate": true, "arrives_on": "2026-12-20", "arrives_at": null, "travel_minutes": 45},
 "delivery_fee": 715.0,
 "route_attribution": "© OpenStreetMap contributors",
 "freshness": {"harvested_at": "...", "good_until": "2026-12-26", "best_before": "2026-12-27", "days_left": 7, "level": "fresh"},
 "buyer_record": {"strikes": 0, "completed_orders": 3},
 "buyer_rating": null, "farmer_rating": {"average": 4.5, "count": 4, "comments": []},
 "fits_vehicles": [{"vehicle_id": 7, "name": "Isuzu Elf", "plate_number": "ABC 1234",
                    "max_weight_capacity_kg": 2000.0, "load_kg": 100.0}]}
```
`actions` (architecture ticket 01, `GET open-deliveries/` and each Delivery of the groups list) is the Mover's [Available Actions](#orders-v3): `choose`, off with reason `ratings_due` while the Mover has Ratings Due.
`fits_vehicles` (capstone ticket 34, `GET open-deliveries/` and the groups list only) is every one of the caller's Vehicles this Delivery fits: `load_kg` (its `weight_kg`) at or under the Vehicle's `max_weight_capacity_kg`, the same test a Trip passes. The snuggest fit (the smallest cap) comes first, so show it as "Fits your Isuzu Elf: 100 of 2,000 kg". `[]` means it fits none of them (or the Mover has no Vehicles). Removed (soft-deleted) Vehicles are left out. `name` is the Vehicle's `truck_model`, else its plate number. A Vehicle on a Trip still counts: it is about the weight cap, not whether the Vehicle is free today. Code: `movers/vehicle_fit.py`.
`travel_minutes` and `eta` (added 2026-12-20, capstone ticket 02) are as on the v3 Order: see **Travel time and ETA** under [Orders (v3)](#orders-v3). A chosen Delivery's `eta` gains a clock time once it is Picked Up and is `null` once it has Arrived.
`freshness` is the Order's Freshness as on the Buyer's and Farmer's v3 Order (capstone ticket 01), or `null`; show it as an estimate, not proof of quality.
`buyer_rating` and `farmer_rating` (capstone ticket 37, `GET open-deliveries/` only) are the Buyer's and the Farmer's [rating summaries](#ratings-all-roles), or `null` below 3 revealed Ratings. `buyer_record` (ticket 48, `GET open-deliveries/` and each Delivery of a [Consolidation Group](#get-apimoversopen-deliveriesgroups)) is the Buyer's record: their Buyer Strikes (any reason, except those Staff removed after a Strike Review) and their v3 Orders in `completed` status (deleted Orders not counted). The Buyer pays on arrival, so the Mover sees it before choosing. No other Buyer detail is shown until the Delivery is chosen. `pickup_area` comes from the Listing calendar's pickup address, else the Farm's address; `dropoff_area` from the Buyer's first non-deleted Business with an address. Either may be `null`. `distance_km` is the road distance; whenever it is set, `route_attribution` is `"© OpenStreetMap contributors"` (as on the Buyer's and Farmer's Order) and must be shown with it. Both are `null` together.

**Chosen Delivery object** (`chosen_delivery_data`): the Open Delivery fields **without** `buyer_record`, `buyer_rating`, `farmer_rating` and `fits_vehicles`, plus
```json
{"farm_name": "Dela Cruz Farm", "farmer_name": "Juan Dela Cruz", "farmer_first_name": "Juan",
 "buyer_name": "Reyes Grocery",
 "delivery_id": 31, "status": "accepted", "trip_id": null, "chosen_at": "2026-12-16T01:00:00Z",
 "pickup_address": {"street_address": "...", "barangay": "...", "municipality_city": "...",
                    "province": "...", "postal_code": "2300", "country": "Philippines",
                    "gps_coordinates": "15.48,120.59"},
 "dropoff_address": { "...": "same shape" },
 "buyer_id": 42, "farmer_id": 12}
```
`status` is the Order Status (`accepted`, `picked_up` or `arrived`). `actions` is the Mover's [Available Actions](#orders-v3) for it (architecture ticket 01): `add_to_trip` and `give_back` (with its `free_until` deadline) once chosen, `picked_up` once on a Trip, `arrived` once picked up, `photo` once there is an arrival photo. `farm_name`, `farmer_name`, `farmer_first_name` and `buyer_name` (the Business name) name the parties once the Mover has chosen the Delivery. `buyer_id` and `farmer_id` are for messaging.

#### GET /api/movers/open-deliveries/
All Open Deliveries, ordered by Pickup Date then `order_id`, unless filtered or sorted (capstone ticket 09). One still unchosen on its Pickup Date leaves the list once its Buyer is offered cancelling or Buyer Pickup. One whose Farmer or Buyer is blocked with the caller's Mover Manager, either way (a [Block](GLOSSARY.md) set from chat, business blocks ticket 02), is left out for this Mover, before any filter, as if it weren't open; it shows again on the next request once neither blocks the other. Other Movers still see it. **Supports opt-in pagination** (`count` counts the filtered list).
- **Auth:** Mover JWT (Bearer)
- **Query (all optional, combined with AND; an empty value counts as not sent; code: `movers/open_delivery_filters.py`):**

  | Parameter | Keeps Open Deliveries whose… |
  |---|---|
  | `max_km` | road distance (`distance_km`, the one the Delivery Fee was worked out from) is at most this many km |
  | `max_km_to_pickup` | pickup area's map pin is at most this many **straight-line** km from the Mover's registered (company) address |
  | `max_km_from_dropoff` | drop-off area's map pin is at most this many **straight-line** km from the Mover's registered address |
  | `pickup_from`, `pickup_to` | Pickup Date is on or after / on or before this date (`YYYY-MM-DD`) |
  | `min_kg`, `max_kg` | weight (`weight_kg`) is at least / at most this |
  | `min_lead_days`, `max_lead_days` | Pickup Date is at least / at most this many days from today (Manila); `0` is today. Whole numbers, 0 to 366 |
  | `fits_my_vehicles` | weight is at or under the weight cap of at least one of the Mover's Vehicles (capstone ticket 34): it fits one of them. `true` filters; `false` or empty is no filter. Also `1`/`0` |

  `sort` is one of `pickup_date` (the default), `fee` (`delivery_fee`), `fee_per_km` (`delivery_fee` / `distance_km`), `weight` and `distance` (road distance): lowest or soonest first, or highest or latest first with a leading `-` (for example `sort=-fee`). Ties go by Pickup Date, then `order_id`; a Delivery with no road distance sorts last for `distance` and `fee_per_km`.

  Km and kg are numbers of 0 or more with up to 2 decimal places. **Straight-line km** are as the crow flies: no route is fetched for a filter, so they are shorter than the road and are labelled "straight line" wherever they are shown. A Delivery Fee never uses them (ADR 0003, ADR 0006). A Delivery whose pickup or drop-off area has no map pin is left out by the straight-line filter for that end.
- **Response:** `200 [open delivery, ...]`, each with `buyer_record` and `fits_vehicles`.
- **Errors:** `400` naming each refused filter, for example `{"max_kg": ["Must not be less than min_kg."]}`, `{"sort": ["\"nearest\" is not a valid choice."]}`, or, when the Mover's registered address has no map pin, `{"max_km_to_pickup": ["Your company address has no map pin yet, so the distance from it can't be worked out. Add it with \"Add map pin\" in the app; Open Deliveries still show without this filter."]}` (the same for `max_km_from_dropoff`, and for `PUT filters/`; see [Map pins](#map-pins-registering-without-one-adding-it-later-capstone-ticket-48)), or, with `fits_my_vehicles=true` when the Mover has no Vehicle with a weight cap, `{"fits_my_vehicles": ["You have no Vehicles with a weight cap yet, so no Delivery can be shown to fit one. Add a Vehicle under Vehicles first."]}`. `pickup_to`, `max_kg` and `max_lead_days` must not be below their lower bound. `400` bad pagination, `401`, `404` (no Mover).

#### GET, PUT /api/movers/open-deliveries/filters/
The Mover's saved default filters (capstone ticket 09), stored on the Mover (`MOVERS.open_delivery_filters`), so every Mover Manager of that Mover and every device starts from them. The list above never applies them by itself: a client reads them when it opens Open Deliveries and sends them as query parameters.
- **Auth:** Mover JWT (Bearer)
- **GET response:** `200` every filter name, `null` where none is saved:
  ```json
  {"max_km": null, "max_km_to_pickup": 25.0, "max_km_from_dropoff": null,
   "pickup_from": null, "pickup_to": null, "min_kg": 100.0, "max_kg": null,
   "min_lead_days": null, "max_lead_days": 3, "fits_my_vehicles": true, "sort": "-fee"}
  ```
  `fits_my_vehicles` is saved as `true`, or not at all (`null`): saving `false` clears it.
- **PUT request:** the filters to save, with the same names and rules as the query parameters (strings or numbers). It **replaces** what was saved; missing, `null` or empty values are not saved, so `{}` clears them. Other names are ignored.
- **PUT response:** `200`, the saved filters as in GET.
- **Errors:** `400` as for the list (nothing is saved), `401`, `404` (no Mover).

#### POST /api/movers/open-deliveries/{order_id}/choose/
Give the Open Delivery to the caller's Mover. The Order is locked and a partial unique constraint (`uq_one_active_delivery_per_order`) allows one active Delivery per Order, so only one Mover can win. The Buyer and the Farmer get `delivery.chosen` with the Mover's name.
- **Auth:** Mover JWT (Bearer)
- **Request:** no body.
- **Response:** `201` chosen delivery object.
- **Errors:** `401`. `403 {"code": "ratings_pending", ...}` while the Mover Manager has Ratings Due (see [Ratings Due](#ratings-due-rate-or-skip-first)). `404 {"detail": "This is not an Open Delivery."}` (not Accepted, not Mover-carried, or its Buyer was already offered cancelling or Buyer Pickup; also an Open Delivery whose Farmer or Buyer is blocked with the caller's Mover Manager either way, business blocks ticket 02) or `404 {"detail": "Order not found."}`. `409 {"detail": "Another Mover has already chosen this Delivery."}`.

#### GET /api/movers/open-deliveries/groups/
The **Consolidation Groups** among the current Open Deliveries (capstone ticket 10, ADR 0009): suggested by Farm to Home, chosen by Movers. A group is two or more Open Deliveries with the same **drop-off area** (the same town and province of the Business address, or the same Business when its address names no town and province), **pickups in the same province** (or the same pickup place when the pickup address names no province), and **Pickup Dates within the group's window**: 3 days (for example Monday to Wednesday), or the shortest shelf life among its Crops in days if that is shorter. Each Open Delivery is in one group at most; the rest stay single. Groups are worked out from the current Open Deliveries on every request (never stored), those with a Farmer open to a shared pickup first, then soonest first. The Mover's filters do not apply; every Open Delivery is still listed singly by `GET open-deliveries/` too. Each Mover's groups are formed from only the Open Deliveries they may choose: one whose Farmer or Buyer is blocked with the caller's Mover Manager, either way, is left out first, and the rest re-form without it (so the rest of a group stays on offer, possibly as a smaller or differently cut group; business blocks ticket 02). Other Movers' groups are unchanged. Code: `movers/consolidation.py` (the rule), `movers/consolidation_groups.py`.
- **Auth:** Mover JWT (Bearer)
- **Response:** `200` (decimals are numbers):
  ```json
  [{"order_ids": [140, 141],
    "deliveries": [{"order_id": 140, "...": "open delivery object, with buyer_record"}, {"order_id": 141, "...": "..."}],
    "total_kg": 35.0, "total_delivery_fee": 1430.0,
    "pickup_from": "2026-12-21", "pickup_to": "2026-12-23", "window_days": 3,
    "pickup_areas": [{"municipality_city": "Capas", "province": "Tarlac"}],
    "dropoff_area": {"municipality_city": "City of San Fernando", "province": "Pampanga"},
    "threshold_kg": 1000.0, "ready": false, "kg_to_threshold": 965.0,
    "open_to_shared_pickup": false,
    "fits_vehicles": [{"vehicle_id": 7, "name": "Isuzu Elf", "plate_number": "ABC 1234",
                       "max_weight_capacity_kg": 2000.0, "load_kg": 35.0}]}]
  ```
  `fits_vehicles` (capstone ticket 34) is the caller's Vehicles the **whole group** fits as one load (`load_kg` is `total_kg`), as on the Open Delivery object; each of its `deliveries` also carries its own `fits_vehicles`. It is not the Weight Threshold: `threshold_kg` is Staff's kg per destination province at which a group is a Ready Load, the same for every Mover; `fits_vehicles` is about this Mover's own Vehicles.
  `open_to_shared_pickup` (capstone ticket 12) is `true` when a Farmer of one of its Orders is open to a shared pickup; such groups come first, then by the soonest Pickup Date.
  `order_ids` and `deliveries` are in Pickup Date order.
  **Ready Loads** (capstone ticket 11): `threshold_kg` is the weight threshold Staff set for the province the group goes to (`dropoff_area.province`), else the default (1,000 kg until Staff change it). `ready` is `true` when `total_kg` is at or over it: a **Ready Load**, worth dispatching. `kg_to_threshold` is how many kg the group still needs (`0` once ready). The threshold is a signal, not a lock: a group under it can still be chosen. `pickup_areas` lists each pickup town once. `window_days` is an **estimate** (Delimitation 6): show the group as a suggestion. Only areas are shown until the group is chosen.
- **Errors:** `401`, `404` (no Mover).

#### POST /api/movers/open-deliveries/groups/choose/
Choose a whole Consolidation Group at once: **all of the Orders or none**. The Orders are locked in Order number order; each must still be an Open Delivery, and together they must still make one group (any Open Deliveries that share one drop-off area and pickup province with Pickup Dates within their window, even if the list cut them differently). Then each is chosen as by [`choose/`](#post-apimoversopen-deliveriesorder_idchoose), in one transaction: the Buyers and Farmers each get `delivery.chosen`, and the Deliveries are marked as chosen together (the Buyers' `consolidated_with`). Pickup Dates and the release Strike rule are unchanged; each Delivery can later be given back on its own.
- **Auth:** Mover JWT (Bearer)
- **Request:** `{"order_ids": [140, 141]}`: 2 to 100 different Order numbers.
- **Response:** `201 {"deliveries": [chosen delivery, ...]}` in Pickup Date order.
- **Errors:** `400 {"order_ids": [...]}`: missing, fewer than 2 or more than 100, `["Name each Order once."]` for a repeated one, or `["These Deliveries don't make one Consolidation Group: they need the same drop-off area, pickups in one province and Pickup Dates within the group's window. Choose them one by one instead."]` (nothing is chosen). `403 {"code": "ratings_pending", ...}` while Ratings are Due (see [Ratings Due](#ratings-due-rate-or-skip-first)). `409 {"detail": "Order #141 is no longer open: another Mover may have chosen it first. Nothing was chosen; choose the rest again as a group or one by one.", "unavailable_order_ids": [141]}` names every Order that is no longer an Open Delivery (chosen by another Mover, withdrawn, not an Open Delivery at all, or one whose Farmer or Buyer is blocked with the caller's Mover Manager either way, business blocks ticket 02); with more than one it reads `"Orders #140, #141 are no longer open: another Mover may have chosen them first. …"`. `401`, `404` (no Mover).

#### GET /api/movers/v3/deliveries/
The caller's chosen Deliveries that are still Accepted, Picked Up or Arrived (not released), ordered by Pickup Date. **Supports opt-in pagination.**
- **Auth:** Mover JWT (Bearer)
- **Response:** `200 [chosen delivery, ...]`
- **Errors:** `400` bad pagination, `401`, `404` (no Mover).

#### POST /api/movers/v3/trips/
Put chosen Deliveries on one **v3 Trip** with one Carrier. The Deliveries can come from different Farms and go to different Buyers.
- **Auth:** Mover JWT (Bearer)
- **Request:** the same fields as `POST trips/`: `driver_id`, `vehicle_id`, `order_ids` (1–100, unique, in drop-off order) and optional `eta`, plus optional `optimize` (boolean, default `false`, capstone ticket 13): after the Trip is saved, the server suggests its stop order as [`optimize/`](#post-apimoversv3tripstrip_idoptimize) does.
- **Rules** (in one transaction; the Driver, then the Vehicle, then the Deliveries are locked):
  1. Driver and Vehicle are the Mover's own (else `404`, `code` `carrier_not_yours`) and not on a Trip in progress (else `409`, `code` `carrier_busy`, as above).
  2. Every order is a Delivery this Mover chose, not released, **Accepted** (not picked up), and not on a Trip yet. Otherwise `400 {"order_ids": ["Each order must be a Delivery you chose that is not picked up or on a Trip yet."]}`, with `code` `not_your_delivery`, or `already_on_trip` when an order is on a Trip.
  3. Total `quantity_kg` fits the Vehicle's **weight** cap (at or under it). Otherwise `400 {"order_ids": ["These Deliveries exceed the vehicle's weight cap."], "code": "over_weight"}`. Volume is **not** checked: Orders carry no volume.
- **Effect:** a Trip with status 1 and `weight_utilization_pct`, `TRIP_MANIFESTS` rows in drop-off order, and each Delivery linked to the Trip. No notification is sent.
- **Response:** `201` trip object (`flow: "v3"`) plus `optimized` (boolean) and `optimize_detail` (string or `null`), as for `optimize/`. Without `optimize` they are `false` and `null`. A suggestion that cannot be made never fails the request: the Trip is planned in the Mover's order.
- **Errors:** `400`, `401`, `403 {"code": "ratings_pending", ...}` while Ratings are Due (see [Ratings Due](#ratings-due-rate-or-skip-first)), `404`, `409`.

#### POST /api/movers/v3/trips/{trip_id}/optimize/
Have the server suggest the stop order of one of the Mover's **Planned** v3 Trips (capstone ticket 13). All pickups come first, worked through so the last Farm is the one nearest the drop-offs, then the drop-offs in order of travel time. Built from a travel-time matrix of the Trip's Farms and Businesses (OpenRouteService `matrix`, else OSRM `table`, ADR 0007): a nearest-neighbour start, then 2-opt and single-stop moves, from several starts; the same Trip always gets the same order. The Trip's drop-off order (`order_ids`, `dropoff_sequence`) and pickup order (`pickup_order_ids`, `pickup_sequence`) are rewritten and `route` is set. Asking again re-suggests.
- **Auth:** Mover JWT (Bearer)
- **Request:** no body.
- **Response:** `200` trip object plus `optimized` and `optimize_detail`. `optimized: false` means nothing changed and the Mover's order stands; `optimize_detail` says why, for example `"Road travel times are unavailable right now, so your stop order was kept."`, `"No road route was found between some of the stops. Your stop order was kept."`, or a map-pin message ending `"Your stop order was kept."`. Nothing is ever guessed.
- **Errors:** `401`. `404` (not a v3 Trip of this Mover, or removed). `409 {"detail": "Only a Planned Trip's stop order can be suggested."}` (In transit or Completed: the order is then the Driver's), `409 {"detail": "The Trip changed while its stop order was worked out. Try again."}`.

#### PUT /api/movers/v3/trips/{trip_id}/stops/
Save the Mover's own stop order on one of their **Planned** v3 Trips (capstone ticket 31), for a Mover app that plans its own Farm collection order.
- **Auth:** Mover JWT (Bearer)
- **Request:** `{"pickup_order_ids": [103, 101], "order_ids": [101, 103]}`. `pickup_order_ids` (required): every Order on the Trip once, in the order the Carrier collects them. `order_ids` (optional): every Order on the Trip once, in drop-off order; left out, the drop-off order stays.
- **Effect:** the manifests get `pickup_sequence` (and `dropoff_sequence`) from the lists, and the Trip's `stop_order_source` becomes `"mover"`. A Suggested Stop Order the Trip had is dropped (`route` back to `null`, no minutes along the route, so stop ETAs fall back to each Order's own). Sending exactly the order the Trip already has changes nothing: a Suggested Stop Order the Mover keeps as it is stays a suggestion, with its route and minutes. The router is not asked. A later [`optimize/`](#post-apimoversv3tripstrip_idoptimize) replaces the Mover's order, but only when the Mover asks for it.
- **Response:** `200` trip object.
- **Errors:** `400 {"pickup_order_ids": ["List every Order on this Trip once."]}` (or the same on `order_ids`) when an Order is missing, repeated or not on the Trip; `401`; `404` (not a v3 Trip of this Mover, or removed); `409 {"detail": "Only a Planned Trip's stop order can be changed."}` (In transit or Completed).

#### POST /api/movers/v3/road-matrix/
Road distances and driving times between every pair of stops, for a Mover app that plans its own routes (capstone ticket 32). From the same road routers as Delivery Fees and the Suggested Stop Order (OpenRouteService `matrix`, else OSRM `table`; ADR 0006, ADR 0007), cached for 7 days per list of stops. Never a straight-line guess: when no router answers, the answer is `503` and the app keeps its own estimate.
- **Auth:** Mover JWT (Bearer)
- **Throttle:** `road_matrix` (60/hour per Mover Manager)
- **Request:** `{"stops": [{"latitude": 15.1450, "longitude": 120.5887}, {"latitude": 14.5995, "longitude": 120.9842}]}`: 2 to 25 stops, each a map pin (latitude −90 to 90, longitude −180 to 180), in any order; a stop may repeat.
- **Response:** `200`
```json
{"km": [[0.0, 98.31], [97.9, 0.0]],
 "minutes": [[0, 104], [101, 0]],
 "estimate": true,
 "route_attribution": "© OpenStreetMap contributors"}
```
`km[a][b]` (2 dp) and `minutes[a][b]` (whole minutes, rounded up) are for the drive from stop `a` to stop `b`, in the order sent; the two directions can differ. A cell is `null` where no road joins the two stops (or the router sent no distance). Driving time only, with no time for loading or traffic: show it as an estimate (Delimitation 6), and show `route_attribution` wherever the figures are used.
- **Errors:** `400` (fewer than 2 or more than 25 stops, or a bad pin: `{"stops": ...}`; `{"detail": "No road route was found between these places."}` when the router finds no road near a pin); `401` (not a Mover); `404` (no Mover); `429`; `503 {"detail": "Road distance is unavailable right now."}` or `{"detail": "Road distance is not configured."}` (keep the app's own estimate).

**How a v3 Trip moves:** it becomes **In transit (2)** at its first pickup and
**Completed (3)** once every Delivery still on it has arrived, which frees the
Driver and Vehicle. A Planned Trip whose Deliveries are all released or
cancelled is deleted. `PATCH trips/{id}/` does not apply (404).

### v3 Deliveries: picked up, arrived, release

Each Delivery moves on its own: Accepted → **Picked Up** → **Arrived** (with a
photo), with no Payment before (ticket 40). Arrived asks the Buyer to pay; the
Order completes when they do, and the Delivery Fee Payout goes to the Mover. These endpoints accept only the caller's own chosen, unreleased
Deliveries; anything else gives `404`.

#### POST /api/movers/v3/deliveries/{order_id}/picked-up/
Accepted → Picked Up. The Buyer gets `order.picked_up`, the Farmer gets `order.picked_up` too (`<Carrier> picked up Order #N`), and the Trip becomes In transit.
- **Auth:** Mover JWT (Bearer)
- **Request:** no body.
- **Response:** `200` chosen delivery object.
- **Errors:** `401`, `404`. `409 {"detail": "Put this Delivery on a Trip first."}`. `409 {"detail": "Only an Accepted Order can be marked Picked Up."}`.

#### POST /api/movers/v3/deliveries/{order_id}/photo-slot/
Upload slot for the arrival photo. Same request, response and errors as the [Farmer's `photo-slot/`](#post-apifarmersv3ordersorder_idphoto-slot).
- **Auth:** Mover JWT (Bearer)
- **Throttle:** `arrival_photo` (120/hour per user by default, `THROTTLE_ARRIVAL_PHOTO`; shared with `arrived/`)

#### POST /api/movers/v3/deliveries/{order_id}/arrived/
Picked Up → Arrived. **A photo is required:** `{"photo": "<upload_token>"}`. The token must have been issued by `photo-slot/` for this Order and this user. The photo is moved to private storage at `deliveries/<order_id>/<uuid>.<ext>`. The Buyer gets `order.payment_requested` (pay produce plus Delivery Fee, or report a problem); the Trip is Completed when every Delivery on it has arrived.
- **Auth:** Mover JWT (Bearer)
- **Throttle:** `arrival_photo` (120/hour per user by default, `THROTTLE_ARRIVAL_PHOTO`; shared with `photo-slot/`)
- **Response:** `200` chosen delivery object (`status: "arrived"`).
- **Errors:** as the [Farmer's `arrived/`](#post-apifarmersv3ordersorder_idarrived): `400 {"photo": [...]}`, `401`, `404`, `409 {"detail": "Only a Picked Up Order can be marked Arrived."}`, `429`, `503`.

#### GET /api/movers/v3/deliveries/{order_id}/photo/
A short-lived (5 minute) link to the arrival photo of a Delivery the caller's Mover holds (any status, including Completed).
- **Auth:** Mover JWT (Bearer)
- **Response:** `200 {"url": "https://…"}`
- **Errors:** `401`; `404` (not your Delivery, or released) or `404 {"detail": "No arrival photo yet."}`; `503`.

#### POST /api/movers/v3/deliveries/{order_id}/release/
Give back a chosen Delivery that is still **Accepted** (not picked up). It becomes an Open Delivery again for every Mover (but one blocked with its Farmer or Buyer, either way, this Mover included: business blocks ticket 02) and leaves its Trip; a Planned Trip left empty is removed (kept on record but no longer listed by `GET /api/movers/trips/`), freeing its Carrier. The Buyer and the Farmer get `delivery.released`. Open again, the Delivery may complete a Ready Load, so Movers may get `load.ready`.
- **Strike:** releasing **less than 24 hours before the start of the Pickup Date** records a **Strike** (`late_release`) against the Mover. Earlier releases are free. "Start of the Pickup Date" is midnight in the server's `TIME_ZONE`, Asia/Manila, so the cut-off is midnight Philippine time at the start of the day before the Pickup Date.
- **Auth:** Mover JWT (Bearer)
- **Request:** no body.
- **Response:** `200 {"order_id": 140, "released": true, "strike": false}`
- **Errors:** `401`. `404 {"detail": "Delivery not found."}` (not yours, or already released) or `404 {"detail": "Order not found."}`. `409 {"detail": "A Delivery can't be released once it is picked up."}`.

### Conversations and notifications (mounted at the end of this router)

- `/api/movers/conversations/...` (list/create, messages, unsend a message, uploads, images, read, block, report), authenticated with the Mover JWT. See [Conversations](#conversations-all-roles).
- `/api/movers/notifications/...` (list, unread-count, read-all, `{id}/read/`), authenticated with the Mover JWT. See [Notifications](#notifications-all-roles).
- Also `/api/movers/sms-settings/`, `map-pins/`, `devices/`, `push-settings/` and `ratings/…`, as under every role prefix (and under the deprecated `/api/logistics/`). See [SMS](#sms-all-roles), [Map pins](#map-pins-registering-without-one-adding-it-later-capstone-ticket-48), [Push notifications](#push-notifications-all-roles) and [Ratings](#ratings-all-roles).

---

## Payments webhook (`/api/payments/`)

Buyers pay for v3 Orders with `POST /api/businesses/v3/orders/{id}/pay/`
([above](#post-apibusinessesv3ordersorder_idpay)). Farm to Home collects each
Payment and sends **Payouts** out of it: the Farmer's share (quantity ×
Agreed Price) as soon as the Payment clears (a Preorder's too: since ticket 41
nothing waits for the Crop Stage), and the Delivery Fee to whoever carried the Order once it
is Completed. Payouts go to GCash through the same gateway. v3 makes no
refunds (ADR 0005, ticket 47). Code: `payments/` (`views.py`, `service.py`,
`payouts.py`); only `payments/xendit.py` knows Xendit's formats.

⚠ **Check every Xendit field name in the Xendit sandbox before go-live**
(e-wallet charges, Payouts API v2 and their webhooks). They
follow Xendit's documentation but have not been called against Xendit.

#### POST /api/payments/xendit/webhook/
Xendit calls this when a charge or Payout changes. Register
`https://<your host>/api/payments/xendit/webhook/` in the Xendit dashboard for
e-wallet and Payout callbacks.
- **Auth:** the `x-callback-token` header must equal the server's `XENDIT_CALLBACK_TOKEN` (compared in constant time). No JWT, no CSRF. If the token is wrong, or the server has none, the answer is `401 {"detail": "Invalid callback token."}` and nothing is read.
- **Throttle:** `payment_webhook_ip` (600/**minute** per IP, `THROTTLE_PAYMENT_WEBHOOK_IP`). Requests with a wrong token count too. Xendit sends every callback and retry from a few addresses, so the rate is set well above their volume; a `429` is retried by Xendit like any other non-2xx answer.
- **Request:** Xendit's JSON event `{"event": "...", "data": {...}}`. Which kind it is:
  1. **Refund:** `event` contains `refund`, or `data.id` starts with `ewr_` (a refund Staff made by hand in Xendit). Never read as a charge: `{"outcome": "ignored"}`.
  2. **Charge:** any other `event` starting with `ewallet.` (for example `ewallet.capture`). Matched by `data.reference_id` (our `fth-order-<id>-…`); the amount is `data.capture_amount` or `data.charge_amount`.
  3. **Payout:** `event` starts with `payout.`. Matched by `data.reference_id` (our `fth-payout-<id>-<attempt>`).
  4. Anything else: `{"outcome": "ignored"}`.

  `data.status` `SUCCEEDED` means succeeded; `FAILED` (and `VOIDED` for charges, `CANCELLED` for Payouts) means failed; anything else is treated as pending.
- **Repeats:** every event is stored once in `PAYMENT_GATEWAY_EVENTS`, keyed by Xendit's `webhook-id` header (or `<data.id>:<status>` without it), in the same transaction that applies it. A repeat returns `{"outcome": "duplicate"}` and changes nothing; an event whose processing failed is not remembered, so its retry is applied.
- **Unknown target:** an event for a Payment or Payout we can't find returns **`409 {"outcome": "unknown"}`** and is not remembered, so Xendit retries it (a confirmation can arrive before we have saved our own record).
- **Response:** otherwise `200 {"outcome": "<word>"}` once the token is good:

| Kind | Outcome | Meaning |
|---|---|---|
| Charge | `paid` | The Payment succeeded. An Arrived delivered Order or a Picked Up Buyer Pickup became **Completed** (exactly once, recorded by `system`; the Buyer, the Farmer and any Mover who carried it get `order.completed`). The Farmer's Payout and the Delivery Fee Payout (to whoever carried it; none for a Buyer Pickup) are scheduled, once each. |
| Charge | `flagged` | The money arrived but completes nothing, and nothing is refunded: the Payment is flagged `needs_attention` for Staff, who sort it out by hand. Three cases: the Order can't be paid any more (for example withdrawn, cancelled, or already completed by another Payment): the Payment stays `succeeded`, the Order is unchanged and no Payout is scheduled; or it cleared while a reported Problem waited for Staff, or for an amount the Buyer no longer owes after Staff settled the Problem: the Payment is set `failed` with `failure_reason` `Cleared while a reported Problem waited for Staff.` / `Cleared for an amount the Buyer no longer owes.` and the Order is unchanged, so the Buyer can still pay what Staff settled. Was `refund` before ticket 47. |
| Charge | `failed` | The Payment failed; the Order stays Arrived (or Picked Up), so the Buyer can pay again. |
| Charge | `already` | The Payment had already succeeded. |
| Charge | `mismatch` | The amount, currency or Xendit charge id does not match the Payment; ignored and logged. |
| Payout | `succeeded` | Paid out; the recipient gets `payout.sent` with the masked number. |
| Payout | `failed` | Failed; Staff see it on the Payouts page and can retry. |
| Any | `already` / `ignored` / `duplicate` | Already settled / pending or unrecognised / repeat. |
| Any | `unknown` (status `409`) | No matching record yet (logged); not remembered, so the gateway retries. |

- **Errors:** `400 {"detail": "Invalid JSON."}`; `401` (bad token).

**Live money is switched off.** Only Xendit test keys (`xnd_development_…`)
work until `PAYMENTS_LIVE_MODE` is set on the server; with a live key and the
flag off, `pay/` answers 503.

**Fake GCash (local development only).** `GET, POST /api/payments/fake-gcash/{reference_id}/` and `GET, POST /api/payments/fake-gcash/payouts/` are HTML pages for trying the payment flow on a laptop without Xendit (`payments/fake_gcash.py`, `payments/fake_gcash_views.py`). Apps never call them. They need `DEBUG` on **and** `PAYMENTS_GATEWAY=fake`, so they never run on Render, where `DEBUG` is off; otherwise both answer 404 (and with `PAYMENTS_GATEWAY=fake` but `DEBUG` off, `pay/` answers 503 "Fake GCash only runs with DEBUG on."). With them on, `pay/`'s `checkout_url` points to the checkout page, whose **Pay** applies the charge as the webhook would and whose **Decline** fails the Payment; the payouts page marks fake Payouts received or failed. They have no auth, which is why they need `DEBUG`.

---

## Conversations (all roles)

The same routes are mounted under each role prefix, and each prefix only accepts that role's JWT:

| `{role}` prefix | accepted token |
|---|---|
| `/api/farmers/` | farmer JWT (`FarmerJWTAuthentication`) |
| `/api/businesses/` | buyer JWT (`BuyerAuthentication`) |
| `/api/movers/` (and the deprecated `/api/logistics/`) | Mover JWT (`MoverAuthentication`) |

Every conversation response carries `Cache-Control` headers that prevent caching (`never_cache`).

**Rules**
- **Who can message whom:** a conversation always has exactly two users **with different roles**: farmer ↔ buyer, farmer ↔ Mover Manager, or buyer ↔ Mover Manager. Two users of the same role cannot talk, and nobody can message themselves. The recipient must be verified and not deleted.
- **Mock buyers:** farmers can create simulated buyer accounts (`farmers/mock_buyers.py`). They cannot be chosen as `recipient_id` (404). A conversation that involves a mock buyer is visible only to the farmer who owns it, and it disappears (404, excluded from the list) while the mock buyer is being deleted.
- **One conversation per pair:** creating a conversation that already exists returns the existing one.
- **Blocking:** either participant can block the other. While **either** side has a block, **or** the other participant is unavailable (deleted, unverified, same role or no role), `blocked` is `true`, and sending a message or requesting an image slot gives 403 `{"detail": "Messaging is unavailable."}`. Reading history and viewing images still work. Only your own block can be removed.
- **Not a participant / unknown id:** 404 on every `{conversation_id}` route.

**Conversation object**
```json
{"conversation_id": 8,
 "participant": {"user_id": 12, "name": "Juan Dela Cruz", "role": "Farmer", "verified": true,
                 "is_mock": false, "mock_buyer_id": null},
 "blocked": false, "blocked_by_me": false, "unread_count": 3,
 "last_message": {"body": "Is Order #12 ready?", "created_at": "2026-12-17T06:30:00Z",
                  "from_me": false, "image_count": 0, "unsent": false}}
```
- `participant.role` is `Farmer`, `Bulk_Buyer` or `Mover_Manager` (was `Logistics_Manager` before the rename). `name` is first, middle and last name joined, or the username when those are empty. For a mock buyer, `verified` is false, `is_mock` is true and `mock_buyer_id` is set.
- When the other user is deleted or unverified, `participant` is only `{"name": "Unavailable user", "role": null, "verified": false}`. **There is no `user_id` in that case.**
- `unread_count` counts messages from the other user with an id above your read pointer.
- `last_message` is the latest message, for a preview and a time in the list: `body` (its first 140 characters; empty for a photo-only message), `created_at`, `from_me` (you sent it) and `image_count`. It is `null` before the first message (added 2026-12-18, UI refresh ticket 07). `unsent` (added 2026-12-20, capstone ticket 36) is true when that message was unsent: then `body` is `""` and `image_count` is 0; show "Message unsent" (or "You: Message unsent").

**Message object**: `{"message_id": 55, "sender_id": 12, "body": "Hello", "created_at": "…", "images": [{"image_id": 3}], "unsent": false, "unsent_at": null, "unsend_until": "2026-12-20T06:45:00Z"}`. `sender_id` can be null if the sender row was removed.
- `unsent`, `unsent_at` and `unsend_until` were added 2026-12-20 (capstone ticket 36). `unsend_until` is the last moment the sender may unsend the message (`created_at` + `MESSAGE_UNSEND_MINUTES`, 15 by default); `null` once it is unsent. Offer **Unsend** only on your own message (`sender_id` is you) while now is before `unsend_until`.
- An **unsent message** keeps its place, id and `created_at`, but `body` is `""` and `images` is `[]` for both people; show "Message unsent" instead of the bubble's text. Its images' `images/{image_id}/` route answers 404. Staff still see the text and images on the message report page.

#### GET {role}/conversations/
List my conversations, newest conversation first (ordered by conversation id, **not** by latest message).
- **Auth:** the role's JWT (Bearer)
- **Pagination:** opt-in `?limit=&offset=`
- **Response:** 200 `[conversation, ...]` or a paginated envelope.

#### POST {role}/conversations/
Open (or fetch) the conversation with a user.
- **Auth:** the role's JWT (Bearer)
- **Request:** `recipient_id` (int, ≥ 1, required). Get it from listing `farmer_id`, order `farmer_id` / `buyer_id` / `delivery_manager_id`, or the `manager_id` from `delivery-companies/`.
- **Response:** 201 conversation object when it was created, 200 when it already existed. Blocks are not checked here.
- **Errors:** 400 validation. 404 `{"detail": "Recipient is unavailable."}`: unknown, unverified or deleted user, yourself, the same role as you, a user with no recognized role, or a mock buyer.

#### GET {role}/conversations/{conversation_id}/messages/
Fetch messages in ascending id order, at most **100** per call.
- **Auth:** the role's JWT (Bearer)
- **Query:** `after` (int ≥ 0, default 0): returns messages with `message_id > after`. This is a **cursor**, not limit/offset pagination. To load history, call with `after=0`, then repeat with the last `message_id` you received until you get fewer than 100. To poll for new messages, pass the newest id you have.
- **Response:** 200 `[message, ...]` (plain array).
- **Errors:** 400 `{"after": "Provide a nonnegative message ID."}`. 404.
- A message unsent after you fetched it does not come back with `after`: reload the conversation from `after=0` when you open it to show which messages were unsent since.

#### DELETE {role}/conversations/{conversation_id}/messages/{message_id}/
Unsend one of my own messages (capstone ticket 36). Both people then see it as "Message unsent", with no text and no images; Staff keep its text and images for reports, so a message already reported can still be unsent and the report keeps its copy.
- **Auth:** the role's JWT (Bearer)
- **Time limit:** until the message's `unsend_until`, `MESSAGE_UNSEND_MINUTES` (default 15) after it was sent.
- **Works while blocked:** yes; unsending only removes content.
- **Response:** 200 message object (`unsent: true`, `body: ""`, `images: []`, `unsent_at` set, `unsend_until: null`). Unsending a message that is already unsent answers 200 with the same object, even after the limit, so a retry is safe. The other person gets no notification.
- **Errors:** 403 `{"detail": "Only the sender can unsend a message."}` (the other person's message). 404 (not a participant, or the message is not in this conversation). 409 `{"detail": "This message can no longer be unsent."}` (past `unsend_until`).

#### POST {role}/conversations/{conversation_id}/uploads/
Get a presigned R2 slot for one message image.
- **Auth:** the role's JWT (Bearer)
- **Request:**

| field | type | required | rules |
|---|---|---|---|
| content_type | string | yes | `image/jpeg`, `image/png` or `image/webp` |
| size | int | yes | bytes, 1 to 5 MB (5242880) |

- **Response:** 200 `{"purpose": "message:8", "upload_url": "https://…", "upload_headers": {"Content-Type": "image/png"}, "upload_token": "…", "expires_in": 600, "max_bytes": 5242880}`. `PUT` the bytes to `upload_url` with `upload_headers`. The URL lasts 600 s and is bound to the exact size. The token lasts 1 hour and is valid only for this conversation and this user.
- **Errors:** 400 `{"detail": "Only JPG, PNG or WebP images are allowed."}` / `"Files must be 5 MB or smaller."` / validation. 403 `{"detail": "Messaging is unavailable."}`. 404. 503 `{"detail": "Image storage is unavailable."}`.

#### POST {role}/conversations/{conversation_id}/messages/
Send a message with text and/or up to 5 images.
- **Auth:** the role's JWT (Bearer)
- **Request:**

| field | type | required | rules |
|---|---|---|---|
| body | string | no | max 4000, blank allowed |
| uploads | list of strings | no | max 5 `upload_token`s from this conversation's `uploads/`, each used once |

At least one of these must be present: non-blank `body` or one upload.
- **Response:** 201 message object. The images are copied to permanent storage. The recipient gets a `message.received` notification, unless one for this conversation is still unread.
- **Errors:** 400 `{"non_field_errors": ["Provide text or at least one image."]}`, `{"detail": "Each image can be attached only once."}`, `{"detail": "Image upload is not valid for this conversation."}` (wrong conversation, wrong user or not an image), `{"detail": "Upload token is invalid or expired."}`, or an R2 verification message (`"A document was not uploaded. Upload it again."`, size/type mismatch, `"The uploaded file changed. Upload it again."`; the wording comes from the shared R2 helper and says "document"; also `"An uploaded file does not match its file type."` and `"Document storage is unavailable. Try again."`), or `{"uploads": ["Ensure this field has no more than 5 elements."]}` for more than 5 uploads. 403 `{"detail": "Messaging is unavailable."}` (blocked; this is checked after the uploads are verified). 404. 409 `{"detail": "An image upload was already used."}`. 503 `{"detail": "Image storage is unavailable."}`.

#### GET {role}/conversations/{conversation_id}/images/{image_id}/
Get a short-lived link to view one message image.
- **Auth:** the role's JWT (Bearer)
- **Response:** 200 `{"url": "https://…"}` (presigned GET, valid 300 s; fetch a new one when it expires).
- **Errors:** 404 (not a participant, the image is not in this conversation, or its message was unsent). 503 `{"detail": "Image storage is unavailable."}`.

#### POST {role}/conversations/{conversation_id}/read/
Move my read pointer forward.
- **Auth:** the role's JWT (Bearer)
- **Request:** `message_id` (int ≥ 1, required; must be a message in this conversation)
- **Response:** 200 `{"read_through": 55}`. The pointer only moves forward (`max(old, message_id)`), so sending an older id is harmless and returns the current pointer. Send the newest id you have shown. This does **not** mark the `message.received` notification as read; use the notification endpoints for that.
- **Errors:** 400 validation. 404 (conversation or message).

#### POST {role}/conversations/{conversation_id}/block/
Block the other participant. Idempotent. While either of the two blocks the other, they also do no new business together (a [Block](GLOSSARY.md), business blocks tickets 01 and 02): a Buyer doesn't see or order a blocked Farmer's Listings or profile; a Mover doesn't see, isn't told of (`load.ready`) and can't choose an Open Delivery whose Farmer or Buyer is the other person; a Buyer can't name a blocked Mover on a v1/v2 Order. Each answers as if the thing weren't there; Orders and Deliveries already made carry on. See each route.
- **Auth:** the role's JWT (Bearer)
- **Response:** 200 conversation object (`blocked: true`, `blocked_by_me: true`).
- **Errors:** 404 (including `{"detail": "Participant is unavailable."}` when the other user row no longer exists).

#### DELETE {role}/conversations/{conversation_id}/block/
Remove my block. The other side's block, if any, stays. Once neither blocks the other, what the block hid shows again on the next request.
- **Auth:** the role's JWT (Bearer)
- **Response:** 200 conversation object.
- **Errors:** 404.

#### POST {role}/conversations/{conversation_id}/report/
Report the conversation to staff.
- **Auth:** the role's JWT (Bearer)
- **Request:** `reason` (string, required, not blank, max 2000)
- **Response:** 201 `{"report_id": 4}`
- **Errors:** 400 validation. 404.

---

## Notifications (all roles)

Mounted under `/api/farmers/`, `/api/businesses/` and `/api/movers/` (and the deprecated `/api/logistics/`), each with that role's JWT. A user only ever sees their own notifications. Rows are created in the same database transaction as the event, so a rolled-back action leaves no notification. Email (only for kinds marked email below), and any other configured channel (`NOTIFICATION_CHANNELS`), is sent after commit. A failed channel is logged and does not affect the request.

**Notification object**
```json
{"notification_id": 31, "kind": "order.placed", "title": "New reservation: 10.00 kg of Tomato",
 "body": "Order #101. The stock has been reserved for the buyer.", "data": {"order_id": 101},
 "created_at": "2026-12-08T03:12:00Z", "read_at": null, "order": null}
```
`order` (UI refresh ticket 19): when `data.order_id` names a v3 Order the user is a party of, the Order as that role's API shows it **now** (Buyer and Farmer: as in `GET v3/orders/`; Mover: as a chosen Delivery in `GET v3/deliveries/`, while the Mover still carries or carried it), so an old notification can show the Order's current state. Otherwise `null`.

#### GET {role}/notifications/
My inbox, newest first.
- **Auth:** the role's JWT (Bearer)
- **Query:** `unread=1` or `unread=true` for unread only (any other value is ignored). Opt-in `?limit=&offset=`.
- **Response:** 200 `[notification, ...]` or a paginated envelope.

#### GET {role}/notifications/unread-count/
- **Auth:** the role's JWT (Bearer)
- **Response:** 200 `{"unread": 4}`

#### POST {role}/notifications/{notification_id}/read/
Mark one notification as read. Idempotent: `read_at` keeps its first value.
- **Auth:** the role's JWT (Bearer)
- **Response:** 200 notification object.
- **Errors:** 404 when it is not yours or does not exist.

#### POST {role}/notifications/read-all/
Mark every unread notification as read.
- **Auth:** the role's JWT (Bearer)
- **Response:** 200 `{"marked_read": 4}`

### Notification kinds

The v3 Order kinds' titles and bodies come from one table of Order notices and the message catalogue (architecture ticket 06); they read word for word as before, and a push shows the same title and body. Show `title` and `body` as given; don't parse them.

| kind | recipient | `data` | when it fires | email |
|---|---|---|---|---|
| `account.approved` | applicant (any role) | `{"purpose": "verification"}`; farmers can also get `"recovery"` | staff approve a verification request (`shared/code_workflows.review_account_code_request` for Buyers and Mover Managers) or a farmer code request (`farmers/workflows.py`). Body: a code will be mailed | yes |
| `account.rejected` | applicant (any role) | `{"purpose": …}` (same as above) | staff reject the request. Body is `"Reason: <reason>"` | yes |
| `account.verified` | the user | `{}` | the account becomes verified: a successful `verify-code/` (all roles), or staff manual verification | no |
| `documents.requested` | farmer | `{"request_ids": [int, ...]}` | staff ask a farmer for more documents (`farmers/workflows.py`). Body is the staff message | yes |
| `order.placed` | farmer who owns the crop | `{"order_id": int}` | a buyer places an order (V1 or V2). Title: `New reservation: <qty> kg of <crop>` | no |
| `delivery.assigned` | Mover Manager of the chosen Mover | `{"order_id": int}` | an order is placed with `delivery_company_id` | no |
| `order.cancelled` | farmer, plus the Mover Manager when a Mover was assigned (v1/v2); Buyer, Farmer and any Mover holding the Delivery (v3) | `{"order_id": int}` (v3 adds `"version": 3`) | the buyer cancels a v1/v2 order; Staff cancel a v3 Order, the Buyer cancels an unchosen Delivery, or the system cancels an unchosen Delivery whose Buyer didn't answer within 2 days (to the Buyer and the Farmer; free, no Strike). The Buyer's body says nothing was paid, and whether Staff recorded a Strike; a Mover who already picked it up is told no Delivery Fee is paid | no |
| `order.proposed` | Farmer who owns the Listing | `{"order_id": int, "version": 3}` | a Buyer proposes a v3 Order. Title: `New order proposal: <qty> kg of <crop>` | no |
| `order.accepted` | Buyer | `{"order_id": int, "version": 3}` | the Farmer accepts. Body gives the Pickup Date and the total, to pay once it has arrived (or once collected, for a Buyer Pickup) | no |
| `order.declined` | Buyer | `{"order_id": int, "version": 3}` | the Farmer declines. Body includes the reason, if any | no |
| `order.withdrawn` | Farmer, and the Mover who chose it | `{"order_id": int, "version": 3}` | the Buyer withdraws a Proposed or Accepted Order | no |
| `order.lapsed` | Buyer and Farmer | `{"order_id": int, "version": 3}` | a Buyer Pickup was not collected within 3 days after its Pickup Date, or after the Buyer switched to it (ticket 45); the Buyer's body says they have a Strike | no |
| `order.payment_requested` | Buyer | `{"order_id": int, "version": 3}` | a delivered Order is marked Arrived (produce plus Delivery Fee; ticket 40), or the Farmer marks a Buyer Pickup Picked Up (produce only; ticket 39). The body gives the amount to pay | no |
| `order.payment_reminder` | Buyer | `{"order_id": int, "version": 3}` | 4 hours before the 24 hours to pay run out, once per Order (ticket 43) | no |
| `order.payment_overdue` | Buyer | `{"order_id": int, "version": 3}` | the 24 hours to pay ran out: a Strike was recorded and the Buyer can't propose new Orders until they pay (ticket 43) | no |
| `order.unpaid` | Buyer, Farmer and whoever carried it | `{"order_id": int, "version": 3}` | Staff closed an overdue Order as Unpaid; it can't be paid and no Payout is made (ticket 43); the Buyer's body says they can't propose until Farm to Home lifts the block | no |
| `preorder.short` | Farmer, and the Buyer of each short Preorder (Buyers since architecture ticket 06) | Farmer: `{"crop_id": int, "order_ids": [int, ...]}` (the short Preorders); Buyer: `{"order_id": int, "version": 3}` | the stock entered for a Crop does not cover its accepted Preorders; stock is set to 0 and Staff are emailed. The Farmer's body lists each short Order and by how many kg; the Buyer's (title `Order #12: the harvest is short of your Preorder`) says how many kg of theirs the harvest covers and that Staff will contact them | no |
| `order.picked_up` | Buyer; and the Farmer when a Mover marks it (capstone ticket 27) | `{"order_id": int, "version": 3}` | the Mover marks it Picked Up, or the Farmer marks a Farmer-delivered Order Picked Up. The Farmer's title names the Mover. A Farmer marking a **Buyer Pickup** collected sends `order.payment_requested` instead | no |
| `order.problem` | Farmer, and the Mover if one carried it | `{"order_id": int, "version": 3}` | the Buyer reports a problem | no |
| `order.problem_settled` | Buyer, Farmer, and the Mover if one carried it and the Order has a Delivery Fee | `{"order_id": int, "version": 3}` | Staff settle a reported problem: what the Buyer now pays and by when, or each recipient's Payout (ticket 44) | no |
| `order.completed` | Buyer, Farmer, and the Mover if one carried it | `{"order_id": int, "version": 3}` | the Buyer's Payment clears (an Arrived Order or a Picked Up Buyer Pickup), or Staff settle a reported problem at nothing | no |
| `order.shared_pickup_suggested` | Farmer | `{"order_id": int, "version": 3}` | **once per Order** (capstone ticket 28), after a Farmer accepts an Order a Mover carries: to the Farmer of each Open Delivery (not yet chosen by a Mover) that now has other Farms in the same town shipping to the same drop-off area in its window (`pooling.nearby_farms` above 0), and whose Farmer has not said yes to Shared pickup. That is the accepted Order and the nearby ones it joined. Body: the counts (never which Farms) and "Orders open to shared pickup are shown to Movers first, so yours may be picked up sooner." Open the Order's Shared pickup panel on tap | no |
| `order.rate_requested` | Buyer, Farmer, and the Mover if one carried it | `{"order_id": int, "version": 3, "rate_by": "YYYY-MM-DD"}` | the Order completes (however it completes). Title `How did Order #12 go?`, body `Rate it by Dec 27.`; `rate_by` is the last Manila day to rate (capstone ticket 37; see Ratings) | no |
| `rating.comment_not_shown` | the Rating's writer | `{"order_id": int, "rating_id": int}` | Staff rejected their comment. Title `Your comment is not shown`; the body gives the reason and, within the 7 days, the last day to rewrite it (capstone ticket 39). Open the Ratings on Profile | no |
| `rating.reviewed` | the person rated who asked for a Rating Review | `{"order_id": int, "rating_id": int}` | Staff decided the Rating Review: title `Rating changed after review` or `Rating kept after review`, the body says what was removed or Staff's note (capstone ticket 39). Open the Ratings on Profile | no |
| `rating.due` | Buyer, Farmer, and the Mover if one carried it | `{"order_id": int, "version": 3, "rate_by": "YYYY-MM-DD"}` | day 3 after the Order completed (from 08:00 Manila), once, to each of them still owing a Rating on it. Title `Rate your Orders to keep using Farm to Home`, body `Order #12 is waiting for your Rating. Rate it or skip it by Dec 27.` Open the rating screen (capstone ticket 40; see Ratings Due) | no |
| `delivery.chosen` | Buyer and Farmer | `{"order_id": int, "version": 3}` | a Mover chooses the Open Delivery (title names the Mover) | no |
| `delivery.released` | Buyer and Farmer | `{"order_id": int, "version": 3}` | the Mover releases the Delivery, or Staff record a no-show; it is open again | no |
| `load.ready` | Mover Manager | `{"order_ids": [int, ...], "version": 3}` | a Consolidation Group became a Ready Load and every Delivery in it passes the Mover's saved Open Delivery filters (no saved filters: every Ready Load). With `fits_my_vehicles` saved, the whole group must also fit one of the Mover's Vehicles as one load (capstone ticket 34). Once per Mover per group (the same Orders); a group that gains or loses a Delivery is announced again. Each Mover hears of the groups their own `open-deliveries/groups/` shows: a Mover blocked with an Order's Farmer or Buyer, either way, is told of the Ready Loads the rest make, never of one that needs that Order (business blocks ticket 02). Sent when a Farmer accepts an Order a Mover carries, a Delivery is given back, or Staff change a threshold (capstone ticket 11) | no |
| `delivery.unchosen` | Buyer and Farmer | `{"order_id": int, "version": 3}` | on the Pickup Date no Mover has chosen it (Buyer: cancel or switch to Buyer Pickup), and again when the Buyer switches to Buyer Pickup | no |
| `payout.needs_number` | Farmer or Mover Manager | `{"order_id": int}` | a Payout is waiting because they have no Payout number (once per Payout) | yes |
| `payout.sent` | Farmer or Mover Manager | `{"order_id": int, "payout_id": int}` (`payout_id` since capstone ticket 15) | a Payout succeeded (body shows the masked number) | no |
| `payout_number.requested` / `.approved` / `.rejected` | Farmer or Mover Manager | `{}` | a Payout number change is requested, approved or rejected by Staff (with the reason) | yes |
| `trip.planned` | buyer and farmer of every order on the trip | `{"order_id": int, "trip_id": int}` | a Mover Manager creates a **v1** trip (`POST trips/`, status 1). `POST v3/trips/` sends none | no |
| `trip.in_transit` | same | same | a v1 trip's status changes to 2 (`PATCH trips/{id}/`) | no |
| `trip.completed` | same | same | a v1 trip's status changes to 3. The reservations become `delivered` | no |
| `crop_type.approved` | the Farmer who proposed it | `{"crop_type_id": int}` | Staff approve a Proposed Crop Type (capstone ticket 43). Title `<crop type> is approved` (the name Staff approved) | no |
| `crop_type.rejected` | same | `{"crop_type_id": int}` | Staff reject it. Title `<crop type> was not approved`, body `Reason: <reason> Your Crops keep it, but it can't be listed: change their crop type to list them.` | no |
| `crop_type.matched` | same | `{"crop_type_id": int, "matched_to": int}` | Staff match it to an existing crop type. Title `<proposed> is now <crop type>`; the Farmer's Crops now use `matched_to` | no |
| `map_pin.missing` | Farmer, Buyer or Mover Manager | `{"needed": [{"kind", "address_id", "label", "farm_id", "needed_for"}, ...]}` (as `map-pins/` `needed`) | the Account became Verified while a Farm, its Business or its company address still has no map pin (capstone ticket 48). Once per Account. Title `Add your map pin`; the body says what waits and how to add it. Open the "Add map pin" screen | no |
| `strike.reviewed` | the Buyer, or the Mover Manager, whose Strike it is | `{"strike_id": int, "order_id": int}` | Staff decided the Strike Review (UI refresh ticket 20; Movers since architecture ticket 07): title `Strike removed after review` (body: it no longer counts, plus Staff's note if any) or `Strike kept after review` (body: Staff's reply and what to do now). Open the Strikes on Profile | yes |
| `strike.recorded` | the Mover Manager | `{"strike_id": int, "order_id": int}` | Staff recorded the Mover's no-show (architecture ticket 07). Title `No-show Strike on Order #12`; the body says the Delivery is open for other Movers again, what to do now, and that a review may be asked on Profile within 30 days. Open the Strikes on Profile | no |
| `message.received` | the other conversation participant | `{"conversation_id": int}` | a message is sent. **At most one unread notification per conversation:** no new one is created while an unread one for that conversation exists. Title: `New message from <name>` | no |

The buyer does not get a notification for v1/v2 orders they place or cancel themselves. A buyer can get the `account.*` kinds, the v3 `order.*` kinds except `order.proposed`, `order.withdrawn`, `order.problem` and `order.shared_pickup_suggested`, the `delivery.chosen` / `released` / `unchosen` kinds, `preorder.short` (since architecture ticket 06), `strike.reviewed`, `rating.comment_not_shown`, `rating.reviewed`, `rating.due`, `map_pin.missing`, `trip.*` (v1 trips only) and `message.received`. Account notifications sent before verification are in the inbox once the user can log in. Email goes to the user's non-deleted email addresses, or, for Mover Managers with none, to the Mover's contact email.

---

## Ratings (all roles)

Capstone ticket 37 (see GLOSSARY.md: Rating). After a v3 Order reaches **Completed**, each party rates the others within 7 days. The rules live on the server (`businesses/ratings.py`); the app only shows them.

**Mobile developers, read this first:**
- **Never show the App Store or Play review prompt** (`SKStoreReviewController`, Play In-App Review) during the rating flow or right after someone rates or skips. A Rating here is of another person on an Order, not of the app; mixing the two confuses people and breaks the store rules on asking for reviews.
- A Rating is hidden from the person rated until both have answered each other, or the 7 days end. Say so next to the Save button ("Hidden until they rate you, or until Dec 27 ends").
- Comments are checked by Staff before anyone but their writer sees them (ticket 39). Show the writer "Waiting for Staff" until then. A comment Staff did not show reads "Not shown" with the reason, and its writer can rewrite it within the 7 days (see "Comment approval" below).
- The person rated can ask for one **Rating Review** per Rating (ticket 39; see below). Put "Ask for a review" on each Rating in `received/` whose `can_ask_review` is true.
- **Ratings Due (ticket 40):** from day 3 after an Order completes, the person is asked to rate or skip before they make a New Commitment. Show the rating screen when the app opens and after sign-in; handle `403 ratings_pending` on the New Commitments. See [Ratings Due](#ratings-due-rate-or-skip-first) below.

**Who rates whom:**
- Buyer → Farmer, and → Mover when a Mover carried the Order.
- Farmer → Buyer, and → Mover.
- Mover → Buyer and → Farmer.
- No Mover on the Order (a Buyer Pickup, or the Farmer delivered) means no Mover Ratings.

**The window:** in Manila days. An Order completed on Dec 20 can be rated until the end of Dec 27 (`rate_by`); from 00:00 Manila time on Dec 28 nobody can rate it and every Rating on it is revealed.

**An answer:** 1 to 5 stars with an optional comment of up to 500 characters, or "No opinion" (no stars, no comment). "No opinion" is an answer: it reveals the other person's Rating, and it never counts in an average.

**Changing:** a Rating with stars can be changed until it is revealed, then it is fixed (`409`). A **No opinion** answer (a skip) is final at once: it cannot be changed (`409`), and its `can_change` is `false`. A changed comment waits for Staff again.

**Never more than an opinion:** a Rating never makes a Strike, never blocks the person rated, and never changes an Order, a Pickup Date or a Payout.

**Averages:** the average of revealed Ratings with stars, to one decimal, shown once a person has at least 3. The average, like the kg in Ratings bodies (Orders to rate, Ratings Due, `403 ratings_pending`), is a JSON number (`4.3`, `10.0`), never a string. Below 3, others see `null`. A **rating summary**, wherever another person's average appears:
```json
{"average": 4.3, "count": 7,
 "comments": [{"comment": "Always on time", "from": "a Buyer", "stars": 5, "at": "2026-12-22T04:00:00Z"}]}
```
- `comments`: the latest 5 approved comments.
- `from`: the writer's role ("a Buyer", "a Farmer", "a Mover"), never their name, or "a former user" once their Account is deleted. A deleted Account's stars stay in the averages.

Where summaries appear:
| field | where | who sees it |
|---|---|---|
| `farmer_rating` | each Listing of `GET /api/businesses/v3/listings/` | Buyers |
| `buyer_rating` | each Order of `GET /api/farmers/v3/orders/` and its detail | Farmers |
| `buyer_rating`, `farmer_rating` | each item of `GET /api/movers/open-deliveries/` | Movers |
| `mover.rating` | `mover` of a Buyer's or Farmer's v3 Order a Mover chose | Buyer and Farmer, information only |

**What it was about (`about`):** each Rating keeps a copy of its Order's details from when it was given, so the person rated can see where things went wrong. Only the person rated (in `received/`) and Staff see it; the writer and everyone else never do.
- On a Mover: `{"mover": "Haul Co", "trip_id": 31, "driver": "Dan Cruz", "vehicle": {"name": "Isuzu Elf", "plate": "TRK 321"}}` (`driver` and `vehicle` are `null` when not recorded).
- On a Farmer: `{"farm": "Dela Cruz Farm", "crop": "Tomato", "freshness_at_pickup": {"level": "fresh", "best_before": "2026-12-25"}, "pickup_date": "2026-12-18"}`.
- On a Buyer: `{"dropoff": "Reyes Grocery, City of San Fernando", "pickup_date": "2026-12-18", "paid_on_time": true}` (`dropoff` is `null` for a Buyer Pickup).

**My Rating object** (what the writer sees of their own answer; no `about`):
```json
{"rating_id": 5, "order_id": 12, "rated": "farmer", "stars": 4, "no_opinion": false,
 "comment": "Good tomatoes", "comment_state": "pending",
 "given_at": "2026-12-20T05:00:00Z", "changed_at": null,
 "revealed": false, "revealed_at": null, "can_change": true}
```
`comment_state`: `null` (no comment), `pending` (waiting for Staff), `approved`, `rejected` ("Not shown") or `removed` (Staff removed it after a Rating Review). Ticket 39 adds to every My Rating object:
```json
{"comment_not_shown_reason": "abusive", "comment_not_shown_reason_text": "Abusive or insulting",
 "comment_not_shown_note": null, "can_rewrite_comment": true}
```
The reason fields are `null` unless `comment_state` is `rejected`. Reasons: `abusive` ("Abusive or insulting"), `personal_details` ("Gives personal details"), `not_about_order` ("Not about this Order"), `other` ("Other", always with Staff's `comment_not_shown_note`). Show the writer "Not shown", `comment_not_shown_reason_text` and the note.

**Order to rate object:**
```json
{"order_id": 12, "crop_name": "Tomato", "quantity_kg": 10.0,
 "completed_at": "2026-12-20T01:00:00Z", "rate_by": "2026-12-27", "open": true,
 "people": [{"rated": "farmer", "name": "Ana Dela Cruz of Dela Cruz Farm", "rating": null, "can_answer": true},
            {"rated": "mover", "name": "Haul Co", "rating": {<my Rating>}, "can_answer": true}]}
```
`name` is the Party name. `can_answer` is false once that Rating is revealed or the window has closed.

The endpoints are mounted under each role: `/api/farmers/ratings/…`, `/api/businesses/ratings/…`, `/api/movers/ratings/…`. **Auth:** the role's JWT (Bearer).

#### GET {role}/ratings/to-give/
The Orders on which the person can still give or change a Rating, newest completed first: Orders to rate. An Order leaves the list once every Rating the person gave on it is revealed, or its window closes.

#### GET {role}/ratings/orders/{order_id}/
One Order to rate, for an Order the person is on, even once its window closed (`open: false`). 404 for an Order they are not on.

#### PUT {role}/ratings/orders/{order_id}/{rated}/
Give or change one Rating. `rated` is `buyer`, `farmer` or `mover`.
- **Request:** `{"stars": 4, "comment": "Good tomatoes"}` (comment optional), or `{"no_opinion": true}`.
- **Response:** 201 My Rating object when given, 200 when changed. `revealed: true` when the other person had already answered: both Ratings are now shown.
- **Errors:** 404 `{"detail": "Not found."}` for a `rated` word other than `buyer`, `farmer` or `mover` (checked first). Then the 400s, before any 404 or 409 below: no answer or stars outside 1 to 5 (`{"stars": [...]}`), stars with `no_opinion` (`{"no_opinion": ["Give stars or \"No opinion\", not both."]}`), a comment with `no_opinion` or a comment over 500 characters (`{"comment": [...]}`). 404 `{"detail": "Order not found."}` when the person is not on the Order, or `{"detail": "There is no one to rate as that on this Order."}` (no Mover, or themselves). 409 before the Order is Completed, once the 7 days ended, once the Rating is revealed, or when the person already answered No opinion (a skip is final).

#### GET {role}/ratings/received/
The person's revealed Ratings, newest first; supports `?limit`/`offset`. Each:
```json
{"rating_id": 5, "order_id": 12, "from": "a Buyer", "from_role": "buyer",
 "stars": 2, "no_opinion": false, "comment": null,
 "revealed_at": "2026-12-21T03:00:00Z", "about": {...}}
```
`comment` is shown only once Staff approved it (`null` until then, and for a comment Staff rejected or removed). Ticket 39 adds:
```json
{"stars_removed": false, "comment_removed": false, "can_ask_review": true,
 "review": null}
```
- `stars_removed`: Staff removed the stars after a Rating Review; `stars` is then `null` (with `no_opinion` still false) and they count in no average. Show "Stars removed after a Rating Review".
- `review`: the Rating Review, or `null`: `{"state": "asked" | "removed_stars" | "removed_comment" | "removed_both" | "kept", "state_text": "Stars removed", "reason": "...", "asked_at": "...", "note": "Staff's note", "decided_at": "..." | null}`.
- `can_ask_review`: true while no review was asked and the Rating has stars ("No opinion" has nothing to review).

#### GET {role}/ratings/summary/
The person's own Profile summary: `{"average": 4.3 | null, "count": 2, "shown_from": 3, "comments": [...]}`. `count` is shown even below 3; `average` from 3. `comments` are all approved comments, newest first.

**Notification:** `order.rate_requested` when an Order completes, to each party (see Notification kinds). SMS-only Farmers get it as a text that says how to rate by text: `FTH Order 12: how did 10kg Tomato go? Rate it by 12/27: reply RATE 12 5 (1-5 stars). Ratings help everyone on Farm to Home.` (capstone ticket 41, [SMS Commands](#sms-commands-farmers-by-text)).

### Comment approval and Rating Reviews (capstone ticket 39)

See GLOSSARY.md: Rating Review. The rules are in `businesses/rating_moderation.py`; Staff decide on the dashboard's **Ratings** page.

**Comment approval:** every comment waits for Staff (`pending`) before anyone but its writer sees it; the stars count as soon as the Rating is revealed. Staff **approve** it (shown to the person rated and beside the average) or **reject** it with a reason. The person rated never sees a rejected comment. Its writer sees "Not shown" and the reason, gets the `rating.comment_not_shown` notification, and until the Rating's 7 days end can rewrite it (`PUT given/{rating_id}/comment/`), and it waits for Staff again. Before the Rating is revealed the writer can also just change it with `PUT orders/{order_id}/{rated}/`. A changed comment always waits again.

**Rating Review:** the person rated asks Staff to look again at one revealed Rating they believe is unfair, once per Rating, with a reason. Staff remove its stars (they stop counting in every average), its comment or both, or keep it with a note. The person who asked gets the `rating.reviewed` notification and sees the outcome on the Rating (`review`). There is no time limit for asking. A Rating Review never changes the writer's other Ratings and never blocks anyone.

#### GET {role}/ratings/given/
The Ratings the person gave, newest first: My Rating objects; supports `?limit`/`offset`. Use it for the writer's "Comments not shown" list (`comment_state: "rejected"`), since a revealed Rating leaves `to-give/`.

#### PUT {role}/ratings/given/{rating_id}/comment/
Rewrite a comment Staff did not show.
- **Request:** `{"comment": "Came two hours late"}`; an empty comment removes it. The stars stay as they are.
- **Response:** 200 My Rating object, `comment_state: "pending"` (or `null` when emptied).
- **Errors:** 400 for over 500 characters; 404 for a Rating the person did not write; 409 when the comment is not `rejected`, or the 7 days ended.

#### POST {role}/ratings/received/{rating_id}/review/
Ask for a Rating Review.
- **Request:** `{"reason": "I was on time; the Buyer was not there."}` (required, up to 500 characters).
- **Response:** 201, the Rating as in `received/`, with `review.state: "asked"` and `can_ask_review: false`.
- **Errors:** 400 without a reason or over 500 characters; 404 for a Rating not of the person or not revealed yet; 409 for a second request on the same Rating, or a "No opinion".

### Ratings Due: rate or skip first

Capstone ticket 40 (see GLOSSARY.md: Ratings Due). Rules in `businesses/ratings_due.py`.

**When:** from 00:00 Manila on **day 3** after an Order's `completed_at` (completed Dec 20: from Dec 23) until the person has answered everyone they rate on it (stars or "No opinion"), or until its window closes (00:00 Manila after `rate_by`, Dec 28). Then it ends on its own. Staff are never Accounts and never have Ratings Due. Each person's Ratings Due are their own: other people's answers, good or bad, never hold anyone up.

**What it holds up (`403 ratings_pending`):** only **New Commitments** (GLOSSARY), and only writes (reading always works). Each one's operation asks one check, the New Commitment gate (architecture ticket 02), after the request's field validation (a malformed body still gets its `400`) and before anything else; the same gate gives a Buyer's `payment_overdue` and `unpaid_block` 409s. `PATCH listings/{id}/pricing/` and `PATCH listings/{id}/calendar/` asked it before reading the body until 2026-12-24; they now follow the same order. `POST listings/` and `PATCH listings/{id}/` refuse a negative price or stock before the gate (see [Listing refusals](#listings-calendars-expenses-and-pricing)):
| Role | Endpoints |
|---|---|
| Farmer | `POST listings/`, `PATCH listings/{id}/` (except a body whose only field is `is_active` set to false, in any form the API reads as false: taking a Listing down always works, a rule of the Listing itself; an empty body is refused while due), `PATCH listings/{id}/pricing/`, `PATCH listings/{id}/calendar/`. A Crop's own `PATCH crops/{id}/calendar/` is not held up, nor is deleting a Listing (`DELETE listings/{id}/`, mobile-app asks ticket 01) |
| Buyer | `POST v3/orders/`, `POST v3/orders/batch/`, and the older `POST orders/` and `POST v2/orders/` |
| Mover | `POST open-deliveries/{order_id}/choose/`, `POST open-deliveries/groups/choose/`, `POST v3/trips/`, `POST trips/` |

**What always works, while due:** the steps of an Order already under way (accept, decline, withdraw, pick up, arrive, hand over, release, cancel, a Trip's stops and status), paying, Payouts and the Payout number, reporting a Problem, Strike Reviews (and Rating Reviews, ticket 39), messages, notifications, the Profile, account deletion, and giving Ratings.

**The answer:**
```json
403 {"code": "ratings_pending",
     "detail": "Rate the people on your Completed Orders first, or skip them. Then try again. Ratings help everyone on Farm to Home find people they can trust.",
     "count": 1,
     "orders": [<Order with Ratings Due>]}
```
On `ratings_pending`, open the rating screen with `orders` (no need to fetch again) and keep what the person was doing, so they can send it again once they have answered.

**Order with Ratings Due:** an Order to rate (above) plus `due_since`, the Manila day it became due:
```json
{"order_id": 12, "crop_name": "Tomato", "quantity_kg": 10.0,
 "completed_at": "2026-12-20T01:00:00Z", "rate_by": "2026-12-27", "due_since": "2026-12-23", "open": true,
 "people": [{"rated": "farmer", "name": "Ana Dela Cruz of Dela Cruz Farm", "rating": null, "can_answer": true}]}
```
`rating: null` marks a person still to answer.

**The rating screen (app and portals):**
- **Call `GET {role}/ratings/due/` when the app opens (cold start and back from the background after a while) and right after sign-in.** When `count` is above 0, show the rating screen first, before the home screen.
- List every Order with Ratings Due, newest first. For each person to answer: 1 to 5 stars or **No opinion** (optional comment with stars), saved with `PUT {role}/ratings/orders/{order_id}/{rated}/` as usual. Make it as quick as possible: one tap per person and one Save per Order.
- **Skip this Order** answers everyone not yet answered on that Order with "No opinion". **Skip all** does that for every Order on the screen; its button says how many ("Skip all 3 Orders").
- Both skips ask first. Title `Skip Order #12?` or `Skip all 3 Orders?`, text: "A skip is final. You can't rate Order #12 later." (Skip all: "A skip is final. You can't rate these 3 Orders later."), as the web portals say, and nothing more: no guilt wording. **Rate now** and **Skip** are two buttons of equal weight (same look; neither is highlighted). Rate now may hold the focus. Back or Escape is Rate now, never Skip (capstone ticket 47).
- Skipping is final and counts as an answer, so it reveals the other person's Rating of them (see Hidden until both answer).
- **Later** closes the screen. Don't reopen it at every launch or sign-in after that: show it again only when a new Order becomes due (the portals remember the due Order ids for the browser session). The `403 ratings_pending` answers and the `rating.due` notification still open it.
- **Never show the App Store or Play review prompt** on this screen, after saving or skipping, or anywhere in the rating flow.

#### GET {role}/ratings/due/
`200 {"count": 1, "orders": [<Order with Ratings Due>, ...]}`, newest completed first; `{"count": 0, "orders": []}` when nothing is due.

#### POST {role}/ratings/due/orders/{order_id}/skip/
"Skip this Order". No body. `200 {"skipped": [12], "due": <GET due/>}`. Works on any Order still in its window, due yet or not; people already answered keep their answers. 404 `{"detail": "Order not found."}` for an Order the person is not on; 409 `{"detail": "The 7 days to rate this Order have ended."}` once its 7 days ended, and also for an Order not yet Completed. `skipped` lists the Order even when nobody was left to skip.

#### POST {role}/ratings/due/skip-all/
"Skip all": skips every Order with Ratings Due (not those before day 3). No body. `200 {"skipped": [12, 9], "due": <GET due/>}`.

**Reminder:** `rating.due` on day 3 (sent from 08:00 Manila by the deadlines job), once per person and Order, to each person still owing a Rating on it: title `Rate your Orders to keep using Farm to Home`, body `Order #12 is waiting for your Rating. Rate it or skip it by Dec 27.` Open the rating screen on tap. There is no day-5 reminder. Farmers who chose it by SMS get it as a text: `FTH Order 12: please rate 10kg Tomato by 12/27 to keep using Farm to Home. Reply RATE 12 5 (1-5 stars) or SKIP 12.` Nobody gets more than one Ratings Due text a day (two Orders reaching day 3 the same day: one text).

**SMS-only Farmers (capstone ticket 41)** rate and skip by text ([SMS Commands](#sms-commands-farmers-by-text): `RATE`, `SKIP`, `SKIP ALL`). While they have Ratings Due they are texted once a day, from 08:00 Manila, with the Orders to rate (one Order: the text above; several: `FTH: Please rate Orders 15, 12 to keep using Farm to Home. Reply RATE <Order no.> 5 (1-5 stars) or SKIP <Order no.>, or SKIP ALL.`). On the day an Order reaches day 3 that daily text is their only Ratings Due text; the `rating.due` notification is still in their inbox. Turning the `rating.due` kind off stops it.

---

## SMS (all roles)

Farm to Home texts Order updates to Accounts that turn SMS on (capstone ticket 15, ADR 0008). Texts go to the Account's phone only while the Account and its phone are Verified. Each text is at most 160 characters of plain ASCII (one SMS), always names the Order number, and comes from one message catalogue in the Account's SMS language (`en` only for now; more languages are added to the catalogue later, and the API lists them in `languages`). Texts are sent after the event commits; a failed text is logged and never affects the request. With no SMS provider configured on the server (`SMS_PROVIDER` empty), nothing is texted.

**SMS setting object**
```json
{"enabled": true, "language": "en", "languages": ["en"],
 "kinds": ["order.proposed", "payout.sent"],
 "available_kinds": [{"kind": "order.proposed", "label": "A Buyer proposes an Order", "default": true}, ...],
 "default_kinds": ["order.proposed", "payout.sent"],
 "phone_number": "+639171234567", "phone_verified": true}
```
- `kinds`: the notification kinds texted. Until the Account chooses, the defaults for its role (`default_kinds`).
- An **SMS-only Account** (a Farmer Staff registered for a keypad phone, capstone ticket 19) has every Farmer kind on by default, because texts are its only way to hear of its Orders (ticket 27): `default_kinds` and, until it chooses, `kinds` list them all, and each `available_kinds` item says `"default": true`. Choosing `kinds` works as for any Account.
- `available_kinds`: what the role may have texted, in display order, with an English label for the screen.

| kind | Farmer | Buyer | Mover Manager | on by default (SMS-only Farmers: every Farmer kind) |
|---|---|---|---|---|
| `order.proposed` | yes | | | yes |
| `order.accepted` | | yes | | yes |
| `order.declined` | | yes | | |
| `order.withdrawn` | yes | | yes | |
| `preorder.short` (architecture ticket 06) | yes | yes | | |
| `order.cancelled` | yes | yes | yes | |
| `order.lapsed` (architecture ticket 06) | yes | yes | | |
| `delivery.chosen` | yes | yes | | |
| `delivery.released` (architecture ticket 06) | yes | yes | | |
| `delivery.unchosen` (architecture ticket 06; the Farmer also when the Buyer switches to Buyer Pickup) | yes | yes | | Buyer |
| `order.picked_up` (the Farmer: when a Mover picked it up) | yes | yes | | Buyer |
| `order.payment_requested` (Arrived, or a Buyer Pickup collected) | | yes | | yes |
| `order.problem` (architecture ticket 06) | yes | | yes | |
| `order.problem_settled` (architecture ticket 06) | yes | yes | yes | |
| `order.unpaid` (architecture ticket 06) | yes | yes | yes | |
| `order.completed` | yes | yes | yes | |
| `order.shared_pickup_suggested` (ticket 28) | yes | | | |
| `order.rate_requested` (capstone ticket 37) | yes | | | yes |
| `rating.due` (capstone tickets 40 and 41; SMS-only Farmers: once a day while due) | yes | | | yes |
| `payout.sent` | yes | | yes | yes |
| `crop_type.approved`, `crop_type.rejected`, `crop_type.matched` (capstone ticket 43) | yes | | | |
| `map_pin.missing` (capstone ticket 48; texted only when a Farm needs the pin) | yes | | | |

Example texts: `FTH Order 101: Reyes Grocery proposes 10kg Tomato at P35.00/kg. Reply ACCEPT 101 MM/DD (pickup date) or DECLINE 101` and `FTH: Payout of P350.00 for Order 101 was sent to your GCash.`

Since architecture ticket 06, `available_kinds` also offers the seven Order kinds above marked "architecture ticket 06" (Farmers: `preorder.short`, `order.lapsed`, `delivery.released`, `delivery.unchosen`, `order.problem`, `order.problem_settled`, `order.unpaid`; Buyers: all but `order.problem`; Mover Managers: `order.problem`, `order.problem_settled`, `order.unpaid`). They are off by default, except `delivery.unchosen` for Buyers (2 days to answer before the Order is cancelled); SMS-only Farmers have them all, like every Farmer kind. An Account that already chose its own `kinds` keeps its choice. A text's values are those of the moment of the event, never the Order as it is later. Example: `FTH Order 101: no Mover chose 10kg Tomato. In the app, cancel it or collect it yourself, with no Delivery Fee. No answer in 2 days: cancelled free.`

#### GET {role}/sms-settings/
`/api/farmers/sms-settings/`, `/api/businesses/sms-settings/`, `/api/movers/sms-settings/`.
- **Auth:** the role's JWT (Bearer)
- **Response:** 200 SMS setting object. SMS is off by default.

#### PUT {role}/sms-settings/ (or PATCH)
- **Auth:** the role's JWT (Bearer)
- **Request:** any of `{"enabled": bool, "language": "en", "kinds": ["order.proposed", ...]}`; fields left out keep their value.
- **Response:** 200 SMS setting object.
- **Errors:** 400 for a language not in `languages`, or a kind not in `available_kinds`: `{"language": ["Choose one of: en."]}`, `{"kinds": ["Not offered for SMS: <kind>, <kind>."]}`. `kinds` takes at most 50 items, each at most 50 characters (DRF's messages).

### SMS Commands (Farmers, by text)

Farmers text commands to Farm to Home's number; the reply is texted back to the same phone. Case and extra spaces don't matter, and the service keyword (`SMS_KEYWORD`, default `FTH`) may come first: `FTH ORDERS` is `ORDERS`. Command words are the same in every SMS language. The sender is the Account that is Verified with a Verified phone matching the number; any other number gets one help text a day at most. Buyers and Mover Managers get help pointing to the app. A command that changes something replies with a summary and a 4-digit Confirmation Code; it happens only when `YES <code>` comes from the same phone within 10 minutes, once. Three wrong codes cancel every open one.

| Command | What it does | Confirmed |
|---|---|---|
| `HELP` / `HELP <command>` | The command list, or how to use one | no |
| `ORDERS` | Proposed and accepted Orders, newest first: `<order> <crop> <kg>kg P<price> new` or `… pickup MM/DD`. An Order the Farmer can act on by text ends with the commands they can send for it now, from their Available Actions: `<order> <crop> <kg>kg P<price>: ACCEPT <order> MM/DD or DECLINE <order>`, or `… pickup MM/DD: PICKED <order>` (a Buyer Pickup or an Order the Farmer delivers; a Mover's Order names none). Always one Text: if they don't fit, as many as fit with their commands, the count, and `More: ORDERS 2` | no |
| `ORDERS <page>` | Architecture ticket 12: page 2, 3… of `ORDERS`, in the same order and as many a Text: `FTH 3 Orders, page 2: <orders>. More: ORDERS 3`; the last page has no `More`. A page after the last: `FTH: No page 4: your Orders end on page 3. Send ORDERS for the newest.` `ORDERS 1` is `ORDERS`; anything but a page number gets the `ORDERS` help. Pages are worked out when each is asked, so an Order made in between moves the rest along | no |
| `ACCEPT <order> <pickup date>` | Accepts a proposed Order, as `POST v3/orders/<id>/accept/`. The date is `12/24` (month/day, the year nearest today, Philippine time) or `2026-12-24`; a past date is refused at once | yes |
| `DECLINE <order> [reason]` | Declines a proposed Order, as `POST v3/orders/<id>/decline/` | yes |
| `PICKED <order>` | The Buyer collected a Buyer Pickup (asks them to pay), or the Farmer set off with an Order they deliver, as `POST v3/orders/<id>/picked-up/`. A Mover's Order is the Mover's to mark | yes |
| `ARRIVED` | Not by text: Arrived needs a photo, so the reply points to the app | — |
| `RATE <order> <stars>` | Capstone ticket 41: rates the Buyer on a Completed Order, 1 to 5 stars, no comment, as `PUT ratings/orders/<id>/buyer/` `{"stars": n}`. `RATE <order> MOVER <stars>` rates the Mover (`BUYER` may be written too). A hidden Rating can be changed by sending it again; a revealed one, an Order not Completed or past its 7 days, or a Mover on an Order no Mover carried is refused with no code. The done reply names who is left to rate on the Order | yes |
| `SKIP <order>` | "Skip this Order": No opinion for everyone the Farmer has not rated on it, as `POST ratings/due/orders/<id>/skip/`. The code's text is the "Are you sure?" step: `FTH: Ratings help everyone on Farm to Home and we really appreciate them. Reply YES 4821 within 10 min to skip Order 12 anyway.` | yes |
| `SKIP ALL` | "Skip all": the Orders with Ratings Due when it was sent, as `POST ratings/due/skip-all/`, with the same "Are you sure?" text (`… to skip all 2 Orders anyway.`). Nothing due: says so, with no code | yes |
| `SHARE <order>` | The Farmer is open to a shared pickup of an Accepted Order a Mover carries, as `PUT v3/orders/<id>/shared-pickup/` `{"open_to_shared_pickup": true}` (capstone ticket 28). The done reply says "Orders open to shared pickup are shown to Movers first, so yours may be picked up sooner." Any other Order is refused, as the API's 409; an Order already open says so with no code | yes |
| `NOSHARE <order>` | Undoes `SHARE`: `{"open_to_shared_pickup": false}`, with the same rules | yes |
| `LIST <crop> <kg> <price> [F<farm>]` | A new active Listing: the crop by its name or a Staff-kept other name (Crop names page), kg harvested for sale, price per kg. With several Farms the reply lists them as `F<id> <name>`; send LIST again ending with one. Validated as `POST listings/` | yes |
| `STOCK <listing> <kg>` | Sets the Listing's stock for sale, as `PATCH listings/<id>/` `available_stock_kg` (accepted Preorders take their share first). On a Listing that is off sale the stock is saved and it stays off sale; the done reply says so (architecture ticket 12): `FTH: Stock saved: Listing 12 Tomato has 80kg. It is still off sale; to sell it, send ON 12.` | yes |
| `PRICE <listing> <price>` | Sets the price per kg, as `PATCH listings/<id>/` `price_per_kg` | yes |
| `OFF <listing>` | Architecture ticket 08: takes the Listing off sale, as `PATCH listings/<id>/` `{"is_active": false}`; Orders already made carry on. Never waits, not even while Ratings are Due. A Listing already off sale says so with no code. The done reply says how to sell it again: `ON <listing>` or the app (`STOCK` and `PRICE` leave it hidden) | yes |
| `ON <listing>` | Architecture ticket 12: puts a Listing the Farmer took off sale back on sale, as `PATCH listings/<id>/` `{"is_active": true}`, with the same rules: a New Commitment, so it waits while Ratings Due; refused with `reply.farm_no_pin` while the Farm has no map pin; a deleted Listing never comes back (answered like one that doesn't exist). A Listing already on sale says so with no code. Done: `FTH: Listing 12 Tomato is on sale again: 80kg at P45.00/kg.` | yes |
| `EXP <listing> <amount> <what for>` | Logs an operating expense dated today (Philippine time), as `POST listings/<id>/expenses/` with `tag` = what for | yes |
| `SUGGEST <listing>` | The suggested price per kg from the Listing's expenses and expected harvest, as `GET listings/<id>/pricing/`; an estimate | no |
| `YES <code>` | Carries out the command the code was texted for | — |
| `VERIFY <code>` | From the registered phone of an Account not yet Verified (usually one Staff registered): the mailed Verification Code, with or without its dash, checked exactly as `POST verify-code/` (same code rules, documents Staff asked for first, the same `code_account` limit per phone). The Account and its phone become Verified | no |

**While the Farmer has Ratings Due** (capstone ticket 41, the SMS form of `403 ratings_pending`): `LIST`, `STOCK`, `PRICE`, `ON` (architecture ticket 12), and `YES` for a code they asked for, get the rate prompt instead of their usual reply and change nothing: `FTH: Please rate Order 12 first: reply RATE 12 5 (1-5 stars) or SKIP 12. Then send your command again. Ratings help everyone.` (several Orders: their numbers, as many as fit, and `SKIP ALL`). Every other command runs as usual, `OFF`, `EXP`, `SUGGEST`, the Order commands and `YES` for them included. `HELP` lists `RATE` and `SKIP`; `reply.help` was reworded shorter to keep the whole list in one Text.

Numbers may be written `45`, `45.50`, `1,200`, `P45` or `100kg`; a Listing or Order number may start with `#`. Another Farmer's Order or Listing is answered like one that doesn't exist. A refused command (unknown crop, someone else's Listing, a value the API would refuse) says why and changes nothing; the API's checks run again when `YES` arrives.

#### POST /api/sms/inbound/
The SMS provider calls this with each text received (capstone ticket 16).
- **Auth:** header `X-SMS-Token` must equal the server's `SMS_INBOUND_TOKEN` (constant-time). No JWT, no CSRF. Wrong or no token, or none set on the server: `401 {"detail": "Invalid token."}` and nothing is read.
- **Throttle:** `sms_inbound_ip` (600/minute per IP, `THROTTLE_SMS_INBOUND_IP`); wrong-token requests count. Per phone, texts beyond `SMS_TEXTS_PER_HOUR` (30) are logged and get no reply.
- **Request** (the fake provider's format; ticket 21 maps the real provider's): `{"message_id": "provider id", "from": "+639171234567", "text": "ORDERS"}`.
- **Response:** `200 {"received": true}` for every text, from any number, and for a repeat of a `message_id` already received (handled once). The reply goes out as a text, never in this response.
- **Errors:** `400 {"detail": "Not an inbound text."}`; `503 {"detail": "SMS is off."}` when `SMS_PROVIDER` is empty or names an unknown provider. Malformed JSON gets DRF's `400 {"detail": "JSON parse error - …"}`. `message_id` is cut to 100 characters and `from` to 32.

#### GET, POST /api/sms/fake/
**Development only:** the Fake SMS page lists the latest texts sent and received, newest first, and has a form (`phone`, `text`) that texts the server as any phone, handled like the webhook. A Confirmation Code the fake provider texted shows in full there (the log keeps it masked), so a demo can reply `YES`. It shows the latest 100 texts; every POST answers `302` back to the page (a blank phone sends nothing). 404 unless `DEBUG` is on and `SMS_PROVIDER=fake`. On a server with `DEBUG` off, Staff use the SMS tester below.

#### Staff SMS tester (capstone ticket 29)
For **test servers only**: while `SMS_PROVIDER=fake` (with `DEBUG` on or off), Staff with `api.test_sms` (in no group) text the server as any phone and read the latest Texts, Confirmation Codes in full, so they can try two-way SMS before a real provider is chosen. Whoever has it can act as any Farmer by text. With a real provider or SMS off, every route below answers `404` (before the sign-in check). Auth: Staff session (no session → `302` to `/dashboard/login/`; no permission → `403`); POSTs need the CSRF token (`X-CSRFToken` header), as every dashboard POST. Every use is audited: `SMS_TESTER_TEXTED` (target the Text received in `SMS_MESSAGES`, values `{"phone"}`) and `SMS_TESTER_READ` (values `{"phone", "texts"}`), never a text or code.

- `GET /dashboard/sms-tester/[?phone=]`: the page (latest 50 Texts, one phone's if given). `POST` form `phone`, `text` texts as that phone, then redirects to `?phone=<phone>`.
- `POST /dashboard/sms-tester/send/`: JSON `{"phone": "+639171234567", "text": "LIST tomato 5 30"}`. Handled exactly like a Text to `POST /api/sms/inbound/`: same per-phone limit, sender lookup, SMS Commands, Confirmation Codes and audit; replies go out through the fake provider at once. → `200 {"received": true, "sms_id": 812, "phone": "+639171234567"}` (`phone` normalised). Errors: `400 {"detail": "Send a JSON object."}`, `400 {"detail": "phone and text must be text."}`, `400 {"detail": "Give the phone to text as."}` (missing or blank phone).
- `GET /dashboard/sms-tester/texts/?phone=&limit=`: → `200 {"texts": [{"sms_id", "created_at", "direction": "in"|"out", "status": "sent"|"failed"|"received", "phone", "user_id" (Account or null), "message_id" (catalogue id of a text sent), "text"}]}`, newest first, `limit` 1-200 (default 50), `phone` in any spelling. A text the fake provider sent shows in full, code included (its copy is kept a day; older ones show as logged, codes masked); a text received shows as logged (`YES ****`). `400 {"detail": "limit must be a number."}`.

---

## Push notifications (all roles)

Capstone ticket 35, ADR 0010. Every notification in the inbox is also pushed to the phones the Account registered, through Firebase Cloud Messaging (FCM), so the phone shows it while the app is closed. Mounted under `/api/farmers/`, `/api/businesses/` and `/api/movers/`, each with that role's JWT. Push is sent after commit, like every channel; a failed push is logged and never affects the request. Until the owner's Firebase project is set on the server (capstone ticket 38) push is off: devices still register, nothing is sent, and `push_available` is `false`.

**What a push carries:** the notification's `title` and `body` (the body left out when empty), and `data` with every value a string: `notification_id`, `kind`, and each key of the notification's `data` (numbers and lists as JSON text: `"order_id": "101"`) except those FCM keeps for itself (`from`, `notification`, `message_type`, and keys starting `google` or `gcm`, in any case), which are left out. The pushed body is cut to 1000 characters; the inbox keeps it whole. Open the screen from `kind` and `data` the way the inbox does, and mark it read with `POST {role}/notifications/{notification_id}/read/`.

#### POST {role}/devices/
Register this phone's FCM registration token. Call it after sign-in, whenever the FCM SDK gives a new token, and at least once each time the app starts. One row per token: a token already registered moves to the Account that registered it last (someone else signed in on the phone). An Account keeps its 10 most recently seen phones (each registration updates `last_seen_at`); an 11th forgets the one seen longest ago.
- **Auth:** the role's JWT (Bearer)
- **Request:** `{"token": "<FCM registration token>", "platform": "android" | "ios"}`; `platform` is optional.
- **Response:** 201 when new, 200 when the token was already registered: `{"token": "...", "platform": "android", "registered_at": "2026-12-20T03:12:00Z", "last_seen_at": "2026-12-20T03:12:00Z"}`.
- **Errors:** 400 for a missing or empty token, one longer than 1024 characters or with spaces, or another `platform`.

#### DELETE {role}/devices/
Forget this phone's token. Call it on sign-out, before the session's tokens are dropped. A token FCM says is no longer valid (the app was uninstalled) is removed by the server on its own.
- **Auth:** the role's JWT (Bearer)
- **Request:** `{"token": "..."}`, or `?token=...` for clients that send no body with DELETE.
- **Response:** 204, also when the token was not this Account's (nothing changes then, and the answer does not say whose it is).
- **Errors:** 400 without a token.

#### GET {role}/push-settings/
The Account's push switch. Push is on until the Account turns it off; the phone itself asks the person first (the OS permission prompt).
- **Auth:** the role's JWT (Bearer)
- **Response:** 200 `{"enabled": true, "devices": 1, "push_available": false}`: `devices` is how many phones are registered; `push_available` is `false` while the server has no push provider.

#### PUT {role}/push-settings/ (or PATCH)
- **Auth:** the role's JWT (Bearer)
- **Request:** `{"enabled": false}`
- **Response:** 200, as GET. Turned off, nothing is pushed to any of the Account's phones; the inbox, email and SMS are unchanged.
- **Errors:** 400 without `enabled`.

## Web pages, dashboard and health check

These routes are not part of the JSON API. Portal pages are static shells: the Mover and business portals call `/api/movers/` or `/api/businesses/` with a JWT kept in `sessionStorage`. "Staff" below means a Django session login with `is_staff`, redirecting to `/dashboard/login/` if absent. The listed dashboard permission is required for every staff user but superusers; staff with no group and no permission get only the Needs attention home, which tells them to ask an administrator. Lacking the permission → `403`.

| Path | Method | Purpose | Auth |
|---|---|---|---|
| `/` | any | Health check (Render polls it): `200 {"message": "FTH API is running."}`, or `503 {"message": "FTH API is unavailable."}` when the database or the cache table can't be reached (the reason is only logged) | None |
| `/admin/` | GET/POST | Django admin | Django admin (staff session) |
| `/users/frontend_access/farmers/` | GET | Farmer registration preview page | None |
| `/users/frontend_access/farmers/address-check/` | POST | Validates registration addresses (JSON, see below) | None (CSRF token required) |
| `/users/frontend_access/farmers/login/` | GET | Farmer web login page | None |
| `/users/frontend_access/farmers/dashboard/` | GET | Farmer web dashboard (`enable_mock_buyers` flag in context): Home with earnings and Payouts, Farms (crops, with whether the Farmer delivers), Orders (v3: accept with a Pickup Date, decline, picked up, arrived with a photo, Buyer collected), messages, notifications, Profile | None (page shell) |
| `/users/frontend_access/farmers/map/assets/<asset>` | GET | MapLibre `maplibre-gl.js` / `maplibre-gl.css` from `node_modules`; other names → 404; missing files → `503` JSON | None |
| `/users/frontend_access/farmers/map/glyphs/<fontstack>/<range>` | GET | Font glyph PBF; only `Open Sans Regular`, range `N-(N+255).pbf` with N a multiple of 256 and ≤ 65280; else 404; missing zip → `503` | None |
| `/users/frontend_access/farmers/map/tiles/<z>/<x>/<y>.pbf` | GET | Vector tile from `local_map_data/philippines.mbtiles` (gzip PBF); z ≤ 14; no tile → `204`; missing/unreadable DB → `503` | None |
| `/users/frontend_access/farmers/map/lookup/` | POST | Region III point lookup (JSON, see below) | None; throttle `map_lookup_ip` (300/h per IP, `THROTTLE_MAP_LOOKUP_IP`) → `429 {"detail": "Too many requests. Please try again later."}` |
| `/users/frontend_access/businesses/` | GET | Bulk-buyer registration page | None |
| `/users/frontend_access/businesses/login/` | GET | Bulk-buyer login page | None |
| `/users/frontend_access/businesses/dashboard/` | GET | Bulk-buyer dashboard page: Marketplace (v3 Listings and Preorders; propose with a live quote, delivery or Buyer Pickup), Orders (v3: pay with GCash, withdraw, arrival photo, report a problem, unchosen choice; earlier v1/v2 reservations below), messages, notifications, Profile. The GCash return (`?payment=success|failed&order=<id>`) shows a message and opens Orders | None (page shell) |
| `/users/frontend_access/movers/` | GET | Mover registration page (renders body types and the 7 document types) | None |
| `/users/frontend_access/movers/login/` | GET | Mover sign-in page | None |
| `/users/frontend_access/movers/dashboard/` | GET | Mover dashboard page via the API: Open deliveries (the default view), My deliveries (v3 Trips, Picked up, Arrived with photo, Give back), v1 deliveries and trips, vehicles, Drivers, messages, notifications, Profile with Payouts, the Payout number and Strikes | None (page shell) |
| `/users/frontend_access/logistics/<rest>` | GET | Old Mover portal address: **301** redirect to `/users/frontend_access/movers/<rest>`, keeping the query string | None |
| `/dashboard/login/` | GET/POST | Staff login form | None |
| `/dashboard/logout/` | POST | Staff logout → redirect to login | Logged-in session |
| `/dashboard/` | GET/POST | Staff home: **Needs attention**, every queue waiting for Staff | Staff |
| `/dashboard/farmers/` | GET/POST | Farmers section | Staff + `view_farmer_applications` or `manage_dashboard_records` |
| `/dashboard/farmers/<user_id>/` | GET/POST | Farmer detail/edit | Staff + `view_farmer_applications` or `manage_dashboard_records` |
| `/dashboard/farmers/delete/<user_id>/` | POST | Delete farmer | Staff + `manage_dashboard_records` |
| `/dashboard/businesses/` | GET/POST | Bulk-buyers section. The status column is the owner Account's state and is read-only; posting a status change gives `403` | Staff + `manage_dashboard_records` |
| `/dashboard/movers/` | GET/POST | Movers section (vehicle status edits). The old `/dashboard/logistics/` gives 404 | Staff + `manage_dashboard_records` |
| `/dashboard/businesses/<business_id>/`, `/dashboard/movers/<mover_id>/` | GET/POST | One Buyer's or Mover's page (account, addresses with Add map pin, Strikes, Orders) | Staff + `manage_dashboard_records` |
| `/dashboard/register-farmer/` | GET/POST | **Register a Farmer** for them (SMS-only Accounts; no map, so Farms start without a pin) | Staff + `register_farmers` |
| `/dashboard/map-pins/<address_id>/` | POST | Staff add a missing map pin (capstone ticket 48), for example one read out on the phone: `gps_coordinates` and a required `reason`; the pin must fall in the address's barangay, town and province; audited `MAP_PIN_ADDED`. Changing an existing pin is not done here | Staff + `manage_dashboard_records` or `register_farmers` |
| `/dashboard/delete/<user_id>/` | POST | Delete a user | Staff + `manage_dashboard_records` |
| `/dashboard/verification-requests/` | GET | Unified verification queue | Staff + `view_farmer_code_requests` |
| `/dashboard/farmer-code-requests/` | GET/POST | Farmer code requests (review/issue actions via POST) | Staff + `view_farmer_code_requests` |
| `/dashboard/farmer-code-requests/<request_id>/` | GET/POST | Farmer application detail (e.g. reissue code) | Staff + `view_farmer_applications` |
| `/dashboard/account-code-requests/<kind>/` | GET/POST | Buyer/Mover code requests (`kind` = `businesses` or `movers`, else 404) | Staff + `view_farmer_code_requests` |
| `/dashboard/account-code-requests/<kind>/<request_id>/` | GET/POST | Account request detail (review, issue, mail, manual verify) | Staff + `view_farmer_code_requests` |
| `/dashboard/account-code-requests/<kind>/<request_id>/documents/<doc_id>/` | GET | Opens a private account document | Staff + `view_farmer_code_requests` |
| `/dashboard/code-requests/<kind>/<request_id>/show-code/` | POST | **Show code** again (ADR 0011, capstone ticket 45; `kind` = `farmers`, `businesses` or `movers`): the issued Verification Code and its letter, while it is still valid (issued or mailed, not used, not expired, not replaced) and the server has `CODE_ENCRYPTION_KEY`; otherwise a message and back to the queue. `no-store`; audited `CODE_REVEALED` (never the code) | Staff + `issue_farmer_codes` |
| `/dashboard/code-requests/<kind>/<request_id>/letter/` | POST | **Download letter (PDF)** with that code, under the same conditions; built on demand, never stored; audited `CODE_LETTER_DOWNLOADED` | Staff + `issue_farmer_codes` |
| `/dashboard/farmer-documents/<doc_id>/` | GET | Redirect to a short-lived link for a farmer document | Staff + `view_farmer_applications` |
| `/dashboard/farmer-photos/<kind>/<object_id>/` | GET | Redirect to a short-lived R2 link for a `farm`/`crop`/`stage` photo; `503` if R2 is not configured | Staff + `view_farmer_applications` or `manage_dashboard_records` |
| `/dashboard/audit-logs/` | GET/POST | Audit log section | Staff + `view_dashboard_audit_logs` |
| `/dashboard/reports/` | GET | Reports | Staff + `view_dashboard_reports` |
| `/dashboard/message-reports/` | GET | Reported conversations list | Staff + `view_dashboard_reports` |
| `/dashboard/message-reports/<report_id>/` | GET | Report detail | Staff + `view_dashboard_reports` |
| `/dashboard/message-reports/<report_id>/images/<image_id>/` | GET | Image attached to a reported conversation | Staff + `view_dashboard_reports` |
| `/dashboard/crop-types/` | GET/POST | Crop types, Produce Categories, shelf life, and decisions on Proposed Crop Types (approve, reject, match) | Staff + `manage_crop_types` |
| `/dashboard/crop-types/<crop_type_id>/calendar/` | GET/POST | Regional Crop Calendar seasons of one crop type | Staff + `manage_crop_types` |
| `/dashboard/crop-names/` | GET/POST | Crop names (local names SMS `LIST` understands) | Staff + `manage_crop_aliases` |
| `/dashboard/reference-prices/` | GET/POST | Reference Prices | Staff + `manage_reference_prices` |
| `/dashboard/weight-thresholds/` | GET/POST | Weight Thresholds per destination province (Ready Loads) | Staff + `logistics.manage_weight_thresholds` |
| `/dashboard/listings/` | GET | Listings monitoring (read-only) | Staff + `view_marketplace_monitoring` |
| `/dashboard/consolidation/` | GET | Consolidation Groups monitoring (read-only) | Staff + `view_marketplace_monitoring` |
| `/dashboard/strike-reviews/` | GET/POST | **Strike Reviews**: remove a Buyer's or Mover's Strike, or keep it with a reply; audited `BUYER_STRIKE_REMOVED_AFTER_REVIEW` / `BUYER_STRIKE_KEPT_AFTER_REVIEW` (`BUYER_STRIKES`) or `MOVER_STRIKE_REMOVED_AFTER_REVIEW` / `MOVER_STRIKE_KEPT_AFTER_REVIEW` (`STRIKES`, architecture ticket 07); the Buyer or Mover Manager gets `strike.reviewed` | Staff + `businesses.review_strikes` |
| `/dashboard/ratings/` | GET/POST | Rating comments and Rating Reviews (capstone ticket 39) | Staff + `businesses.moderate_ratings` |
| `/dashboard/rate-card/` | GET/POST | **Rate Card**: edit, add and delete the Delivery Fee weight bands (max weight, base fee, per-km rate). Each change is audited as `RATE_CARD_BAND_UPDATED` / `_CREATED` / `_DELETED` with old and new values. Rejects negative fees, non-numbers, duplicate weights, weights of 1,000,000 kg or more, and an empty card; two weights can be swapped in one save. Changes apply to new quotes and to Orders not yet accepted | Staff + `businesses.manage_rate_card` |
| `/dashboard/payout-numbers/` | GET/POST | **Payout Numbers**: changes waiting for review and the last 50 decisions. POST `change_id` + `action` (`approve`, or `reject` with a required `reason`). Audited as `PAYOUT_NUMBER_APPROVED` / `_REJECTED`; the Account is notified | Staff + `api.review_payout_number_changes` |
| `/dashboard/payouts/` | GET/POST | **Payouts**: failed Payouts and Payouts with no number (needs attention), Payments for Staff to sort out (flagged `needs_attention`; cleared on Marketplace Orders), Payouts being sent, the 50 latest paid out. POST `payout_id` retries a failed Payout with a new reference (audited `PAYOUT_RETRIED`) | Staff + `payments.manage_payouts` |
| `/dashboard/marketplace-orders/` | GET/POST | **Marketplace Orders** (v3): reported problems (Settle: what the Buyer owes and what the Farmer's Payout bears, the Delivery Fee Payout bearing the rest; audited `ORDER_PROBLEM_SETTLED_BY_STAFF`), Overdue Payments (Orders unpaid 24 hours after the Payment request; Close as Unpaid, audited `ORDER_CLOSED_UNPAID_BY_STAFF`, refused while a Payment started in the last hour is pending), Cancel an Order (any Order before Completed, moves no money, optional Buyer Strike; audited `ORDER_CANCELLED_BY_STAFF`; refused, by the same rule, while a Payment started in the last hour is pending), Payments for Staff to sort out (a Payment that cleared on a closed Order, or while a Problem was open; nothing is refunded, Staff sort it out by hand and mark it sorted out, audited `PAYMENT_SORTED_BY_STAFF`), Open Deliveries no Mover has chosen for 48 hours, Mover Strikes and Record a no-show (`MOVER_NO_SHOW_STRIKE`), Buyer Strikes (per-Buyer count with their Business, and the 50 latest). POST `action` = `settle` (`order_id`, `amount`, `farmer_shortfall` in pesos, optional `note`), `close_unpaid` (`order_id`, optional `note`), `cancel` (`order_id`, `requested_by` = `farmer`/`buyer`, `note` required, `strike` checked to give the Buyer a `staff_cancellation` Strike), `no_show`, `payment_sorted` (`payment_id`, `note` required: what Staff did) or `lift_block` (`order_id` of an Unpaid Order, `note` required; lets its Buyer propose again; audited `BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF`; also needs `businesses.lift_unpaid_block`) | Staff + `businesses.manage_orders` |
| `/dashboard/marketplace-orders/all/` | GET | **All Marketplace Orders**: every v3 Order, newest first, 50 a page. Filters: `q` (Order #, or part of the Buyer's or Farmer's username), `status` (`all`, `active`, `ended` or one status), `fulfilment`, `problem=1` | Staff + `businesses.manage_orders` |
| `/dashboard/marketplace-orders/<order_id>/` | GET/POST | **One Order**: terms, history, the Mover that chose it, Mover and Buyer Strikes, Payments (a flagged one with Mark sorted out), Payouts and the arrival photo. POST takes the same actions as Marketplace Orders and returns to this page; only the actions open for the Order's status are shown (Lift the block on an Unpaid Order's Buyer only with `businesses.lift_unpaid_block`). `404` for an unknown Order | Staff + `businesses.manage_orders` |
| `/dashboard/sms-tester/` | GET/POST | **SMS tester** (test servers only): text as any phone, latest Texts with Confirmation Codes; JSON `send/` and `texts/` (see [Staff SMS tester](#staff-sms-tester-capstone-ticket-29)). 404 unless `SMS_PROVIDER=fake` | Staff + `api.test_sms` |
| `/dashboard/local-test/<section>/` | GET | Simulator page (`farmers`/`businesses`/`movers`) | Simulator gate (below), else 404 |
| `/dashboard/local-test/<section>/register/` | POST | Simulator registration | Simulator gate |
| `/dashboard/local-test-farmers/` | GET | Simulator farmer list | Simulator gate |
| `/dashboard/local-test/farmers/<farmer_id>/` | GET | Simulator farmer detail | Simulator gate |
| `/dashboard/local-test/farmers/<farmer_id>/api/<action>` | GET/POST/PATCH | Simulator proxy to farmer API actions | Simulator gate |
| `/dashboard/local-map/assets/<asset>` | GET | Same as farmer map assets | Simulator gate |
| `/dashboard/local-map/glyphs/<fontstack>/<range>` | GET | Same as farmer glyphs | Simulator gate |
| `/dashboard/local-map/tiles/<z>/<x>/<y>.pbf` | GET | Same as farmer tiles | Simulator gate |
| `/dashboard/local-map/lookup/` | POST | Same as farmer map lookup (no rate limit) | Simulator gate |

Permission codenames are in the `farmers.` app label (e.g. `farmers.manage_dashboard_records`), except `businesses.manage_rate_card`, `businesses.manage_orders`, `businesses.review_strikes`, `businesses.moderate_ratings`, `logistics.manage_weight_thresholds`, `api.review_payout_number_changes`, `api.test_sms` and `payments.manage_payouts`. No role group includes these, so only superusers have them until they are granted in Django admin. **Simulator gate** (`dashboard/simulator.py`): with `ENABLE_LIVE_SIMULATOR`, staff with `manage_dashboard_records` may use it. Otherwise it needs `DEBUG` + `ENABLE_LOCAL_SIMULATOR`, a DB host of localhost, no `X-Forwarded-For`, a loopback client, and staff with `manage_dashboard_records`. Anything else gets `404`.

#### POST /users/frontend_access/farmers/address-check/
Validates the farmer web form's two addresses with the same `check_address` rules that Mover V2 registration uses.
- **Request:** JSON object `{"personal_address": {...}, "farm_address": {...}}`. Both are required. Each takes the address fields (`street_address, barangay, municipality_city, province, postal_code, country, gps_coordinates`) and `no_pin` (capstone ticket 48: `true` checks the address without a pin); unknown keys are dropped and strings trimmed. All fields but `street_address` must be non-blank, including `country`, which must be Philippines; `street_address` may be missing or blank (capstone ticket 46). `gps_coordinates` is `"lat,lng"`.
- **Response:** `200 {"valid": true, "personal_address": {...normalised}, "farm_address": {...normalised}}` (each address's known fields trimmed, with `no_pin` echoed when it was sent)
- **Errors:** `400 {"detail": "Provide a JSON object."}` for a non-JSON or non-object body. `400 {"personal_address": ["<message>"], "farm_address": ["<message>"]}` with one message per failing address. Possible messages: the "Confirm pin" prompt; `Provide a complete address.` (the address is not an object); `Provide street address as text.` (a `street_address` that is not text); `Provide <field> for the complete address.` (the field written with spaces, as in `Provide municipality city for the complete address.`); `Country must be Philippines.`; `Select a valid Region III province, city or municipality, and barangay.`; `Confirm a valid latitude and longitude on the map.`; `The pin is outside Region III.`; `The pin's barangay cannot be determined reliably. Choose another pin.`; `The pin does not match the selected province, city, and barangay.`; `The postal code for <city> is <code>.`; `Enter the 4-digit postal code.` `405` for a method other than POST.

#### POST /users/frontend_access/farmers/map/lookup/
Finds the Region III barangay containing a point.
- **Request:** JSON `{"latitude": <number|numeric string>, "longitude": <number|numeric string>}`. Latitude must be in −90..90 and longitude in −180..180, both finite. Booleans are rejected.
- **Response:** `200` with one of: `{"status": "matched", "province": "...", "municipality_city": "...", "barangay": "..."}`, `{"status": "outside"}` (not in any Region III city), `{"status": "unresolved"}` (inside a city but no barangay), or `{"status": "ambiguous"}` (more than one barangay).
- **Errors:** `400 {"detail": "Provide valid latitude and longitude."}`. `429` (rate limit above). `405` for a method other than POST.

**Notes on the web routes**
- The JSON web views (`address-check/`, `map/lookup/`) are plain Django views without `csrf_exempt`, and `CsrfViewMiddleware` is enabled. POSTs therefore need the CSRF cookie and an `X-CSRFToken` header (the farmer web JS sends them). Otherwise Django returns `403`.
- Map, address-check and lookup responses are marked `never_cache`.

---

## Known quirks

Behaviour found while writing this reference that clients should know about,
or that may be worth changing. Fixed items are removed from this list.

- **Order fields:** `order_status` is never set by any flow; use
  `reservation_status` (`reserved`, `cancelled`, `delivered`).
- **Buyer order cancel** does not check `Order.deleted_at`.
- **V1 registration** (all roles) applies no password-strength rules and
  returns a minimal body; prefer V2 where it exists.
- **Farmer `PATCH me/`** can change the password without the current one;
  `v2/me/password/` requires it. Prefer the V2 endpoint.
- **Farmer phone change** (`v2/me/phone/`) makes the account unverified: every
  token returns 401 until staff verify it again.
- **Farmer `verify-code/`** matches by phone and code without checking the
  role.
- **Upload-slot errors** differ in shape: `v2/uploads/` returns
  `{"detail": [msg]}`, the document endpoints a plain string.
- **Trips** (v1 and v3) check weight capacity only, not volume. This is
  deliberate (ticket 33): Orders carry no volume, so a Vehicle's
  `max_volume_capacity_m3` is information only.
- **v3 responses without the Buyer-only fields:** `POST v3/orders/`,
  `POST v3/orders/batch/` and `withdraw/` return the v3 order object without
  the Buyer-only fields (`payment`, `withdraw_free_until`, `consolidated_with`,
  `unchosen_choice_open`, `unchosen_choice_until`); the other Buyer v3
  endpoints include them.
- **Day boundaries are Philippine days** (`TIME_ZONE` Asia/Manila, since
  2026-12-18): "Pickup Date not in the past", the late-release and
  late-withdrawal Strike cut-offs, the Pickup Date offer to the Buyer, the
  lapse of an uncollected Buyer Pickup and the growth photo's "not in the
  future" check all turn over at midnight Philippine time.
- **Xendit field names** for charges and Payouts (v2), and their webhooks,
  follow the documentation but are unverified against the sandbox.
- **Staff session endpoints** return 403 (not 401) when not signed in, and
  need a CSRF token on POST.
- **Unchecked by the code at registration:** a duplicate username on farmer
  V1 `register/` is not pre-checked (expect an error rather than a field
  message).
- **Farmer V1 `register/` has no Region III check:** it is legacy, so its
  addresses are stored as sent (and a missing pin is filled from the region
  text). `v2/register/` checks both addresses; use it.
- **Phone uniqueness** is checked at registration only; there is no database
  rule yet, and `audit_data_integrity` lists Accounts that already share a
  number.
- **Buyer map pin:** the Buyer API treats a Business address's
  `gps_coordinates` as optional, but a Delivery quote needs it. A Buyer
  without a pin gets 400 on Delivery quotes and proposals, with how to add
  it (`map-pins/`, capstone ticket 48); Buyer Pickup still works.
- **Deprecated keys:** Mover responses still send `business_name` next to
  `mover_name`, and `/api/logistics/` still works; both will be removed.
