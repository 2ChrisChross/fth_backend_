# Farm to Home backend: system architecture

> **Living document.** This describes the system as it is *now*. Every change to
> code, schema, configuration or endpoints must update the affected section here
> and add an entry to [CHANGELOG.md](CHANGELOG.md) in the same piece of work.
>
> **Documented state:** branch `super-fth`, phase 2 pagination and data integrity (2026-12-08).
> **Last updated:** 2026-12-08.

Related references (more detail, not repeated here):
[WALKTHROUGH.md](WALKTHROUGH.md) (guided tour and change recipes),
[API_GUIDE.md](../API_GUIDE.md) (every endpoint: auth, request, response, errors),
[farmers/MOBILE_API_CHANGELOG.md](../farmers/MOBILE_API_CHANGELOG.md),
[dashboard/ADMIN_GUIDE.md](../dashboard/ADMIN_GUIDE.md) (staff operations),
[CODEBASE_GUIDE.md](../CODEBASE_GUIDE.md) (database review and backlog).

---

## Contents

1. [System overview](#1-system-overview)
2. [Technology stack](#2-technology-stack)
3. [Runtime topology and configuration](#3-runtime-topology-and-configuration)
4. [Code layout](#4-code-layout)
5. [Routing map](#5-routing-map)
6. [Identity, roles and authentication](#6-identity-roles-and-authentication)
7. [Registration and verification](#7-registration-and-verification)
8. [Object storage (Cloudflare R2)](#8-object-storage-cloudflare-r2)
9. [Farmer domain: farms, crops, listings, calendars, pricing](#9-farmer-domain)
10. [Buyer domain: marketplace and orders](#10-buyer-domain-marketplace-and-orders)
11. [Logistics domain: vehicles, deliveries, trips](#11-logistics-domain)
12. [Messaging and notifications](#12-messaging-and-notifications)
13. [Staff dashboard](#13-staff-dashboard)
14. [Web portals](#14-web-portals)
15. [Simulators and map data](#15-simulators-and-map-data)
16. [Audit and retention](#16-audit-and-retention)
17. [Data model](#17-data-model)
18. [Throttling and abuse protection](#18-throttling-and-abuse-protection)
19. [Testing and tooling](#19-testing-and-tooling)
20. [Known gaps and risks](#20-known-gaps-and-risks)

---

## 1. System overview

Farm to Home connects four kinds of people:

| Actor | Identity store | Main interface |
|---|---|---|
| **Farmer** | `USERS` row, role `Farmer` | Mobile app (V1/V2 API) and farmer web portal |
| **Bulk buyer** | `USERS` row, role `Bulk_Buyer`, plus `BULK_BUYERS` | Mobile app and buyer web portal |
| **Logistics manager** | `USERS` row, role `Logistics_Manager`, plus `LOGISTICS_COMPANIES` | Mobile app and the logistics web portal |
| **Staff** | Django `auth_user` (separate from `USERS`) | Server-rendered dashboard at `/dashboard/` and Django admin |

Core flow:

```mermaid
flowchart LR
    F[Farmer] -- registers + documents --> S[Staff dashboard]
    B[Bulk buyer] -- registers + documents --> S
    L[Logistics manager] -- registers + documents --> S
    S -- approve, issue code, mail code --> F & B & L
    F -- farms / crops / listings --> M[(Marketplace)]
    B -- browse + reserve stock --> M
    M -- order + optional delivery company --> A[Delivery assignment]
    L -- vehicles, trips --> A
    A -- trip completed --> D[Reservation delivered]
    F <-- conversations --> B
    B <-- conversations --> L
    F <-- conversations --> L
```

Orders are **reservations with a quoted price**. There is no payment,
settlement, refund or push/SMS notification yet. Staff mail verification codes
by hand.

## 2. Technology stack

| Layer | Choice |
|---|---|
| Language/runtime | Python 3.14 |
| Framework | Django 6.1.1, Django REST Framework 3.18.1 |
| Auth tokens | djangorestframework-simplejwt 5.5.1, with custom revocation (the simplejwt blacklist app is not installed) |
| Database | PostgreSQL only, via psycopg2. `DATABASE_URL` must be PostgreSQL. |
| Object storage | Cloudflare R2 through boto3 (S3 API) |
| Static files | WhiteNoise (`CompressedStaticFilesStorage`) |
| App server | gunicorn (Render) |
| Maps | MapLibre GL 5.11 (npm) and OpenStreetMap Shortbread MBTiles served locally |
| Lint | Ruff ([pyproject.toml](../pyproject.toml)) |

## 3. Runtime topology and configuration

```mermaid
flowchart LR
    Client[Mobile app / browser] -->|HTTPS| Render[Render web service<br/>gunicorn + Django + WhiteNoise]
    Render --> PG[(PostgreSQL)]
    Render -->|presign, HEAD, copy, delete| R2[(Cloudflare R2 bucket)]
    Client -->|presigned PUT / GET| R2
    Render --> Tiles[local_map_data/philippines.mbtiles<br/>built at deploy time]
```

Files never pass through Django. The client uploads directly to R2 with a
presigned URL. Django then verifies the object and copies it to a permanent key
(see §8).

### Environment variables

| Variable | Read in | Default / notes |
|---|---|---|
| `SECRET_KEY` | settings | **Required when `DEBUG` is off** (startup fails without it). A dev fallback is used only with `DEBUG=true` or under `manage.py test`. Also signs JWTs and R2 upload tokens. |
| `DEBUG` | settings | **Defaults to off.** Set `DEBUG=true` in `.env` for local development. |
| `ALLOWED_HOSTS` | settings | Space-separated; default `localhost 127.0.0.1` |
| `CSRF_TRUSTED_ORIGINS` | settings | Space-separated full origins, for example `https://fth.onrender.com` |
| `SECURE_SSL_REDIRECT` | settings | Default on when `DEBUG` is off. The root health check `/` is exempt. |
| `SECURE_HSTS_SECONDS` | settings | Default `3600` when `DEBUG` is off. Raise it once HTTPS is confirmed. `SECURE_HSTS_INCLUDE_SUBDOMAINS` defaults to off. |
| `NUM_PROXIES` | settings | Default `1` (Render). The number of proxies that append to `X-Forwarded-For`; rate limits use the client IP this implies. |
| `CACHE_BACKEND` | settings | Default: database cache (table `fth_cache`). `locmem` gives per-process memory. |
| `THROTTLE_*` | settings | Override individual rate limits (§18) |
| `DATABASE_URL` | settings | Takes precedence. Must be PostgreSQL. |
| `POSTGRES_DB/USER/PASSWORD/HOST/PORT` | settings | Used when `DATABASE_URL` is unset. Default DB `fth_local_test_env`. |
| `ENABLE_LOCAL_SIMULATOR` | settings | `true` enables the loopback-only simulator |
| `ENABLE_LIVE_SIMULATOR` | settings | `true` enables the simulator on a deployed server |
| `ENABLE_MOCK_BUYERS` | settings | `true` enables the farmer mock-buyer feature |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`, `R2_ENDPOINT_URL` | [farmers/r2.py](../farmers/r2.py) | If any is missing, R2 features return 503 |
| `EMAIL_HOST` | settings | Turns on SMTP for the `default` mailer. Without it email is printed to the console and `check --deploy` reports mail.E001. |
| `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_TIMEOUT` | settings | SMTP options; defaults 587, empty, empty, on, 10 s |
| `DEFAULT_FROM_EMAIL` | settings | Sender address. Default `Farm to Home <no-reply@farmtohome.invalid>`; set a real one. |
| `NOTIFICATION_CHANNELS` | settings | Comma-separated channel classes (§12). Default `shared.notifications.EmailChannel`. |

For local development, settings read a git-ignored `.env` file in the repo
root. Real environment variables always take precedence over it.

Other defaults:

- **`REST_FRAMEWORK`** defaults are deny-by-default: no authentication classes
  and `IsAuthenticated`. A view that forgets to declare its classes therefore
  rejects everyone. Every real view declares its own.
- **Cache:** the database cache `fth_cache`, shared by all workers. It is
  created by migration `api.0019`. Tests use in-memory caching.
- **When `DEBUG` is off:** secure session and CSRF cookies, an HTTPS redirect,
  HSTS, and `X-Forwarded-Proto` is trusted. Always: `X_FRAME_OPTIONS=DENY` and
  HTTP-only session cookies.
- **Not configured yet:** `LOGGING`. Email uses SMTP when `EMAIL_HOST` is set (Django 6.1 `MAILERS`), otherwise the console backend.
- `TIME_ZONE` is UTC.

### Deployment (Render)

Build: install requirements, `collectstatic`, then `npm ci && python manage.py
prepare_simulator_assets`. The last command downloads about 374 MB and installs
about 490 MB of tiles. There is no deploy configuration file in the repository;
the build is configured in the Render UI.

Required on Render:

- `SECRET_KEY` and `ALLOWED_HOSTS`.
- `CSRF_TRUSTED_ORIGINS` for the web portals and the dashboard.
- Run `python manage.py migrate` on every deploy. Among other things, it creates
  the rate-limit cache table.
- A daily cron job running `python manage.py run_daily_maintenance`.

## 4. Code layout

| Path | Responsibility |
|---|---|
| [fth_backend/](../fth_backend/) | Settings, root URLconf, WSGI/ASGI |
| [shared/](../shared/) | **App label `api`** (kept for migration compatibility). Users, addresses, phones, emails, enum values, documents, audit logs, orders, Region III localities, buyer and logistics account API, account code workflows, conversations, mock-buyer models, Django admin registration, seed/purge/map-asset commands. |
| [farmers/](../farmers/) | Farmer models (farms, crops, calendars, listings, expenses, stage photos, code and document requests, token revocation, admin audit events), JWT tokens and auth, V1/V2 registration, R2 helper, marketplace views, workflows, mock buyers, farmer web portal. **Also declares every dashboard permission codename.** |
| [businesses/](../businesses/) | Bulk buyers, order reservations, idempotent order requests, buyer V2 registration and uploads, buyer web portal |
| [logistics/](../logistics/) | Logistics companies, vehicles, trips, manifests, delivery assignments, operations API |
| [dashboard/](../dashboard/) | Staff UI, permissions, verification queue, reports, message reports, filters, Region III validation, map data serving, simulators |
| [database_migrations/](../database_migrations/) | Historical raw SQL schema and local seeds. **Not** general upgrade scripts. |

Module conventions inside apps:

| File | Purpose |
|---|---|
| `api_urls.py` | JSON API routes, mounted under `/api/<app>/` |
| `web_urls.py` | Web portal pages, mounted under `/users/frontend_access/<app>/` |
| `urls.py` | In farmers, businesses and logistics, an empty placeholder (`app_name` only) that nothing includes. In dashboard, the real staff routes. |
| `*_v2.py` | Newer mobile/web flows with R2 uploads. V1 stays for the existing mobile app. |
| `workflows.py`, `code_workflows.py` | State transitions with audit logging |
| `marketplace.py`, `commerce.py`, `operations.py` | Domain views for farmers, buyers and logistics |

## 5. Routing map

**Pagination (opt-in), [shared/pagination.py](../shared/pagination.py).**
Without `?limit=`, these list endpoints return the plain JSON array they
always have:

- buyer `listings/` and `orders/`
- farmer `farms/`, `crops/`, `listings/` and `orders/`
- logistics `vehicles/`, `deliveries/` and `trips/`
- `conversations/` for every role

With `?limit=N` (1–100) and optional `?offset=M`, they return
`{count, limit, offset, next, previous, results}`. Invalid values return 400.
New clients should always send `limit`. Messages use their own `?after=`
cursor, with at most 100 per call.

Root URLconf ([fth_backend/urls.py](../fth_backend/urls.py)), in order:

| Prefix | Target |
|---|---|
| `admin/` | Django admin (all models registered by [shared/admin.py](../shared/admin.py)) |
| `users/frontend_access/farmers/` | Farmer web portal ([farmers/web_urls.py](../farmers/web_urls.py)) |
| `users/frontend_access/businesses/` | Buyer web portal ([businesses/web_urls.py](../businesses/web_urls.py)) |
| `users/frontend_access/logistics/` | Logistics web portal ([logistics/web_urls.py](../logistics/web_urls.py)) |
| `""` → `dashboard/…` | Staff dashboard and simulators ([dashboard/urls.py](../dashboard/urls.py)) |
| `api/farmers/` | Farmer API ([farmers/api_urls.py](../farmers/api_urls.py)) |
| `api/businesses/` | Buyer API ([businesses/api_urls.py](../businesses/api_urls.py)) |
| `api/logistics/` | Logistics API ([logistics/api_urls.py](../logistics/api_urls.py)) |
| `api/` | Legacy aliases `register/` and `verify-code/` → farmer V1 views |
| `""` | Health check: JSON "FTH API is running." |

### Farmer API (`/api/farmers/`)

| Group | Endpoints |
|---|---|
| Account | `register/` (V1), `v2/register/upload-urls/`, `v2/register/`, `login/`, `token/refresh/`, `logout/`, `me/` (GET/PATCH), `v2/me/password/`, `v2/me/phone/` |
| Verification and recovery | `verify-code/`, `code-requests/`, `recover/` |
| Document requests (credentials in the body) | `document-requests/`, `document-requests/<id>/submit/` (V1 URL), `v2/document-requests/<id>/upload-url/`, `v2/document-requests/<id>/submit/` |
| Farms | `farms/` (GET/POST), `farms/<id>/` (PATCH), `v2/farms/` (POST with validated address), `v2/farms/<id>/photo/` |
| Crops | `crop-types/`, `crops/`, `v2/crops/<id>/photo/`, `v2/crops/<id>/stage-photos/[<photo_id>/]` |
| Uploads | `v2/uploads/` (image slot) |
| Listings | `listings/` (GET/POST), `listings/<id>/` (PATCH), `listings/<id>/calendar/`, `listings/<id>/expenses/[<expense_id>/]`, `listings/<id>/pricing/` |
| Orders | `orders/` (read-only) |
| Mock buyers (flag) | `mock-buyers/`, `mock-buyers/<id>/`, `mock-buyers/<id>/replies/<message_id>/` |
| Staff (session auth) | `admin/code-requests/…` (list, detail, review, issue-code, mark-mailed), `admin/farmers/<id>/document-requests/`, `admin/document-requests/<id>/revoke/`, `admin/farmers/<id>/verify/` |
| Messaging and notifications | `conversations/…`, `notifications/…` (see §12) |

### Buyer API (`/api/businesses/`)

`register/` (V1), `v2/register/upload-urls/`, `v2/register/`, `v2/reapply/`,
`verify-code/`, `code-requests/`, `login/`, `token/refresh/`, `logout/`, `me/`,
`listings/`, `delivery-companies/`, `orders/` (GET/POST V1), `v2/orders/`
(idempotent POST), `orders/<id>/cancel/`, `conversations/…` and
`notifications/…`.

### Logistics API (`/api/logistics/`)

`register/` (V1), `v2/register/upload-urls/`, `v2/register/`, `v2/reapply/`,
`verify-code/`, `code-requests/`, `login/`, `token/refresh/`,
`logout/`, `me/`, `vehicles/` (GET/POST), `vehicles/<id>/` (PATCH/DELETE),
`deliveries/`, `trips/` (GET/POST), `trips/<id>/` (PATCH status),
`conversations/…` and `notifications/…`.

## 6. Identity, roles and authentication

### Two separate user systems

- **Application users** live in `USERS` (`shared.models.User`). `role` is an
  integer: the `ordering` value of an `ENUMERATED_VALUES` row of type `role`
  (`Farmer`, `Bulk_Buyer`, `Logistics_Manager`). `is_verified` is `0`
  (unverified), `1` (verified) or `2` (rejected). Passwords are in
  `password_hash`. `deleted_at` is a soft delete.
- **Staff** are Django `auth_user` accounts, signed in with a session at
  `/dashboard/login/`. `AUTH_USER_MODEL` is the default, so every
  `settings.AUTH_USER_MODEL` foreign key (`reviewed_by`, `issued_by`,
  `staff_user` …) points to staff.

### Enum resolution

[shared/registration.py](../shared/registration.py) `resolve_enum_order_id(type, value)`:

- A numeric string is returned as an int.
- Otherwise it looks up the row case-insensitively and returns its `ordering`.
  It tries the legacy `order_id` column first, then `ordering`.

[shared/enums.py](../shared/enums.py) `enum_rows()` lists choices. Users store
the enum's *ordering number*, not `enum_id`.

### JWT tokens

All three roles share one token class, `FarmerRefreshToken`
([farmers/tokens.py](../farmers/tokens.py)):

- Access tokens last 15 minutes. Refresh tokens last 7 days and rotate on every
  refresh.
- Claims are simplejwt's standard set plus **`password_version`**, an HMAC of
  the current `password_hash`. Changing the password invalidates every
  outstanding token.
- Tokens carry **no role claim**. Each authentication class reloads the user and
  checks role, `is_verified == 1` and `deleted_at IS NULL`:
  - `FarmerJWTAuthentication` ([farmers/authentication.py](../farmers/authentication.py))
  - `BuyerAuthentication` and `LogisticsAuthentication` ([shared/account_api.py](../shared/account_api.py))

  So a buyer token is rejected on farmer endpoints, and the reverse.
- Revocation: refresh-token `jti`s go into `FARMER_REVOKED_REFRESH_TOKENS` on
  rotation and logout. Expired rows are pruned only when a new token is revoked.

Web portals keep tokens in `sessionStorage`. Their `api()` helper retries once
after a single-flight refresh.

## 7. Registration and verification

### Registration variants

| Flow | Documents | Notes |
|---|---|---|
| Farmer V1 `POST /api/farmers/register/` | 4 http(s) URLs (`file_url`) | Used by the current mobile app. [farmers/registration.py](../farmers/registration.py) |
| Farmer V2 `v2/register/upload-urls/` → R2 PUT → `v2/register/` | 5 R2 uploads: Utility Bills, Valid_ID, Owner_Address, Farm_Ownership, Profile_Photo | Farm size unit conversion (0.1–1000 ha). Region III address and map pin validated server-side. [farmers/registration_v2.py](../farmers/registration_v2.py) |
| Buyer V1 `POST /api/businesses/register/` | 4 URLs | [businesses/views.py](../businesses/views.py) |
| Buyer V2 `v2/register/upload-urls/` → R2 → `v2/register/` | 4 R2 uploads: birth_certificate, business_utility_bill, business_permit, national_id | `v2/reapply/` replaces documents after a rejection. [businesses/registration_v2.py](../businesses/registration_v2.py) |
| Logistics V1 `POST /api/logistics/register/` | 7 URLs | Also creates the company and the first vehicle. [logistics/views.py](../logistics/views.py) |
| Logistics V2 `v2/register/upload-urls/` → R2 → `v2/register/` | 7 R2 uploads: ltfrb_franchise_for_trucking, vehicle_photo, vehicle_driver_license, national_id, official_receipt, certificate_of_registration, nbi_clearance | Same body as V1 plus `password_confirm` and `uploads`; both addresses need a confirmed map pin. The vehicle photo is linked to the first vehicle. `v2/reapply/` replaces purged documents. [logistics/registration_v2.py](../logistics/registration_v2.py) |

Buyer and logistics V2 share one implementation,
[shared/account_documents.py](../shared/account_documents.py). Each app declares a
`DocumentSet` (kind, role, document types, R2 folder, token prefix, claim table,
audit action) and calls the shared helpers for upload slots, registration,
document storage and reapplication. Each upload token can be claimed once
(`BuyerDocumentUpload` / `LogisticsDocumentUpload`, unique `upload_key`).

Every registration creates, in one transaction: addresses, an unverified `USERS`
row, a `PHONE_NUMBERS` row, the role-specific rows, the documents, and a code
request in `pending_review`.

### Code request state machine

Farmers use `FARMER_CODE_REQUESTS` ([farmers/workflows.py](../farmers/workflows.py)).
Buyers and logistics use `ACCOUNT_CODE_REQUESTS` (kind `businesses`/`logistics`,
[shared/code_workflows.py](../shared/code_workflows.py)).

```mermaid
stateDiagram-v2
    [*] --> pending_review: registration / code-requests / phone change
    pending_review --> approved: staff review
    pending_review --> rejected: staff review (reason required)
    approved --> code_issued: staff issues code (plaintext shown once)
    code_issued --> mailed: staff marks mailed
    code_issued --> expired: mark-mailed after expiry
    mailed --> completed: user redeems code
    code_issued --> code_issued: farmer reissue
    mailed --> code_issued: farmer reissue
    expired --> code_issued: farmer reissue
    pending_review --> completed: manual verify
    approved --> completed: manual verify
```

- **Codes:** 8 characters from `A–Z 2–9` (no I or O), stored with
  `make_password` in `USERS.verification_code`, along with a purpose and an
  expiry 14 days after issue. They are single use.
- **Farmer purposes:** `verification` (makes the farmer verified) and `recovery`
  (`POST recover/` returns tokens for a verified farmer who lost access).
  Verification codes cannot be issued or redeemed while staff document requests
  are pending.
- **`code-requests/`** always returns 202, whether or not anything matched, so it
  doesn't reveal which accounts exist.
- **Redeeming:** `verify-code/` always returns 200 `{valid: bool}`. On success the
  user and phone become verified and the request moves to `completed`.
- **Manual verify:** staff can verify an account directly, with a reason. This is
  audited.
- **Changing a farmer's phone** (`v2/me/phone/`) makes the account unverified
  again and opens a new verification request.
- **Farmer document requests** (`FARMER_DOCUMENT_REQUESTS`: pending → submitted
  or revoked): staff ask for extra documents. Unverified farmers answer with
  username and password in the request body, because they cannot log in.

## 8. Object storage (Cloudflare R2)

Implemented in [farmers/r2.py](../farmers/r2.py) and used by every app.

```mermaid
sequenceDiagram
    participant C as Client
    participant D as Django
    participant R as R2
    C->>D: request upload slot (type, content_type, size)
    D-->>C: presigned PUT URL (10 min) + signed upload token (1 h)
    C->>R: PUT file to pending/<uuid>.<ext>
    C->>D: submit form with upload token(s)
    D->>R: HEAD + range GET (size, type, magic bytes, ETag)
    D->>R: copy to permanent key (CopySourceIfMatch ETag)
    D->>D: save storage_key in DB (transaction)
    D->>R: delete pending object (or delete copies on failure)
```

| Item | Value |
|---|---|
| Documents | jpeg, png or pdf, up to 10 MB. Profile_Photo must be an image. |
| Images | jpeg, png or webp, up to 5 MB |
| Presigned PUT / upload token / presigned GET | 600 s / 3600 s / 300 s |
| Upload token | `django.core.signing`, salt `farmers.r2.upload`. Carries the key, content type, size, doc type or purpose, and the user for images. |
| Permanent keys | `farmers/<uid>/<doctype>/…`, `farmers/<uid>/requests/<rid>/…`, `farmers/<uid>/farms/<farm_id>/…`, `farmers/<uid>/crops/<crop_id>/[<stage>/]…`, `businesses/<uid>/documents/…`, `logistics/<uid>/documents/…`, `messages/<conv>/…` |

The database stores **object keys**, never URLs. Viewing always goes through a
short-lived presigned GET, issued only after a permission check. Staff document
views write a `DOCUMENT_VIEWED` audit entry. `python manage.py check_r2` runs an
end-to-end round trip against the bucket.

## 9. Farmer domain

Code: [farmers/marketplace.py](../farmers/marketplace.py) and [farmers/photos_v2.py](../farmers/photos_v2.py).
Every query is scoped to the caller's farms.

- **Farm:** has an address and a size in hectares. Changing the address creates
  a **new** `ADDRESSES` row, so existing pickup addresses never change. V2 farm
  creation validates the address against the Region III catalogue and a
  confirmed map pin. A farm can have one photo.
- **Crop:** belongs to a farm and has a crop type, `available_stock_kg`,
  `price_per_kg`, an image and stage photos (land_preparation, planting,
  growing, harvesting, packing; at most 10 per stage). **Stock belongs to the
  crop and is shared by all its listings.**
- **Listing** (`MARKETPLACE_LISTINGS`): references a crop and a calendar, with a
  price per kg, a markup and `is_active`.
  - `POST listings/` with `farm_id` + `crop_type_id` creates a crop, a calendar
    and a listing.
  - `POST listings/` with `crop_id` reuses the crop and copies its latest
    calendar.
  - The web portal adds a crop as a hidden listing (`is_active=0`, stock 0).
    Buyers only see `is_active=1`.
- **Calendar** (`CROP_CALENDARS`): date ranges for land preparation, planting and
  harvesting, plus packing duration, expected quantity, pickup address and
  delivery date. A PATCH is **copy-on-write**: if the calendar is shared with
  another listing or already has order items, it is cloned first.
- **Expenses and pricing:** `LISTING_OPERATING_EXPENSES` (tag, amount ≥ 0, date).
  `GET pricing/` suggests a price: total expenses ÷ expected quantity +
  `markup_per_kg`. The markup only feeds this suggestion; buyers are charged
  `listing_price_per_kg`. `CROP_OPERATING_EXPENSES` is the older per-crop table,
  which no API view uses.
- **Orders (farmer view):** orders reserving the farmer's crops, with
  `delivery_status` (not_assigned, awaiting_trip, planned, in_transit,
  completed).
- **No delete endpoints** for farms, crops or listings. Soft-delete columns exist
  and every query respects them.

## 10. Buyer domain: marketplace and orders

Code: [businesses/commerce.py](../businesses/commerce.py).

A listing is visible to buyers when all of these hold:

- it is active;
- its crop and farm are not deleted;
- stock is above 0 and the price is at least 0;
- its calendar belongs to the same crop;
- the crop has not expired.

`farmer_id` appears only for verified farmers.

### Placing an order (`POST orders/`, V1, and `POST v2/orders/`)

Everything below runs in one transaction.

1. **V2 only:**
   - Lock the buyer's `USERS` row.
   - Look up `OrderRequest(buyer, idempotency_key)`:
     - same key and same SHA-256 fingerprint: replay the stored order (200);
     - same key, different fingerprint: 409.
   - **Repeat guard:** if there is already a `reserved` order from the same farm
     for the same crop type, return 409 `repeat_order_confirmation_required`
     unless `confirm_repeat=true`.
2. Lock the listing, then the crop (`select_for_update`). Check stock and expiry.
3. Quote: `quantity × listing_price_per_kg`, rounded half-up to 0.01.
4. Optional delivery company. The company must be verified, the buyer needs a
   business address and the calendar needs a pickup address.
5. Write `ORDERS`, `ORDER_ITEMS` and an `OrderReservation` (`reserved`), and
   reduce the crop stock. Write a `DeliveryAssignment` if a company was chosen.
   V2 also writes an `OrderRequest`.

### Reservation states

```mermaid
stateDiagram-v2
    [*] --> reserved: order placed (stock reduced)
    reserved --> cancelled: buyer cancels, only while not on a trip (stock restored)
    reserved --> delivered: logistics completes the trip
```

`ORDERS.order_status` is **not** maintained by these flows; the reservation
status is the source of truth. The buyer web portal saves a pending order in
`sessionStorage`, so an order with an unknown outcome can be retried with the
same idempotency key.

## 11. Logistics domain

Code: [logistics/operations.py](../logistics/operations.py). Every query is
scoped to the manager's `LogisticsCompany`.

- **Vehicles:** CRUD with soft delete. A vehicle cannot be edited or deleted
  while it has a planned or in-transit trip.
- **Deliveries:** the company's `DeliveryAssignment`s whose reservation is
  `reserved` or `delivered`.
- **Trips:** `POST trips/` takes a vehicle and 1–100 order IDs. It locks the
  vehicle and the assignments, then checks:
  - the vehicle has no active trip;
  - every order is reserved, belongs to this company and is not already on a
    trip;
  - the total kg fits the vehicle's **weight** capacity (volume is not checked).

  It then creates a `DELIVERY_TRIPS` row with the weight utilisation %, and
  `TRIP_MANIFESTS` rows with drop-off sequence numbers.
- **Trip status:** `1 planned → 2 in_transit → 3 completed`, and no other
  transitions. On completion, every reservation on the trip becomes `delivered`.
- `VEHICLE_STATUS_HISTORY` exists in the schema but nothing writes to it.
  Routing, partial delivery and drivers other than the manager are not
  implemented.

## 12. Messaging and notifications

Code: [shared/conversations.py](../shared/conversations.py) and [shared/conversation_urls.py](../shared/conversation_urls.py).
The same routes are mounted under each role's API prefix with that role's
authentication.

| Route | Purpose |
|---|---|
| `conversations/` | GET: list. POST: open a conversation with a user. |
| `conversations/<id>/messages/` | GET: `?after=` cursor, at most 100 per call. POST: body (up to 4000 characters) and/or up to 5 image upload tokens. |
| `conversations/<id>/uploads/` | Image upload slot |
| `conversations/<id>/images/<image_id>/` | Presigned view URL |
| `conversations/<id>/read/` | Advance the read pointer |
| `conversations/<id>/block/` | POST: block. DELETE: unblock. |
| `conversations/<id>/report/` | Report with a reason; appears in the dashboard's message reports |

Rules:

- Conversations exist only between verified users of **different roles**.
- Each pair is stored ordered (`first_id < second_id`) and is unique.
- Messaging is blocked when either side has blocked the other, or the other user
  is deleted, unverified or has the same role.
- The web UI ([shared/static/shared/messages.js](../shared/static/shared/messages.js))
  polls every 30 seconds. There is no websocket or push.

**Mock buyers** ([farmers/mock_buyers.py](../farmers/mock_buyers.py), needs
`ENABLE_MOCK_BUYERS=true`) let a farmer create real, private test buyer accounts
that send canned replies 10–20 seconds after a message, while the dashboard is
open. Deleting one removes its conversations, images and user row.

The older one-way `FARMER_MESSAGES` table remains, but its endpoints have been
removed.

### Notifications

Code: [shared/notifications.py](../shared/notifications.py) (service and
channels) and [shared/notification_api.py](../shared/notification_api.py)
(inbox). Table `NOTIFICATIONS` (`api.0021`).

```mermaid
sequenceDiagram
    participant V as View / workflow
    participant N as notify()
    participant DB as NOTIFICATIONS
    participant C as Channels (after commit)
    V->>N: notify(user, kind, title, body, data, email)
    N->>DB: insert row (same transaction as the event)
    N-->>C: on_commit: EmailChannel, SMS/push channels…
    C-->>C: failures are logged, never raised
```

- `notify()` runs **inside** the event's transaction, so a rolled-back event
  leaves no notification and sends nothing. External delivery runs after
  commit, for every class in `settings.NOTIFICATION_CHANNELS` (env
  `NOTIFICATION_CHANNELS`, comma-separated dotted paths; default
  `shared.notifications.EmailChannel`).
- **Email** is sent only for events marked `email=True` (review decisions and
  farmer document requests), to the user's active `EMAIL_ADDRESSES` rows, or
  for logistics managers without one, the company `contact_email`.
- **SMS / push:** write a class with `send(notification, email)` (copy
  `LogChannel`) and add it to `NOTIFICATION_CHANNELS`. Nothing else changes.

| Kind | Sent to | When | Email |
|---|---|---|---|
| `account.approved` / `account.rejected` | Applicant | Staff review of a farmer, buyer or logistics code request | yes |
| `account.verified` | The user | Code verified, or staff manual verification | no |
| `documents.requested` | Farmer | Staff request more documents | yes |
| `order.placed` | Farmer | Buyer reserves stock (V1 and V2) | no |
| `delivery.assigned` | Logistics manager | An order names their company | no |
| `order.cancelled` | Farmer and assigned company | Buyer cancels | no |
| `trip.planned` / `trip.in_transit` / `trip.completed` | Buyer and farmer of each order on the trip | Trip created or its status changes | no |
| `message.received` | Recipient | New message; at most one unread per conversation | no |

Inbox routes, mounted under each role's prefix with that role's
authentication (`notification_patterns(auth)`):

| Route | Purpose |
|---|---|
| `notifications/` | GET, newest first. `?unread=1`; supports `?limit=`/`?offset=`. Items: `notification_id, kind, title, body, data, created_at, read_at`. |
| `notifications/unread-count/` | GET `{"unread": n}` |
| `notifications/<id>/read/` | POST: mark one read (404 for another user's) |
| `notifications/read-all/` | POST `{"marked_read": n}` |

The three web dashboards include the shared widget
([shared/templates/shared/notifications.html](../shared/templates/shared/notifications.html),
[shared/static/shared/notifications.js](../shared/static/shared/notifications.js)):
a Notifications view, an unread badge that refreshes every minute, and
click-through to the related view (`data-routes`).

## 13. Staff dashboard

Code: [dashboard/](../dashboard/). Server-rendered templates with session login
and CSRF on POSTs.

### Permissions

[dashboard/permissions.py](../dashboard/permissions.py) defines the policy. The
permission codenames are declared on `FarmerCodeRequest`.

| Group (migration 0005/0007) | Permissions |
|---|---|
| Reviewer | view_farmer_applications, view_farmer_code_requests, review_farmer_code_requests, manually_verify_farmer, request_farmer_documents |
| Code-mail clerk | view_farmer_code_requests, issue_farmer_codes, request_farmer_documents |
| Auditor | view_dashboard_reports, view_dashboard_audit_logs, request_farmer_documents |
| Support editor | manage_dashboard_records, request_farmer_documents |

**Superusers, and active staff with no group at all, get every permission.**

### Pages

- Records lists for farmers, bulk buyers and logistics, with filters for
  location, crop, size, body type, capacity and dates. Lists are paged.
- Farmer detail: information and farms tabs, document requests, manual verify,
  delete.
- Unified verification queue: farmer and account requests together, paged at
  50.
- Farmer and account code-request detail pages: review, issue or reissue codes,
  mark mailed, view documents.
- Reports, audit logs, and message reports (viewing a report or image is
  audited).
- Status edits ([dashboard/workflows.py](../dashboard/workflows.py)):
  `BulkBuyer.is_verified` (0/1/2) and `Vehicle.current_health_status` (0–3).
- Delete user: **hard-deletes** the `USERS` row after writing an audit snapshot.

## 14. Web portals

These are browser test clients built on the same JSON API the mobile app uses.

| Portal | Pages | Notes |
|---|---|---|
| Farmer (`/users/frontend_access/farmers/`) | `""` (V2 registration), `login/`, `dashboard/` (home, farms, messages, profile), `address-check/` (POST), `map/…` (public tiles, glyphs, assets, lookup) | [farmers/static/farmers/](../farmers/static/farmers/). Tokens are stored under `fth_access` and `fth_refresh`. |
| Buyer (`/users/frontend_access/businesses/`) | `""` (V2 registration), `login/` (login, verify, request code, reapply), `dashboard/` (marketplace, orders, messages, profile) | [businesses/static/businesses/](../businesses/static/businesses/). Tokens are stored under `fth_buyer_access` and `fth_buyer_refresh`. |
| Logistics (`/users/frontend_access/logistics/`) | `""` (V2 registration with company, first vehicle and 7 documents), `login/` (login, verify, request code, reapply), `dashboard/` (deliveries with trip planning, trips with start/complete, vehicles add/remove, messages, profile) | [logistics/static/logistics/](../logistics/static/logistics/), pages in [logistics/web_views.py](../logistics/web_views.py) (they embed the body-type list). Reuses the buyer `portal.js` and `login.js`, configured by `data-api`/`data-storage`/`data-home` on `<body>`. Tokens are stored under `fth_logistics_access` and `fth_logistics_refresh`. |

Portal pages do no server-side authentication. The protected data comes from
the JWT-protected API.

## 15. Simulators and map data

- **Simulator** ([dashboard/simulator.py](../dashboard/simulator.py)): staff act
  as a farmer, buyer or logistics user against the **real configured database**.
  Access requires `manage_dashboard_records` plus one of the following:
  - `ENABLE_LIVE_SIMULATOR=true`; or
  - `DEBUG`, `ENABLE_LOCAL_SIMULATOR`, a loopback client, a loopback database
    host, and no `X-Forwarded-For` header.

  Live-mode calls are logged.
- **Region III catalogue:** `PROVINCES`, `MUNICIPALITIES` and `BARANGAYS`, from
  the frozen PSGC 2026-Q2 snapshot (migration `api.0013`), plus JSON
  boundary, locality and postal files in `dashboard/static/dashboard/`.
  `region3.validate_address` checks the names and a point-in-polygon match for
  the map pin.
- **Map serving** ([dashboard/map_data.py](../dashboard/map_data.py)): MapLibre
  assets from `node_modules`, glyphs from a zip, vector tiles from
  `local_map_data/philippines.mbtiles`. The farmer portal's copy is public. Its
  CPU-heavy pin lookup is rate-limited per IP (`map_lookup_ip`).

## 16. Audit and retention

- `AUDIT_LOGS` ([shared/audit.py](../shared/audit.py)) is written by two helpers:
  - `log_staff_audit_change` raises on failure.
  - The legacy `_log_audit_change` **silently swallows exceptions**.

  Entries store old and new values as JSON and the client IP (taken from
  `X-Forwarded-For` when present).
- `FARMER_ADMIN_AUDIT_EVENTS` records farmer code-request actions.
- **Daily housekeeping:** `run_daily_maintenance [--days 90] [--dry-run]`
  ([shared/management/commands/run_daily_maintenance.py](../shared/management/commands/run_daily_maintenance.py))
  is the single command to schedule as a daily cron job. It runs the following,
  continues past a failing step, and exits non-zero if any step failed:
  - `purge_rejected_documents`: deletes the R2 documents of farmers rejected
    more than N days ago.
  - `purge_rejected_account_documents [--kind businesses|logistics|all]`: does
    the same for rejected buyers and logistics managers, and also deletes
    objects from replaced documents. `purge_rejected_buyer_documents` still
    works (it is `--kind businesses`).
  - Deletes expired rows from `FARMER_REVOKED_REFRESH_TOKENS`.
- Approved users' documents are kept indefinitely.

## 17. Data model

Uppercase table names are intentional, so quote them in SQL. Most foreign keys
are nullable with `SET_NULL`, and most entities soft-delete (`deleted_at` /
`date_time_deleted`).

```mermaid
erDiagram
    USERS ||--o{ PHONE_NUMBERS : has
    USERS ||--o{ ELECTRONIC_DOCUMENTS : uploads
    USERS }o--|| ADDRESSES : personal_address
    USERS ||--o{ FARMS : owns
    FARMS }o--|| ADDRESSES : located_at
    FARMS ||--o{ CROPS : grows
    CROPS }o--|| CROP_TYPES : of_type
    CROPS ||--o{ CROP_CALENDARS : scheduled_by
    CROPS ||--o{ CROP_STAGE_PHOTOS : documented_by
    CROPS ||--o{ MARKETPLACE_LISTINGS : listed_as
    MARKETPLACE_LISTINGS }o--|| CROP_CALENDARS : uses
    MARKETPLACE_LISTINGS ||--o{ LISTING_OPERATING_EXPENSES : costs
    USERS ||--o{ BULK_BUYERS : operates
    USERS ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDER_ITEMS }o--|| CROP_CALENDARS : from
    ORDERS ||--|| businesses_orderreservation : reserved_by
    businesses_orderreservation }o--|| CROPS : reserves
    ORDERS ||--o| businesses_orderrequest : idempotency
    USERS ||--o| LOGISTICS_COMPANIES : manages
    LOGISTICS_COMPANIES ||--o{ VEHICLES : owns
    ORDERS ||--o| logistics_deliveryassignment : assigned
    logistics_deliveryassignment }o--|| LOGISTICS_COMPANIES : to
    logistics_deliveryassignment }o--o| DELIVERY_TRIPS : on
    DELIVERY_TRIPS }o--|| VEHICLES : uses
    DELIVERY_TRIPS ||--o{ TRIP_MANIFESTS : stops
    USERS ||--o{ FARMER_CODE_REQUESTS : requests
    USERS ||--o{ ACCOUNT_CODE_REQUESTS : requests
    USERS ||--o{ FARMER_DOCUMENT_REQUESTS : asked_for
    USERS ||--o{ CONVERSATIONS : participates
    CONVERSATIONS ||--o{ CONVERSATION_MESSAGES : contains
    CONVERSATION_MESSAGES ||--o{ MESSAGE_IMAGES : attaches
    CONVERSATIONS ||--o{ MESSAGE_REPORTS : reported
```

### Tables by owner app

| App | Tables |
|---|---|
| shared (`api`) | USERS, ADDRESSES, PHONE_NUMBERS, EMAIL_ADDRESSES, ENUMERATED_VALUES, ELECTRONIC_DOCUMENTS, AUDIT_LOGS, ORDERS, ORDER_ITEMS, ORDER_STATUS_HISTORY, ACCOUNT_CODE_REQUESTS, NOTIFICATIONS, FARMER_MESSAGES (legacy), CONVERSATIONS, CONVERSATION_MESSAGES, MESSAGE_IMAGES, MESSAGE_BLOCKS, MESSAGE_REPORTS, PROVINCES, MUNICIPALITIES, BARANGAYS, api_mockbuyer, api_mockbuyerreply |
| farmers | FARMS, CROP_TYPES, CROPS, CROP_CALENDARS, CROP_STAGE_PHOTOS, CROP_OPERATING_EXPENSES, MARKETPLACE_LISTINGS, LISTING_OPERATING_EXPENSES, FARMER_CODE_REQUESTS, FARMER_DOCUMENT_REQUESTS, FARMER_REVOKED_REFRESH_TOKENS, FARMER_ADMIN_AUDIT_EVENTS |
| businesses | BULK_BUYERS, businesses_orderreservation, businesses_orderrequest, businesses_buyerdocumentupload |
| logistics | LOGISTICS_COMPANIES, VEHICLES, DELIVERY_TRIPS, TRIP_MANIFESTS, VEHICLE_STATUS_HISTORY, logistics_deliveryassignment |

### Database constraints

These are the constraints enforced in the database itself:

- **Value checks** (migrations `farmers.0014`, `api.0020`, `businesses.0007`
  and `logistics.0005`):

  | Constraint | Rule |
  |---|---|
  | `crop_stock_nonnegative`, `crop_price_nonnegative` | `CROPS` stock and price ≥ 0 |
  | `listing_price_nonnegative` | `MARKETPLACE_LISTINGS` price ≥ 0 |
  | `listing_is_active_flag` | `is_active` is 0 or 1 |
  | `user_is_verified_state` | `USERS.is_verified` is 0 (unverified), 1 (verified) or 2 (rejected) |
  | `order_total_nonnegative` | `ORDERS.total_payment` ≥ 0 |
  | `order_item_quantity_positive`, `order_item_price_nonnegative` | `ORDER_ITEMS` quantity > 0 and price ≥ 0 |
  | `reservation_status_valid` | reserved, cancelled or delivered |
  | `vehicle_weight_capacity_positive`, `vehicle_volume_capacity_positive` | `VEHICLES` capacities > 0 |

  NULL passes every check, because the legacy columns are nullable.

  The checks were added as PostgreSQL **`NOT VALID`** constraints. They apply
  to every new or updated row immediately, but the migration does not scan or
  fail on existing rows. `python manage.py audit_data_integrity` prints
  violation counts and row IDs. `--validate` marks clean checks VALID.
- **Index:** `PHONE_NUMBERS.mobile_number`, used for verification and recovery
  lookups.
- `uq_enumerated_value (type, value)`
- `conversation_pair`, `conversation_ordered_pair`
- `message_block_pair`, `message_block_not_self`
- `buyer_order_request_key (buyer, key)`
- unique `BuyerDocumentUpload.upload_key`
- unique `MessageImage.storage_key` and `upload_key`
- unique `FarmerRevokedRefreshToken.jti`
- non-negative amount checks on both expense tables and on `markup_per_kg`
- one-to-one order links (reservation, delivery assignment, order request)

**Reported but not enforced:** duplicate enum values that differ only by case.
Some databases name the enum ordering column `order_id`, so a database rule
on it isn't portable.

**Phone numbers** ([shared/phones.py](../shared/phones.py)):

- New and changed numbers are stored as `+639XXXXXXXXX`.
- Lookups (verify-code, recover, code-requests, phone change) match every
  equivalent spelling (`09…`, `639…`, `9…`), so older rows keep working.
- `python manage.py normalize_phone_numbers [--apply]` rewrites older rows. It
  is a dry run by default and skips numbers that would collide with another
  user's.

### Migration history

Latest migration per app:

| App | Latest migration |
|---|---|
| shared/api | `0021_notifications` |
| farmers | `0014_integrity_checks` |
| businesses | `0007_integrity_checks` |
| logistics | `0006_logisticsdocumentupload` |

The original tables come from
[database_migrations/20260930_local_dev_schema.sql](../database_migrations/20260930_local_dev_schema.sql).
A fresh database needs that script **before** `migrate`.

## 18. Throttling and abuse protection

Rate limits for public and credential-checking endpoints are in
[shared/throttles.py](../shared/throttles.py). Two kinds work together:

- **Per IP:** generous, because mobile carriers share one IP across many
  people.
- **Per account:** strict, keyed on the `username` or `phone_number` in the
  request body (case-insensitive).

Rates are in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]` and can be overridden
with `THROTTLE_*` environment variables. A limited request gets 429.

| Endpoints | Scopes (default rate) |
|---|---|
| `login/` (all three roles) | `login_ip` (100/h) + `login_account` (10/h per username) |
| `verify-code/` (all roles), farmer `recover/` and `code-requests/` | `code_ip` (60/h) + `code_account` (10/h per phone number or username) |
| Buyer and logistics `code-requests/`, farmer `document-requests/…` (credentials in the body) | `code_ip` (60/h) + `login_account` (10/h) |
| `token/refresh/` (all roles) | `refresh_ip` (600/h) |
| V1 `register/` (all roles) | `register_ip` (20/h) |
| Public map pin lookup | `map_lookup_ip` (300/h) |
| Farmer and buyer V2 registration and uploads | 20/h and 60/h per IP (fixed in their views) |
| Farmer V2 document-request upload and submit | 60/h per IP + `login_account` |
| Farmer password and phone change | 10/h per user |
| Farmer photo endpoints | 120/h per user |
| Authenticated domain endpoints (orders, listings, messaging, trips) | None |

- **Shared counters:** they live in the database cache, so limits hold across
  all gunicorn workers.
- **Client IP:** taken from `X-Forwarded-For` with `NUM_PROXIES=1`, so only the
  address added by Render's proxy counts. A client can't bypass the limit by
  sending a spoofed header.
- **Under `manage.py test`:** default rates are very high, and the throttle
  tests ([shared/test_throttles.py](../shared/test_throttles.py)) set their own
  low rates.

## 19. Testing and tooling

- Tests live in each app (`tests.py` and `test_*.py`), plus a few Node tests
  (`test_*.js`).
- The tests need PostgreSQL. Put local credentials in `.env`.
- Run `python manage.py prepare_test_database` first. It recreates
  `test_<NAME>` on a local host and loads the historical schema. Then always
  run tests with `--keepdb`.
- Checks:
  - `python manage.py check`
  - `python manage.py makemigrations --check --dry-run`
  - `FTH_DATABASE_TESTS=1 python manage.py test farmers businesses logistics shared dashboard --keepdb`
    (the variable includes the integration tests)
  - `node --test farmers/test_*.js dashboard/test_*.js logistics/test_*.js`
  - `python -m ruff check .` and `python -m ruff format --check .`
    (applied migrations are excluded)
- **CI** ([.github/workflows/ci.yml](../.github/workflows/ci.yml)) runs on
  pushes to `main`, `fth-web-v2` and `super-fth`, and on pull requests. It
  starts a PostgreSQL 17 service and runs everything above, plus a check that
  production settings refuse to start without `SECRET_KEY`.
- Seed commands (`seed_users`, `seed_farms`) refuse to run against a non-local
  database host.

## 20. Known gaps and risks

Kept in sync with the backlog. Remove an item here (and log it in the
changelog) when it is fixed.

1. **Security:**
   - `check --deploy` reports mail.E001 until `EMAIL_HOST` is set on Render.
     It also warns that HSTS subdomains and preload are off, which is
     deliberate until there's a custom domain.
   - Ungrouped staff get full dashboard access.
   - No `LOGGING` configuration.
2. **Fresh-database setup** depends on raw SQL and is not purely migration-driven.
3. **Data rules on existing rows:** run `audit_data_integrity --validate`
   against production once its counts are zero. Enum duplicates are reported
   only. `gps_coordinates` may contain region names instead of coordinates.
4. **Pagination is opt-in.** Older clients that send no `limit` still get
   full lists.
5. **The daily cron job must be created in Render:**
   `python manage.py run_daily_maintenance`.
6. **Status columns that no flow keeps up to date:** `ORDERS.order_status`,
   `BULK_BUYERS.is_verified` and `LOGISTICS_COMPANIES.is_verified` are not
   updated by the verification or order flows.
7. **Not built:** payments, SMS/push notification providers (the channel
   hook exists), and the
   older `CROP_OPERATING_EXPENSES` has no API.
