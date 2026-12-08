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
