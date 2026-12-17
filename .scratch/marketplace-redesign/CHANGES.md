# Marketplace redesign: change log

Every code change made for the tickets in `issues/`, so you can review them later. Nothing here is committed yet; check it with `git status` / `git diff`.

**How it was checked:** after each ticket, the full Python test suite ran against the preinitialized PostgreSQL test database (`FTH_DATABASE_TESTS=1 ... manage.py test --keepdb`), along with `ruff check` and `ruff format`. The JavaScript portal tests ran with `node --test` whenever portal files changed. The baseline before any change was **333 tests passing**.

---

## Ticket 01: Lowercase Verification Codes are accepted

**Behaviour:** Verification Codes typed in lowercase, or with spaces or dashes, now verify the Account (Buyers, Mover Managers and Farmers, including Farmer recovery codes). Codes from before the review workflow (plain-text "legacy" codes) still need an exact match, as before. Wrong codes are still rejected and still count towards the throttle.

**Files:**
- `shared/verification_codes.py` (new): `normalize_code()` removes spaces and dashes and upper-cases. Also holds the code alphabet and length, which both issuers now share.
- `shared/code_workflows.py`: `verify_account_code()` normalises the typed code before checking a hashed code. The legacy branch is unchanged.
- `farmers/serializers.py`: `FarmerCodeRecoverySerializer` accepts up to 32 characters (room for separators) and normalises the code. This covers both `verify-code/` and `recover/`.
- `farmers/workflows.py`: uses the shared alphabet and length when issuing a code.

**Tests:** `shared/test_account_rules.py`: `NormalizeCodeTests`, plus Buyer and Mover lowercase codes, legacy exact match, and Farmer lowercase code.

---

## Ticket 02: Verified covers the whole Account

**Behaviour:**
- Whenever an Account becomes Verified (code redeemed, legacy code, Staff manual verification, for Buyers, Mover Managers and Farmers), **all its phone numbers and email addresses** are marked verified. Before, only phones were, and the legacy path marked neither.
- The separate `is_verified` flag on a Buyer's Business (`BULK_BUYERS`) and on a Mover (`LOGISTICS_COMPANIES`) is **removed**.
- Dashboard Bulk Buyers list: the status column now shows the owner Account's state (Verified / Pending / Rejected) as **read-only text**. Before, it was a dropdown that set the Business flag. The status filter, sorting and the summary counts all read the Account's state. Posting a status change for a Business now returns 403.

**Migrations:**
- `businesses/migrations/0008_remove_business_verified_flag.py` drops `BULK_BUYERS.is_verified`.
- `logistics/migrations/0007_remove_mover_verified_flag.py` drops `LOGISTICS_COMPANIES.is_verified`.

⚠️ This deletes the old flag values. They were never used to decide anything outside the dashboard dropdown, and a Business's state now comes from its Account.

**Files:**
- `shared/code_workflows.py`: new `mark_contacts_verified(user)`, used by every verification path.
- `farmers/views.py`, `farmers/workflows.py`: use the helper.
- `businesses/models.py`, `logistics/models.py`: field removed.
- `businesses/views.py`, `logistics/views.py`: registration no longer sets the field.
- `dashboard/services.py`, `dashboard/views.py`, `dashboard/workflows.py`, `dashboard/templates/dashboard/records.html`: Business status comes from the Account. The `businesses` status workflow is removed.
- `database_migrations/demo_dashboard_records.sql`: the demo seed no longer inserts the dropped columns.

**Tests:**
- New in `shared/test_account_rules.py`: code redemption verifies every phone and email; manual verification verifies emails.
- Updated in `dashboard/test_filters.py`: Business status comes from the owner; posting a Business status is 403.
- Updated in `dashboard/tests.py`: the workflow test now uses vehicles, and a new test checks that Businesses have no workflow.

---

## Ticket 03: One phone number per Account

**Behaviour:**
- Farmer, Buyer and Mover Manager registration (v1 and v2, API and portal) rejects a phone number that another **active** Account already holds, in any spelling (`0917…`, `+63917…`, `63917…`, with spaces), with the message "This phone number is already used by another account."
- Numbers held only by deleted Accounts can be reused.
- `manage.py audit_data_integrity` now reports **phone numbers shared by more than one active account**, printing only Account ids, never the numbers.

**Not done (by design):** no database uniqueness rule yet. Existing shared numbers must be sorted out first, and the audit lists them.

**Files:**
- `shared/registration.py`: `phone_number_in_use()` and the message.
- `businesses/serializers.py`, `logistics/serializers.py`, `farmers/serializers.py`: field validators.
- `shared/management/commands/audit_data_integrity.py`: `shared_phone_numbers()` and the report line.

**Tests:**
- New in `shared/test_account_rules.py`: every registration serializer and every spelling, deleted-Account reuse, and the audit listing.
- Six existing no-database registration test classes now stub the phone check, since it needs the database. The real check is covered by the new tests.
- `logistics/test_registration_v2.py`: the reused-upload-token test registers its second Account with a different phone, so only the tokens are at fault.

---

## Ticket 04: Mover API alongside Logistics

**Behaviour:**
- Every Mover endpoint answers under **`/api/movers/`** as well as `/api/logistics/`.
- `/api/logistics/` responses carry `Deprecation: true` and `Link: </api/movers/…>; rel="successor-version"`.
- Code that reverses `logistics_api:*` still gets `/api/logistics/`; the new prefix is reversed with `movers_api:*`.
- The Mover web portal (dashboard, sign-in, registration, messages, notifications) now calls `/api/movers/`.
- Visible wording now says **Mover**:
  - Portal titles: "MOVER PORTAL", "Mover registration".
  - Registration blurb: "For Movers of any size, from trucking fleets to a single motorbike."
  - Dashboard sidebar and page title: "Movers". The verification queue filter says "Movers" and the rows say "Mover Manager".
  - Code request detail: "Mover". Reports card: "Mover vehicles".
  - Buyer and Farmer portals: "Message Mover". Error text: "Mover role is not configured."

**Files:**
- `fth_backend/urls.py`: new `api/movers/` include.
- `shared/middleware.py` (new): `DeprecatedLogisticsApiMiddleware`, registered in `fth_backend/settings.py`.
- Templates: `logistics/templates/logistics/{dashboard,login,register}.html`, `dashboard/templates/dashboard/{account_code_request_detail,verification_requests,reports}.html`.
- JS: `logistics/static/logistics/register.js`, `businesses/static/businesses/{portal,dashboard}.js`, `farmers/static/farmers/dashboard_web.js`.
- Python labels: `dashboard/{services,views,account_views,permissions,simulator}.py`, `logistics/registration_v2.py`, `businesses/commerce.py`.

**Tests:**
- New: `logistics/test_movers_alias.py`. Every logistics route resolves to the same view under `/api/movers/`, the Deprecation header is set, and both prefixes answer.
- Updated wording or prefix expectations: `dashboard/test_account_detail.py`, `dashboard/tests.py`, `logistics/test_web.py`, `shared/test_notifications.py`.

**Result after tickets 01–04:** 349 Python tests pass (333 + 16 new), and the JavaScript portal tests pass.

---

## Ticket 07: Crop Stage is what the Farmer reports

**Behaviour:**
- A Crop's stage on the Staff dashboard is the stage the Farmer reported. If they haven't reported one, it shows **"Not reported"**; a Crop with no calendar shows "No calendar". Nothing works out a stage from dates any more, so "Delivered" never appears just because a delivery date passed, and "Scheduled" and "Awaiting planting" are gone.
- Farmers report the stage with a new `crop_stage` field on `GET/PATCH /api/farmers/listings/<id>/calendar/`. The values are `land_preparation`, `planting`, `growing`, `harvesting`, `packing`, `ready_for_delivery`, `delivered`, or `null` to clear it.
- Editing a calendar's dates **keeps** the reported stage. Before, every schedule edit wiped it.
- The Farmer web portal's calendar dialog has a **Crop stage** picker, and the calendar summary shows the stage.
- The demo seed command (`seed_farms`) picks a plausible stage from its seed schedule with its own helper, which never returns "Delivered".

**Files:**
- `farmers/crop_stages.py` (new): the seven stages and their mapping to the stored `calendar_status`.
- `farmers/marketplace.py`: `crop_stage` on `ListingCalendarSerializer`; a schedule edit no longer resets `calendar_status`.
- `dashboard/services.py`: `crop_calendar_stage()` (date-based) removed, and `farm_crops_with_stage()` shows the reported stage only.
- `shared/management/commands/seed_farms.py`: `planned_stage()` for demo data.
- `farmers/templates/farmers/dashboard.html`, `farmers/static/farmers/dashboard_web.js`: the picker.

**Tests:**
- `farmers/test_marketplace.py`: new `test_farmer_reports_the_crop_stage`; the schedule-copy test now expects the stage to be kept.
- `shared/tests.py`: the stage tests were rewritten for the seed helper and for "Not reported".

**Result:** 350 Python tests and the JavaScript tests pass.

---

## Ticket 09: Proposed Orders (v3)

**Behaviour:** a new Order flow on new **v3 endpoints**. v1 (`orders/`) and v2 (`v2/orders/`) are untouched, and v3 Orders never appear in their lists.

| Who | Endpoint | What it does |
|---|---|---|
| Buyer | `POST /api/businesses/v3/orders/` | Propose: `listing_id`, `quantity_kg`, `agreed_price_per_kg` (may differ from the Listing price), `idempotency_key` (UUID; a retry returns the same Order, and the same key with a different payload gives 409). Status **Proposed**, no stock held, and the Farmer is notified. |
| Buyer | `GET /api/businesses/v3/orders/[?status=]`, `GET …/v3/orders/<id>/` | Own v3 Orders, with full status history. |
| Buyer | `POST …/v3/orders/<id>/withdraw/` | Proposed or Accepted → **Withdrawn**; held stock is released and the Farmer is notified. |
| Farmer | `GET /api/farmers/v3/orders/[?status=]`, `GET …/v3/orders/<id>/` | Orders on the Farmer's own Listings. |
| Farmer | `POST …/v3/orders/<id>/accept/` `{pickup_date}` | Proposed → **Accepted**: the Pickup Date is set (not in the past) and **stock is held**. Fails with 409 if the stock is gone. The Buyer is told to pay within 24 hours. |
| Farmer | `POST …/v3/orders/<id>/decline/` `{reason?}` | Proposed → **Declined**; the Buyer is notified with the reason. |

**Design notes:**
- A v3 Order reuses the existing `ORDERS` and `ORDER_ITEMS` rows. Its terms live in a new **`ORDER_TERMS`** table: Listing, Crop, Farmer, quantity, Agreed Price, Order Status, Pickup Date, whether stock is held, and timestamps.
- Every status change is written to a new **`ORDER_STATUS_CHANGES`** table, with who made it (buyer, farmer, mover, staff or system).
- All status changes go through one module, `businesses/order_flow.py`. It locks rows (`SELECT … FOR UPDATE`) so concurrent requests can't double-hold stock.

**Migration:** `businesses/migrations/0009_order_terms_v3.py`.

**Files:** `businesses/models.py` (`OrderTerms`, `OrderStatusChange`), `businesses/order_flow.py` (new), `businesses/orders_v3.py` (new), `farmers/orders_v3.py` (new), `businesses/api_urls.py`, `farmers/api_urls.py`, `shared/notifications.py` (new kinds `order.proposed`, `order.accepted`, `order.declined`, `order.withdrawn`).

**Tests:** `businesses/test_orders_v3.py`, `ProposedOrderTests` (9 tests).

---

## Ticket 10: Unpaid Orders lapse

**Behaviour:** an Accepted v3 Order not paid within **24 hours** of acceptance becomes **Lapsed**. Its stock is released and both the Buyer and the Farmer are notified (`order.lapsed`). The history records it as done by "system".

**New command:** `python manage.py process_order_deadlines`. ⚠️ **It needs scheduling every 15 minutes** (a Render cron job). The daily maintenance job is not frequent enough. It is safe to run twice at once: each Order is locked with `SKIP LOCKED` and re-checked, so stock is never released twice. Later tickets will add their own deadlines to this command.

**Files:** `businesses/order_flow.py` (`lapse_due_orders`, `PAYMENT_WINDOW`), `businesses/management/commands/process_order_deadlines.py` (new), `shared/notifications.py`.

**Tests:** `LapseTests` (2): lapses exactly once, leaves fresh and Proposed Orders alone, and a Lapsed Order can't be withdrawn.

---

## Ticket 11: Preorders

**Behaviour:**
- A Listing whose Crop has **no harvested stock** but has an **expected quantity** and a **harvesting window** on its calendar takes **Preorders**.
- Accepted Preorders on one Crop may take at most **80% of the expected quantity**. This is checked at proposal and again, under a lock, at acceptance.
- A Preorder's **Pickup Date must fall within the harvesting window** (inclusive).
- No stock is taken from the Crop for a Preorder, since none exists yet.
- New **`GET /api/businesses/v3/listings/`**: the v1 listing fields plus `is_preorder`, `expected_quantity_kg`, `preorder_available_kg`, `harvesting_start`, `harvesting_end` and `farmer_delivers`. Preorder Listings appear only in this v3 feed, never in the v1 feed.
- Every v3 Order shows `is_preorder`.

**Not covered yet:** when the harvest comes in, the Farmer enters the stock they have *left after* Preorders. Nothing yet subtracts Preorders automatically. Ticket 19 holds the Preorder Farmer Payout until Ready for Delivery.

**Migration:** `businesses/migrations/0010_order_terms_preorder.py`.

**Files:** `businesses/order_flow.py` (`is_preorder_listing`, `orderable_listings`, `preorder_room`, `commit_preorder`), `businesses/orders_v3.py` (`ListingsV3View`), `businesses/api_urls.py`.

**Tests:** `PreorderTests` (4).

---

## Ticket 12: Who carries the Order

**Behaviour:**
- A Farmer can mark a Listing **"Farmer delivers"**: `farmer_delivers` on create and on `PATCH /api/farmers/listings/<id>/`, and it is shown in the Farmer's listing data.
- Buyers see `farmer_delivers` in the v3 listing feed.
- When proposing, the Buyer sends `delivery_choice`: `delivery` (default) or `buyer_pickup`.
- Each v3 Order records `fulfilment`: `buyer_pickup`, `farmer_delivers` (the Listing says so and the Buyer chose Delivery), or `mover` (an Open Delivery later). It is **fixed at proposal**, so later changes to the Listing don't affect it.

**Migrations:** `businesses/migrations/0011_who_carries_the_order.py`, `farmers/migrations/0015_who_carries_the_order.py` (adds `MARKETPLACE_LISTINGS.farmer_delivers`, default false).

**Files:** `farmers/models.py`, `farmers/marketplace.py`, `businesses/models.py`, `businesses/order_flow.py`, `businesses/orders_v3.py`.

**Tests:** `WhoCarriesTheOrderTests` (2).

**Result after tickets 09–12:** 367 Python tests pass.

---

## Ticket 13: Road distance from OpenRouteService (ADR 0003)

**Behaviour:**
- New `shared/routing.py`: `road_distance_km(origin_gps, dest_gps)` asks OpenRouteService (driving-car) for the road distance between two `"lat, lng"` map pins.
- The answer is in km, rounded to 2 decimals, and cached for 7 days per pair of pins.
- It **never guesses**. A missing key, an unreachable service, an unreadable pin or no road route raises `RoutingError` with a clear message.
- Wherever a distance is shown, the attribution `© OpenStreetMap contributors` is shown with it, as the ORS/OSM licence requires.
- Uses Python's built-in `urllib`, so no new dependency.

**⚠ Settings you need:**
- `OPENROUTESERVICE_API_KEY` is required. Without it, Delivery quotes return 503 "Road distance is not configured". Buyer Pickup still works. Free key at openrouteservice.org.
- `OPENROUTESERVICE_URL` is optional; the default is the public directions endpoint.

**Files:** `shared/routing.py`, `fth_backend/settings.py`.

**Tests:** `shared/test_routing.py` (5): km result and lng/lat order, caching, service failures become errors (never a distance), bad or missing pins, missing key. No real network calls.

---

## Ticket 15: Rate Card and Delivery Fee (ADR 0004)

**Behaviour:**
- **Rate Card**:
  - New table `RATE_CARD_BANDS`. Each band has a maximum weight, a base fee and a per-km rate.
  - Seeded with the ADR 0004 starting rates: ≤20 kg ₱49 + ₱6/km; ≤300 kg ₱115 + ₱20/km; ≤600 kg ₱200 + ₱20/km; ≤1000 kg ₱280 + ₱20/km; ≤5000 kg ₱1600 + ₱36/km.
  - The seed only runs when the table is empty.
- **Delivery Fee** = base fee + per-km rate × road distance. It uses the smallest band that fits the Order's weight, and the distance runs from the Farm's map pin to the Business's map pin.
- **Orders above the largest band** get a 400: "Orders over 5000 kg cannot be delivered; choose Buyer Pickup instead."
- **Buyer Pickup has no Delivery Fee**, and no distance lookup is made.
- **New `GET /api/businesses/v3/listings/<id>/quote/?quantity_kg=&agreed_price_per_kg=&delivery_choice=`**:
  - Returns `produce_total`, `distance_km`, `delivery_fee`, `total` and `route_attribution`, so the Buyer sees the full price before proposing.
  - `agreed_price_per_kg` is optional; it defaults to the listed price.
- **Proposing** quotes the fee and stores `distance_km` and `delivery_fee` on the Order Terms. `Order.total_payment` = produce + fee.
- **When the Farmer accepts**, the fee is re-priced from the current Rate Card using the stored distance, then **fixed**. Later Rate Card edits don't change accepted Orders.
- **Routing errors:**
  - Service not configured or unavailable → **503**.
  - Bad or missing map pin → **400**.
  - Nothing is ever guessed.
- **Dashboard page "Rate Card"** (`/dashboard/rate-card/`):
  - Staff can edit, add and delete bands.
  - Needs the new permission `businesses.manage_rate_card` (superusers have it). It is in the side nav.
  - Every change is written to the audit log as `RATE_CARD_BAND_UPDATED`, `RATE_CARD_BAND_CREATED` or `RATE_CARD_BAND_DELETED`, with old and new values.
  - The page rejects negative fees, non-numbers, duplicate weights, weights of 1,000,000 kg or more, and an empty card.
  - Two bands' weights can be swapped in one save.
- Every v3 Order and Buyer view shows `distance_km`, `delivery_fee`, `total` and `route_attribution`.

**Migrations:** `businesses/migrations/0012_rate_card_and_delivery_fee.py` (table, permission, the Order Terms fee and distance columns), `0013_seed_rate_card.py` (starting rates).

**Files:**
- New: `businesses/delivery_fees.py`, `dashboard/rate_card.py`, `dashboard/templates/dashboard/rate_card.html`.
- Changed: `businesses/order_flow.py` (`propose` quotes, `accept` fixes the fee), `businesses/orders_v3.py` (`QuoteSerializer`, `ListingQuoteV3View`), `businesses/api_urls.py`, `dashboard/urls.py`, `dashboard/permissions.py`, `dashboard/templates/dashboard/base.html`.

**Tests:**
- `RateCardAndDeliveryFeeTests` (6): seeded rates, quote totals, pickup has no fee, oversize refused, routing errors, fee fixed at acceptance.
- `RateCardDashboardTests` (4): edit/add/delete with audit, invalid input refused, weight swap, Staff without the permission are kept out.
- The test base now stubs road distance at 30 km and gives the test Buyer a Business with a map pin.

**Note:** a Buyer needs a Business address with a map pin before they can quote Delivery. The Buyer web registration form already requires one, but the API treats `gps_coordinates` as optional. A Buyer without a pin gets a clear 400 on Delivery quotes, while Buyer Pickup still works. Making the pin required in the API is a small follow-up if you want it.

**Result after tickets 13 and 15:** 382 Python tests and 4 JS tests pass.

---

## Ticket 05: Mover in the data model

**Behaviour:** nothing changes for users. The data model now uses the glossary's names, and every row and every Account's role is kept.

| Before | After |
|---|---|
| model `LogisticsCompany`, table `LOGISTICS_COMPANIES` | model `Mover`, table `MOVERS` |
| `logistics_business_id` (primary key) | `mover_id` |
| `business_name` | `mover_name` (**Business** is reserved for Buyers) |
| `user.logistics_business` / `address.logistics_businesses` | `user.mover` / `address.movers` |
| `Vehicle.logistics_business` (column `logistics_business_id`) | `Vehicle.mover` (column `mover_id`) |
| `DeliveryAssignment.company` (column `company_id`) | `DeliveryAssignment.mover` (column `mover_id`) |
| `LogisticsDocumentUpload` | `MoverDocumentUpload` |
| role value `Logistics_Manager` (ordering 3) | `Mover_Manager` (**same ordering 3**, so no Account's role changes) |
| address type `logistics_business` | `mover` |
| index `idx_logistics_companies_address` | `idx_movers_address` |

**Kept for compatibility:**
- **API JSON keys are unchanged** (`company_id`, `business_name`, `delivery_company_id`), so existing clients keep working. Responses also include the new `mover_name`, which the portals now read.
- Mover registration (v1 and V2) still accepts `"role": "Logistics_Manager"` from older clients and saves it as `Mover_Manager`.

**Migration:** `logistics/migrations/0008_mover_names.py`. It is renames only, and it can be reversed (the role and address-type renames go back too).

**SQL scripts updated** to the new names: `database_migrations/demo_dashboard_records.sql`, `remove_demo_dashboard_records.sql` and `20260930_local_dev_seed.sql`.
- The demo rows' *data* (usernames like `fth_demo_20261118_logistics_01`, the name `TEST LOGISTICS COMPANY 01`) is unchanged, so the removal script still finds rows that already exist.
- Audit rows that still name the old table are matched as well.
- The historical schema file (`20260930_local_dev_schema.sql`) is left alone: it is history, and the migrations rename on top of it.

**Verified:**
- **A clone of the local dev database was migrated** with a throwaway script.
  - All 54 tables kept every row.
  - The 4 Movers were kept, and the roles went from `Logistics_Manager` (3) to `Mover_Manager` (3).
  - The clone was then dropped. ⚠ **Your real dev database is 16 migrations behind** (api 0019 onwards). Run `python manage.py migrate` when ready.
- `prepare_test_database` rebuilt the test database from scratch, and the full suite passed on it.

**Files:** `logistics/models.py`, `logistics/serializers.py`, `logistics/views.py`, `logistics/operations.py`, `logistics/registration_v2.py`, `logistics/api_urls.py`, `logistics/static/logistics/{dashboard,register}.js`, `businesses/commerce.py`, `businesses/static/businesses/dashboard.js`, `shared/account_api.py`, `shared/notifications.py`, `shared/code_workflows.py`, `shared/conversations.py`, `shared/management/commands/seed_users.py`, `dashboard/account_views.py`, `dashboard/static/dashboard/simulator.js`, `dashboard/templates/dashboard/account_code_request_detail.html`, and the tests that create Movers.

**Tests:** `logistics/tests.py` `MoverModelTests` (2): the table and field names have no "business" in them, and the old role value is accepted. **Result:** 383 Python tests and 4 JS tests pass.

---

## Ticket 06: Mover in the rest of the code (docs: see the docs entry below)

**Behaviour for users:**
- **The Mover web portal moved** to `/users/frontend_access/movers/` (register, `login/`, `dashboard/`).
  - The old `/users/frontend_access/logistics/...` addresses **redirect permanently** to it, keeping the query string.
  - ⚠ The portal's session keys changed from `fth_logistics_*` to `fth_movers_*`, so anyone already signed in to the Mover portal **has to sign in once more**.
- **The Staff dashboard's Mover section** is now `/dashboard/movers/` (was `/dashboard/logistics/`). Code requests are at `/dashboard/account-code-requests/movers/`. Old dashboard bookmarks for the section give 404; it is staff-only, so I didn't add a redirect.
- The `/api/movers/` endpoints are unchanged. **`/api/logistics/` is still served as the deprecated alias.**
- The Mover sign-in page title said "Logistics sign in"; it now says "Mover sign in".

**Code:**
- **The Python package `logistics/` is now `movers/`**, with `templates/movers/`, `static/movers/` and `movers.css`.
- Classes and functions were renamed:
  - `LogisticsView` → `MoverView`
  - `LogisticsAuthentication` → `MoverAuthentication`
  - `LogisticsRegistrationSerializer` → `MoverRegistrationSerializer` (and the V2 one)
  - `create_logistics_account` → `create_mover_account`
  - `LOGISTICS_DOCUMENTS` → `MOVER_DOCUMENTS`
- URL names: `logistics_web_*` → `mover_web_*`, the `logistics:dashboard` namespace → `movers:dashboard`, and `logistics_api:` → `movers_api:`. `logistics_api:` still reverses to the deprecated `/api/logistics/` prefix.
- Throttle scopes: `logistics_register_v2` → `movers_register_v2`, `logistics_upload_v2` → `movers_upload_v2`.
- The audit action `LOGISTICS_DOCUMENT_REPLACED` → `MOVER_DOCUMENT_REPLACED` for new events. Old audit rows keep their name, since they are history.
- **Stored values:** `AccountCodeRequest.kind` and `FarmerMessage.sender_kind` change from `"logistics"` to `"movers"`. Migration `shared/migrations/0022_mover_kinds.py` updates existing rows and can be reversed.
- `purge_rejected_account_documents --kind logistics` is still accepted (it means `movers`), so existing scheduled jobs don't break.
- CI (`.github/workflows/ci.yml`) now tests `movers` and runs `movers/test_*.js`.

**Deliberately still "logistics":**
1. The deprecated `/api/logistics/` alias: the URL entry, `DeprecatedLogisticsApiMiddleware` and its tests.
2. **The Django app label** (`label = "logistics"` in `movers/apps.py`). It is part of the database's identity: the migration history, content types, permissions and the `logistics_deliveryassignment` / `logistics_moverdocumentupload` table names. Changing it would mean hand-editing Django's bookkeeping tables, for no visible gain. The same applies to `"logistics.Vehicle"` in `shared/models.py`, `shared/admin.py` and one test.
3. The legacy role value `Logistics_Manager`, which is still accepted on registration (ticket 05).
4. **The R2 storage folder `logistics/`** for Mover documents. The purge of rejected applicants' documents finds files by that prefix, so renaming it would leave existing documents unpurged.
5. The redirect from the old portal address and the legacy purge `--kind`.
6. Past migrations, the changelogs, the historical schema SQL files, and the *data* of the demo rows.

**Tests:** `movers/test_api_alias.py` (was `test_movers_alias.py`) gains a test for the old portal address redirect. One registration test now expects the kept R2 folder. **Result:** 384 Python tests and 4 JS tests pass.

---

## Ticket 08: Drivers and Carriers

**Behaviour:**
- **Drivers** are records a Mover Manager keeps for their own Mover: full name, phone number (PH mobiles stored as `+639…`), licence number (stored upper-case) and an optional licence expiry. **Drivers are not Accounts and cannot sign in.**
- New Mover API endpoints:
  - `GET /api/movers/drivers/` and `POST /api/movers/drivers/`
  - `GET /api/movers/drivers/<id>/`, `PATCH /api/movers/drivers/<id>/` and `DELETE /api/movers/drivers/<id>/`
  - Another Mover's Driver gives **404**.
  - Removing is a soft delete, refused with **409 "Driver has an active trip."** while the Driver is on a Planned or In-transit Trip.
  - A licence number is unique among one Mover's current Drivers. Two different Movers may each list the same person.
- **Starting a Trip now requires `driver_id`**, alongside `vehicle_id`. Both must belong to the caller's Mover, otherwise 404. That Driver + Vehicle pair is the Trip's **Carrier**.
- **No double-booking:** a Driver, and a Vehicle, can be on only one Planned or In-transit Trip at a time ("Driver has an active trip." / "Vehicle has an active trip.", 409).
  - The Driver and Vehicle rows are locked during Trip creation.
  - The database also has a partial unique index (`uq_driver_one_trip_in_progress`), so even a code bug can't double-book a Driver.
- Trip responses now carry `driver_id` (the **Driver record**, or `null` for Trips made before this change), `driver_name` and `planned_by` (the Mover Manager's user id).
- **Mover web portal:**
  - New **Drivers** tab (list, add, remove).
  - The "Plan a trip" form has a **Driver** select.
  - Trip cards show the Driver.

**⚠ Breaking for API clients:**
- `POST /api/movers/trips/` without `driver_id` now gets 400. The web portal is updated. If a Mover mobile app exists, it needs the same change.
- `driver_id` in Trip responses used to be the manager's user id. That value is now in `planned_by`.

**Migration:** `movers/migrations/0009_drivers_and_carriers.py`.
- Creates the `DRIVERS` table.
- **Renames** `DELIVERY_TRIPS.driver_id` (the signed-in manager) to `planned_by_id`, so existing Trips keep that link.
- Adds the new nullable `driver_id` → `DRIVERS`, plus the unique index.
- Existing Trips keep working, with no Driver recorded.

**Files:** `movers/models.py` (`Driver`, `TRIP_IN_PROGRESS`, `DeliveryTrip.planned_by` / `driver`), `movers/operations.py` (`DriverSerializer`, `DriversView`, `DriverDetailView`, Trip creation), `movers/api_urls.py`, `movers/templates/movers/dashboard.html`, `movers/static/movers/dashboard.js`.

**Tests:**
- New `movers/test_drivers.py` (7): add, edit and remove; another Mover gets 404; validation; a Trip needs the caller's own Driver and Vehicle; double-booking of a Driver or Vehicle, and they are free again after completion; the database refuses a double-booked Driver; Trips made before Drivers still list.
- `movers/test_web.py`: the portal has the Driver form and select.
- The trip tests in `businesses/test_workflows.py`, `shared/test_notifications.py` and `farmers/test_marketplace.py` now pass a Driver.

**Result:** 392 Python tests and 4 JS tests pass.

---

## Ticket 18: Payout number

**Behaviour:**
- Farmers and Mover Managers have **one GCash Payout number**:
  - `GET /api/farmers/payout-number/` and `PUT /api/farmers/payout-number/`
  - `GET /api/movers/payout-number/` and `PUT /api/movers/payout-number/`
  - Body: `{"gcash_number": "0917 123 4567"}`. It must be a PH mobile number and is stored as `+639…`.
- **Setting it the first time takes effect at once** (200, `"outcome": "set"`).
- **Changing it creates a request for Staff** (202, `"outcome": "requested"`). Payouts keep going to the **current** number until Staff approve.
  - The response shows `gcash_number` (the current number) and `pending_change` (the requested number and when it was asked).
  - Asking for another new number replaces the waiting request.
  - Asking for the current number withdraws the waiting request (`"outcome": "unchanged"`).
- **Buyers have no Payout number.** No route exists under `/api/businesses/`.
- **Staff dashboard page "Payout Numbers"** (`/dashboard/payout-numbers/`):
  - Lists the changes waiting for review and the last 50 decisions.
  - Staff can **approve**, or **reject with a reason**.
  - It needs the new permission `api.review_payout_number_changes` (superusers have it).
  - The page tells Staff to check the change with the Account holder first, for example by calling the phone number on the Account.
- **Every approval and rejection is audited** (`PAYOUT_NUMBER_APPROVED` / `PAYOUT_NUMBER_REJECTED`, with old and new number and reason).
- **The Account is notified** in the app and by email on every request (`payout_number.requested`), approval (`payout_number.approved`) and rejection (`payout_number.rejected`). Numbers are shown masked (`•••• 4567`).
- **Portals:** the Profile page of both the Farmer web dashboard and the Mover web portal has a "Payout number" panel. Clicking a payout notification opens Profile.

**Migration:** `shared/migrations/0023_payout_numbers.py` creates the `PAYOUT_ACCOUNTS` and `PAYOUT_NUMBER_CHANGES` tables. The database allows only one pending change per Account.

**Files:**
- New: `shared/payout_numbers.py`, `dashboard/payout_numbers.py`, `dashboard/templates/dashboard/payout_numbers.html`, `shared/templates/shared/payout_number.html`, `shared/static/shared/payout_number.js`.
- Changed: `shared/models.py`, `shared/notifications.py`, `farmers/api_urls.py`, `movers/api_urls.py`, `dashboard/urls.py`, `dashboard/permissions.py`, `dashboard/templates/dashboard/base.html`, and both portal dashboard templates.

**Tests:**
- New `shared/test_payout_numbers.py` (7): number validation; the first number is set at once; a change waits, can be replaced or withdrawn; Staff approve with an audit row and notification, and can't review twice; rejecting needs a reason and keeps the old number; Mover Managers have one, Buyers get 404, a Farmer token gets 401 on the Mover route; Staff without the permission are kept out.
- Portal page tests check that the panel is present.

**Result:** 400 Python tests pass.

---

## Docs update and fixes found while writing the docs

A documentation pass brought these files in line with tickets 01–07, 09–13 and 15: `API_GUIDE.md` (the `/api/movers/` API with the alias note, the full "Orders (v3)" section, the new Farmer v3 endpoints and fields), `docs/ARCHITECTURE.md`, `docs/CHANGELOG.md` (a new 2026-12-15 entry), `CODEBASE_GUIDE.md`, `docs/WALKTHROUGH.md`, `dashboard/ADMIN_GUIDE.md` (a Rate Card section) and `README.md` (new env vars and cron). Tickets 08 onwards are documented in a later pass.

Writing the docs turned up four problems in my earlier code. All are fixed:

1. **`propose()` (v3 Orders) was not one transaction.** The `@transaction.atomic` decorator was on the wrong function. A failure part-way could leave a half-written Order, and two retries with the same key at the same moment could create an orphan Order and then a 500.
   - **Fix:** `propose` is now atomic and locks the Buyer's row first, as v2 does.
2. **Retries after a Listing closed got 400** instead of the original Order. The Listing was checked before the idempotency key.
   - **Fix:** `propose` now takes `listing_id` and answers a known key first.
   - Regression test added to `test_retry_returns_same_order…`.
3. **The Mover upload-token signing prefix** was renamed by the ticket 06 rename. Upload tokens issued just before a deploy would have been rejected.
   - **Fix:** restored to `logistics_registration:`, with a comment. This is another deliberate "logistics" leftover.
4. **The oversize Delivery message** said "over 5000.00 kg".
   - **Fix:** it now says "Orders over 5,000 kg cannot be delivered; choose Buyer Pickup instead." The test checks the exact text.

**For your information (not changed):** under the existing dashboard rule, a Staff member with **no groups** can open every dashboard page. That includes the new Rate Card and Payout Numbers pages, not only superusers. It is how the dashboard already worked, so I left it alone.

---

## Ticket 17: Payments in the Xendit sandbox

**Behaviour:**
- **`POST /api/businesses/v3/orders/<id>/pay/`**: the Buyer starts **one GCash Payment** for their own **Accepted** v3 Order. The amount is the full total: produce at the Agreed Price plus the Delivery Fee.
  - **201** with `payment_id`, `status: "pending"`, `amount`, `currency`, `method: "gcash"` and **`checkout_url`**, the gateway page to send the Buyer to.
  - Asking again while that Payment is still pending returns **the same Payment** (200). No second charge is made.
  - **409** if the Order isn't Accepted, is already Paid, or its 24 hours to pay have passed (even if the lapse job hasn't run yet).
  - 404 for another Buyer's Order.
  - **503** if payments aren't configured, or a live key is set while live mode is off.
  - **502** if the gateway fails. The Payment is marked failed, and the Buyer can simply try again.
- The gateway sends the Buyer back to the Buyer web dashboard with `?payment=success|failed&order=<id>`. Set `PAYMENT_RETURN_URL` to change this, for example for a mobile deep link.
- **Gateway confirmations** arrive at **`POST /api/payments/xendit/webhook/`**:
  - **Only requests carrying our Xendit verification token** (`x-callback-token`, compared in constant time) are believed. Anything else gets **401**.
  - Each confirmation is stored once, keyed by Xendit's `webhook-id`, so a **repeat changes nothing** ("duplicate"). A second, different "succeeded" event is also a no-op ("already").
  - The confirmed amount and currency must match the Payment, otherwise it is ignored and logged ("mismatch").
  - **Succeeded → the Order becomes Paid, exactly once**, recorded in the Order's history by "system". The Farmer and the Buyer are notified (`order.paid`).
  - **Failed → the Payment is failed and the Order stays Accepted**, so the Buyer can pay again, or the Order lapses after 24 hours.
  - **Money that arrives after the Order lapsed or was withdrawn** keeps the Order as it was and marks the Payment **`needs_refund`**, for Staff to refund (ticket 24).
- **Lapsing never touches a Paid Order** (it only lapses Accepted ones), and **a Payment for a Lapsed Order is refused**.
- The Buyer's v3 Order data (list and detail) now includes `payment`: the current Payment, or null.

**The payment layer (ADR 0002):**
- New Django app **`payments/`**. The rest of the code only uses `payments.gateway.get_gateway()` and `payments.service`.
- **Only `payments/xendit.py` knows Xendit**. Changing gateway later means replacing that one module.
- Xendit is used through its **e-wallet charge API** (`POST /ewallets/charges`, `channel_code: PH_GCASH`, `ONE_TIME_PAYMENT`, Basic auth with the secret key, our reference as `Idempotency-key`). It uses Python's built-in HTTP client, so there is no new dependency.
- The webhook format follows Xendit's documented `ewallet.capture` event.
- ⚠ **Check the field names in the Xendit sandbox before go-live**: Xendit has several API versions, and I could not call it from here.

**Settings (all from env):**
- `XENDIT_SECRET_KEY`: use a **test key** (`xnd_development_…`).
- `XENDIT_CALLBACK_TOKEN`: the "Verification token" from Xendit Dashboard → Settings → Webhooks.
- `XENDIT_API_URL` (default `https://api.xendit.co`), `PAYMENTS_GATEWAY` (default `xendit`) and `PAYMENT_RETURN_URL`.
- **`PAYMENTS_LIVE_MODE`** is off by default. With it off, **any non-test (live) key is refused**, so real money can't move until ticket 16 (legal opinion) is resolved and someone sets it on purpose.
- In the Xendit dashboard, set the e-wallet webhook URL to `https://<your host>/api/payments/xendit/webhook/`.

**Migration:** `payments/migrations/0001_payments.py` creates `PAYMENTS` (at most one pending or succeeded Payment per Order, enforced by the database) and `PAYMENT_GATEWAY_EVENTS` (each confirmation stored once).

**Design notes:**
- The gateway is called **outside** any database transaction, so no row stays locked while we wait on the network.
- The webhook locks the Order and then the Payment, in the same order as starting a Payment, to avoid deadlocks.
- The Order's new Paid status goes through `businesses/order_flow.mark_paid`, like every other status change.

**Not done here:**
- There is **no Buyer web UI for v3 Orders yet**. The v3 flow is API-only, like tickets 09–15.
- Staff don't yet see `needs_refund` Payments on the dashboard. That comes with ticket 24 (refunds).

**Files:**
- New: `payments/` (`apps.py`, `models.py`, `gateway.py`, `xendit.py`, `service.py`, `views.py`, `urls.py`, `tests.py`).
- Changed: `businesses/order_flow.py` (`check_payable`, `mark_paid`, `payment_due_by`), `businesses/orders_v3.py` (`buyer_order_data`), `businesses/api_urls.py`, `fth_backend/settings.py`, `fth_backend/urls.py`, `shared/notifications.py` (`order.paid`), `.github/workflows/ci.yml` (adds the `payments` tests).

**Tests:**
- `payments/tests.py` (15): configuration and live-mode guard; the Xendit request format, error mapping, token check and event parsing; one Payment for the full total and no double charge; only the Buyer's own Accepted Order within 24 hours; 503 when unconfigured; Paid exactly once with notifications, and lapsing leaves it alone; a bad token or amount is rejected; failure leaves the Order Accepted, it can retry and then lapse; money after a lapse is flagged for refund; a gateway error gives 502 and can be retried.
- None of them call Xendit.

**Result:** 415 Python tests pass.

---

## Ticket 19: Farmer Payouts

**Behaviour:**
- **When a Payment clears**, Farm to Home sends the **Farmer's Payout** (quantity × Agreed Price, not the Delivery Fee) to the Farmer's **current approved Payout number**, through the payment layer. This happens **once per Order**: there is one Payout per Order and kind, enforced by the database.
- **Preorders:** the Payout is created as **"waiting for the harvest"**. It is sent when the Farmer reports the Crop as **Ready for Delivery** (or Delivered) on the listing calendar, not before.
- **No Payout number:** the Payout is held as **"No Payout number"**.
  - The Farmer is notified once, in the app and by email (`payout.needs_number`).
  - Staff see the Payout on the dashboard.
  - It is sent automatically as soon as the Farmer adds a number.
- **Every attempt has its own reference** (`fth-payout-<id>-<attempt>`), which is also the gateway's idempotency key. Resending an interrupted attempt can't pay twice.
- **Gateway confirmations for Payouts** arrive at the same webhook (`payout.*` events), with the same token check and duplicate protection.
  - Succeeded → "Paid out", and the recipient is notified (`payout.sent`, showing the masked number).
  - Failed → "Failed".
- **Staff dashboard page "Payouts"** (`/dashboard/payouts/`, new permission `payments.manage_payouts`) has these sections:
  - **Needs attention:** failed Payouts, with the reason and a **Retry** button (audited as `PAYOUT_RETRIED`; makes a new attempt with a new reference), and Payouts with no number.
  - **Payments to refund:** money that arrived after an Order lapsed (from ticket 17).
  - Preorders waiting for the harvest.
  - Payouts being sent.
  - The 50 most recent Payouts paid out.
- **`process_order_deadlines`** (the 15-minute cron) now also sweeps Payouts:
  - releases waiting Preorders whose Crop is ready, and Payouts whose recipient now has a number;
  - sends anything pending;
  - **resends attempts stuck in "sending" for 10+ minutes** with the same reference;
  - leaves Payouts pending while payments are switched off.
- The gateway is called only **after** the database work commits.
- Both portals open Profile when a `payout.*` notification is clicked.

**Gateway:** `XenditGateway.send_gcash_payout` uses Xendit's **Payouts API v2** (`POST /v2/payouts`, `channel_code: PH_GCASH`, `account_number` / `account_holder_name`, `Idempotency-key`). ⚠ Xendit also has a newer v3 Payouts API with different fields. **Check this call in the sandbox.**

**Migration:** `payments/migrations/0002_payouts.py` creates the `PAYOUTS` table.

**Files:**
- New: `payments/payouts.py`, `dashboard/payouts.py`, `dashboard/templates/dashboard/payouts.html`, `payments/test_payouts.py`.
- Changed: `payments/models.py`, `payments/gateway.py`, `payments/xendit.py`, `payments/service.py` (schedules the Payout when an Order becomes Paid), `payments/views.py`, `farmers/crop_stages.py` (`crop_is_ready`), `farmers/marketplace.py` (a reported stage releases Preorder Payouts), `shared/payout_numbers.py` (the first number releases held Payouts), `shared/notifications.py`, `businesses/management/commands/process_order_deadlines.py`, the dashboard nav, and both portal templates.

**Tests:** `payments/test_payouts.py` (5):
- a Paid Order pays the Farmer once, with the right amount and number, and confirmations are idempotent;
- with no number the Payout is held, the Farmer is notified, Staff see it, and adding a number sends it;
- a Preorder waits through "harvesting" and is sent at "ready_for_delivery";
- a failed Payout shows to Staff, the retry is audited and uses a new reference, and a later gateway failure returns it to Staff;
- an interrupted attempt is resent with the same reference, and an unconfigured gateway leaves it pending.

**Result:** 420 Python tests pass.

**Not done here:** deductions for amounts a Farmer owes (ticket 24).

---

## Ticket 20: Open Deliveries

**Behaviour:**
- **`GET /api/movers/open-deliveries/`** lists **Open Deliveries**: Paid v3 Orders whose fulfilment is "a Mover delivers" and that no Mover has chosen. Buyer Pickup and Farmer-delivered Orders never appear.
  - Each shows the Pickup Date, crop, weight, distance and Delivery Fee.
  - It shows only the **area** (barangay, city, province) of the pickup and drop-off. The street address is hidden until a Mover chooses the Delivery.
- **`POST /api/movers/open-deliveries/<order_id>/choose/`** gives the Delivery to this Mover.
  - The Order row is locked, and a **partial unique constraint** (`uq_one_active_delivery_per_order`, one unreleased Delivery per Order) backs this up in the database. Only one Mover can win.
  - The loser gets **409** "Another Mover has already chosen this Delivery." Anything that isn't open gets **404**.
  - The Buyer and the Farmer are notified (`delivery.claimed`) with the Mover's name.
- **`GET /api/movers/v3/deliveries/`** lists the Mover's chosen Deliveries, with full pickup and drop-off addresses, status, Trip, and Buyer and Farmer ids for messaging.
- **v1/v2 untouched:** the v1/v2 delivery-company choice and `/api/movers/deliveries/` are unchanged. v3 proposals have no company field, so Buyers don't pick a Mover for v3 Orders.

**Data:** a new `DELIVERIES` table (`movers.Delivery`): order, mover, claimed_by, claimed_at, released_at (for ticket 23), and trip.

**Migration:** `movers/migrations/0010_open_deliveries.py`.

**Files:**
- New: `movers/open_deliveries.py`, `movers/test_open_deliveries.py`.
- Changed: `movers/models.py`, `movers/api_urls.py`, `shared/notifications.py` (`DELIVERY_CLAIMED`).

**Tests:** `movers/test_open_deliveries.py` (5):
- only Paid, Mover-carried Orders are open, and only the area is shown;
- one Mover wins and the Delivery leaves both lists;
- the Buyer and Farmer are told who carries the Order;
- unpaid, Buyer Pickup and unknown Orders can't be chosen, and Buyers can't use Mover routes;
- the database refuses a second active claim.

---

## Ticket 21: Trips for v3 Deliveries, Picked Up, and Arrived with a photo

**Behaviour:**
- **`POST /api/movers/v3/trips/`** with `driver_id`, `vehicle_id`, `order_ids` (in drop-off order) and an optional `eta`. It puts chosen Deliveries on one Trip with one Carrier.
  - It accepts only the Mover's own chosen Deliveries that are **Paid** and not on a Trip yet (otherwise 400).
  - The Deliveries can come from different Farms and go to different Buyers.
  - Total weight must fit the Vehicle's **weight cap** (otherwise 400).
  - The Carrier is locked the same way as v1 Trips: a Driver or Vehicle already on a Trip in progress gets 409.
- **Each Delivery moves on its own:**
  - `POST /api/movers/v3/deliveries/<order_id>/picked-up/`: Paid → **Picked Up**. The Delivery must be on a Trip first (otherwise 409).
  - `POST .../photo-slot/` (`content_type`, `size`) returns a presigned upload for the photo.
  - `POST .../arrived/` with `{"photo": "<upload_token>"}`: Picked Up → **Arrived**. **A photo is required.** The token must have been issued for this Order and this user, and must be an image.
  - The photo is checked and moved to private storage at `deliveries/<order_id>/<uuid>.<ext>`.
  - `GET .../photo/` returns a short-lived view link.
  - The Buyer is notified on Picked Up (`order.picked_up`) and on Arrived (`order.arrived`, "confirm or report a problem within 24 hours").
- **The Trip follows its Deliveries.** It is **In transit** from the first pickup and **Completed** once every Delivery on it has arrived. Completing it frees the Driver and Vehicle.
  - The v1 "Start trip" / "Complete trip" PATCH can't touch v3 Trips; they return 404 there because that endpoint only finds Trips through v1 assignments.
  - `trip_data` now includes **`flow`: "v1" or "v3"**.
- **Farmer-delivered Orders:** the Farmer marks their own Orders the same way:
  - `POST /api/farmers/v3/orders/<id>/picked-up/`, `.../photo-slot/`, `.../arrived/`;
  - `GET .../photo/` (any of their Orders);
  - Orders a Mover carries return 404 to the Farmer.
- **Buyer:** `GET /api/businesses/v3/orders/<id>/arrival-photo/` returns a view link. The Order detail now shows `picked_up_at`, `arrived_at` and `has_arrival_photo`; the storage key itself is never exposed.
- **Mover portal:**
  - New view **Open deliveries**: area-only cards with a **Choose this delivery** button.
  - New view **My deliveries**:
    - a "Put deliveries on a trip" form (Driver, Vehicle, ETA, tick Paid deliveries);
    - **Picked up**, **Arrived (take photo)** and **View photo** buttons;
    - Message buyer / farmer.
  - The Trips view shows v3 Trips without the hand Start/Complete buttons.
  - The v1 Deliveries view is unchanged.

**⚠ Gap:** Orders carry no volume, so v3 Trips check the **weight cap only**, not the volume cap the ticket mentions. Adding volume would mean asking Farmers or Buyers for it, which changes scope.

**Data:** `OrderTerms` has new fields `picked_up_at`, `arrived_at` and `arrival_photo_key`.

**Migration:** `businesses/migrations/0014_delivery_progress.py`.

**Files:**
- New: `movers/trips_v3.py`, `businesses/arrival_photos.py`, `movers/test_trips_v3.py`.
- Changed:
  - `businesses/order_flow.py` (`mark_picked_up`, `mark_arrived`; new fields in `terms_data`);
  - `businesses/models.py`, `businesses/orders_v3.py`, `businesses/api_urls.py`;
  - `farmers/orders_v3.py`, `farmers/api_urls.py`;
  - `movers/api_urls.py`, `movers/operations.py` (`flow`);
  - `movers/templates/movers/dashboard.html`, `movers/static/movers/dashboard.js`;
  - `movers/test_web.py`.

**Tests:** `movers/test_trips_v3.py` (7, photo storage faked):
- Deliveries from several Orders share a Trip;
- weight cap, ownership, Paid-only, already-on-a-Trip and busy-Carrier checks;
- Picked Up → Arrived per Order, with the Trip advancing and finally freeing the Carrier, and the notifications;
- the Buyer, Farmer and Mover can view the photo, and a rival Mover can't;
- rival Movers and photos uploaded for another Order are refused;
- the Farmer carries Farmer-delivered Orders;
- the Farmer can't mark Mover-carried Orders.

`movers/test_web.py` adds 1 test: the portal has the new views.

**Result:** 433 Python tests and 4 JS tests pass.

---

## Ticket 22: Completion and Delivery Fee Payouts

**Behaviour:**
- **The Buyer settles an Arrived Order within 24 hours of arrival.** The Order detail shows `confirm_by` while the clock runs.
  - `POST /api/businesses/v3/orders/<id>/confirm/`: Arrived → **Completed**.
  - `POST /api/businesses/v3/orders/<id>/report-problem/` with `{"note": "..."}` (required, up to 1000 characters). The Order **stays Arrived** but stops completing by itself. The Farmer and the Mover are notified (`order.problem`).
  - A report after 24 hours, a second report, or confirming after a report: **409**.
- **Silence completes it.** `process_order_deadlines` completes Arrived Orders 24 hours old that have no report. These are recorded with role "system" and handled one Order at a time with SKIP LOCKED, like the lapse sweep.
- **On Completed:**
  - Buyer, Farmer and Mover are notified (`order.completed`).
  - The **Delivery Fee Payout** (`Payout.kind = delivery_fee`, one per Order, enforced by the database) goes to whoever carried the Order: the Mover company's account, or the Farmer for Farmer-delivered Orders. It goes to their Payout number through the same Payout pipeline as ticket 19.
  - A zero fee (Buyer Pickup) pays nothing.
- **Buyer Pickup:** the Farmer calls `POST /api/farmers/v3/orders/<id>/picked-up/` when the Buyer collects. The Order goes Paid → Picked Up → **Completed** in one step. Buyer Pickups have no Arrived step.
- **New Staff dashboard page "Marketplace Orders"** (`/dashboard/marketplace-orders/`, new permission `businesses.manage_orders`). Under **Reported problems** it lists:
  - Buyer, Farmer, carrier, times, the Buyer's note and the arrival photo link;
  - a **Complete order** button: audited as `ORDER_COMPLETED_BY_STAFF`; pays the carrier.
  - Cancelling is in ticket 24, on the same page.
- **`terms_data`** adds `confirm_by`, `problem_reported_at`, `problem_note` and `completed_at`.

**Decision:** Staff are dashboard accounts, not marketplace users. Status changes made by Staff are recorded with role "staff" and no user; the audit log records who.

**Migration:** `businesses/migrations/0015_order_completion.py`, which adds the fields and the `manage_orders` permission.

**Files:**
- New: `businesses/completion.py`, `dashboard/marketplace_orders.py`, `dashboard/templates/dashboard/marketplace_orders.html`, `businesses/test_completion.py`.
- Changed:
  - `businesses/models.py`, `businesses/order_flow.py` (`CONFIRM_WINDOW`, new fields), `businesses/orders_v3.py`, `businesses/api_urls.py`;
  - `farmers/orders_v3.py` (Buyer Pickup completion);
  - `payments/payouts.py` (`schedule_delivery_fee_payout`);
  - `businesses/management/commands/process_order_deadlines.py`;
  - `shared/notifications.py`;
  - the dashboard nav, permissions and URLs.
- `movers/test_trips_v3.py`: its setup moved into `TripsV3TestBase` for reuse.

**Tests:** `businesses/test_completion.py` (7):
- the Buyer confirms and the Mover gets the Delivery Fee once;
- only the Buyer of an Arrived Order can confirm;
- unreported arrivals complete after 24 hours, and a second run changes nothing;
- a reported problem waits for Staff, who complete it from the dashboard (audited);
- problems must be reported within 24 hours, with a note;
- the Farmer who delivers earns the Delivery Fee;
- Buyer Pickup completes on Picked Up with no Delivery Fee Payout.

---

## Ticket 23: Releases, Strikes and unclaimed Deliveries

**Behaviour:**
- **`POST /api/movers/v3/deliveries/<order_id>/release/`**: a Mover gives back a Delivery they chose. It must still be Paid, not picked up (otherwise 409); another Mover's Delivery returns 404.
  - It becomes an **Open Delivery again** for every Mover.
  - It leaves its Trip; a Planned Trip left empty is removed, which frees the Carrier.
  - The Buyer and Farmer are notified (`delivery.released`).
  - **Released before** the start of the day 24 hours ahead of the Pickup Date (local time): no Strike.
  - **Released later:** a **Strike** (`late_release`). The response says `"strike": true/false`.
- **No-shows:** on Marketplace Orders, Staff enter the Order # under **Record a no-show**. This records a `no_show` Strike (with the Staff member) and reopens the Delivery. It is audited as `MOVER_NO_SHOW_STRIKE`.
- **Strikes on the dashboard:** a per-Mover count with the latest date, and the 50 most recent Strikes with reason and who recorded them.
- **Unclaimed for 48 hours:** an Open Delivery counts as open from payment, or from the last release.
  - After 48 hours it is listed on Marketplace Orders.
  - `process_order_deadlines` emails Staff once per Order, and again only if it is released and goes unclaimed for another 48 hours.
  - The email goes to the addresses in the new **`STAFF_ALERT_EMAILS`** setting (environment variable, comma-separated). If it is empty, there is no email, only the dashboard.
- **On the Pickup Date**, `process_order_deadlines` sends the Buyer of a still-unclaimed Delivery a notification (`delivery.unclaimed`), once per Order. The Buyer then answers `POST /api/businesses/v3/orders/<id>/unclaimed-choice/` with `{"choice": "refund" | "buyer_pickup"}`:
  - **`buyer_pickup`:** the Order becomes a Buyer Pickup, the Delivery Fee is set to 0 and refunded, and the Farmer is told to mark it Picked Up when the Buyer comes. That completes it (ticket 22).
  - **`refund`:** the Order is **Cancelled** (role "buyer") with a full refund, using ticket 24's rules for "the Farmer can't supply". The Farmer's Payout, already sent at Payment, becomes an amount owed.
  - It is refused (409) if no offer was made, or if a Mover has chosen the Delivery since.
- **Mover portal:** "My deliveries" has a **Give back** button. It warns when a Strike will be recorded and reports one if recorded.

**⚠ Decision to check:** when the Buyer takes the full refund because no Mover came, the Farmer's already-sent produce Payout is recorded as **owed** (the Farmer still has the produce). The alternative is for Farm to Home to absorb it, which is a business decision.

**Data:** a new `STRIKES` table (`movers.Strike`). `OrderTerms` has new fields `unclaimed_alerted_at` and `unclaimed_offered_at`.

**Migrations:** `movers/migrations/0011_strikes.py`, `businesses/migrations/0016_unclaimed_deliveries.py`.

**Files:**
- New: `movers/releases.py`, `movers/trip_progress.py` (`advance_trip` moved here from `trips_v3.py`, plus `leave_trip`), `movers/test_releases.py`.
- Changed:
  - `movers/models.py`, `movers/trips_v3.py` (`DeliveryReleaseView`), `movers/api_urls.py`;
  - `businesses/models.py`, `businesses/orders_v3.py`, `businesses/api_urls.py`;
  - `fth_backend/settings.py` (`STAFF_ALERT_EMAILS`);
  - `process_order_deadlines`;
  - `shared/notifications.py`;
  - the Mover portal JS.

**Tests:** `movers/test_releases.py` (8):
- an early release reopens without a Strike, frees the Carrier, notifies, and lets another Mover choose;
- a late release records a Strike;
- only your own unpicked Deliveries can be released;
- Staff record a no-show (audited, shown on the dashboard);
- Staff are alerted once after 48 hours, and choosing or releasing resets the clock;
- the Buyer switches to Buyer Pickup with the fee refunded, then the Farmer completes it;
- the Buyer takes a full refund;
- the choice needs an offer and no Mover, and a valid choice.

---

## Ticket 24: Staff cancellations and refunds

**Behaviour:**
- **Cancel an Order** on Marketplace Orders: enter the Order #, choose **who asked**, give a reason, then confirm. Allowed for Paid, Picked Up or Arrived Orders, including ones with a reported problem. The rules:
  - **"The Farmer can't supply":** the Buyer gets a **full refund**.
    - A Farmer Payout already sent (or being sent) becomes an **amount owed** by the Farmer.
    - A Payout not yet sent (waiting, no number, pending, failed) is **cancelled** (new Payout status `cancelled`).
  - **"The Buyer changed their mind":** only the **Delivery Fee** is refunded, and only while the Order is still Paid (nobody has picked it up). The Farmer keeps their Payout.
  - In both cases:
    - stock held for the Order goes back to the Crop if cancelled before pickup;
    - a Mover's Delivery is released and leaves its Trip;
    - the Buyer, Farmer and any Mover are notified (`order.cancelled`, saying what will be refunded);
    - it is audited as `ORDER_CANCELLED_BY_STAFF` (who asked, refund amount, reason).
- **Refunds go through the payment layer.**
  - A new `REFUNDS` table (`payments.Refund`): pending → sending → sent → succeeded / failed.
  - Each attempt has a reference `fth-refund-<id>-<attempt>`, which is also the idempotency key.
  - The gateway is called after commit.
  - A refund can never exceed what is left of the Payment.
  - Refund confirmations arrive at the same Xendit webhook (`ewallet.refund` / `ewr_` ids), with the token check and duplicate protection. Succeeded → the Buyer is notified (`refund.sent`, also by email).
  - On the dashboard:
    - **Failed** refunds show with the error and a **Retry** button (audited as `REFUND_RETRIED`, new reference);
    - **Payments that arrived too late** (`needs_refund`, from ticket 17) have a **Refund in full** button;
    - the 50 most recent refunds are listed.
  - The Payouts page now points there.
- **Amounts owed (`OWED_AMOUNTS`) come out of the Farmer's next Payouts.**
  - Before a Payout's first attempt, outstanding amounts (oldest first) are deducted. `Payout.deducted` records how much, and the gateway description says so.
  - A Payout fully used up by debt is marked Paid out without calling the gateway.
  - The dashboard lists outstanding amounts and their total.
- **Edge case:** if a Farmer Payout that was in flight when its Order was cancelled then **fails**, it is marked cancelled and taken off what the Farmer owes. They never received it.
- **`process_order_deadlines`** also sends pending refunds and resends interrupted ones.

**Gateway:** `XenditGateway.refund_gcash_charge` calls `POST /ewallets/charges/{charge_id}/refunds` with `amount` and `reason: REQUESTED_BY_CUSTOMER`, plus an Idempotency-key. Xendit documents this endpoint for e-wallet refunds ([help article](https://help.xendit.co/hc/en-us/articles/17202890695449-How-to-refund-void-an-eWallet-transaction-using-API), [docs](https://docs.xendit.co/ewallet/payment-flows/void-and-refund)). ⚠ **Check these in the sandbox:**
- the exact body and response fields;
- the refund webhook's event name and fields;
- whether GCash allows partial refunds (the Delivery-Fee-only refund is partial; Xendit says partial support depends on the e-wallet partner);
- same-day "void" rules.

**Migration:** `payments/migrations/0003_refunds_and_owed.py`.

**Files:**
- New: `businesses/cancellation.py`, `payments/refunds.py`, `businesses/test_cancellation.py`.
- Changed:
  - `payments/models.py`, `payments/gateway.py`, `payments/xendit.py`, `payments/views.py`;
  - `payments/payouts.py` (deductions, in-flight cancellations);
  - `dashboard/marketplace_orders.py` and its template, `dashboard/templates/dashboard/payouts.html`;
  - `process_order_deadlines`;
  - `shared/notifications.py`.

**Tests:** `businesses/test_cancellation.py` (8):
- the Farmer can't supply: full refund, amount owed, stock back, Delivery released and Trip removed, everyone notified, audited, and the refund webhook applied once;
- the Buyer changed their mind: fee refunded before pickup, nothing after, and no stock back after pickup;
- an unsent Farmer Payout is cancelled instead of owed;
- owed amounts come out of the next Payouts, with a Payout fully swallowed and then a partial one;
- a Payout failing after cancellation is not owed;
- failed refunds are retried by Staff;
- late Payments are refunded from the dashboard;
- what can and can't be cancelled (problem Orders yes; Completed, unpaid, unknown or reason-less no).

**Result (after tickets 22-24):** 456 Python tests and 4 JS tests pass; ruff check and format are clean; `manage.py check` and `makemigrations --check` report nothing.

---

## Fixes after the docs review (tickets 17-24)

The docs agent read the new code and reported five possible bugs. Four were real and are fixed; one is a project-wide setting left for you to decide.

1. **A refund confirmation could be lost.** Refund webhooks are matched by Xendit's refund id, which we save only when the refund call returns. A webhook arriving first was stored as "seen", so Xendit's retry was dropped as a duplicate, and the refund stayed "sent" for good.
2. **More generally, every webhook event was remembered before it was applied.** If applying it failed, the retry was thrown away.
   - **Fix for 1 and 2:**
     - The new `payments/events.py` (`first_time`) stores the event **inside the same transaction that applies it**, and only after finding the Payment, Payout or refund it is about.
     - An event about something unknown is **not remembered** and gets **409** (`"outcome": "unknown"`), so Xendit retries it.
     - Used for charges (`payments/service.py`), Payouts (`payments/payouts.py`) and refunds (`payments/refunds.py`); the webhook view is `payments/views.py`.
3. **Picked Up / Arrived vs. a Staff no-show at the same moment.** The Mover's ownership of the Delivery was checked before the Order lock, so the Order could become Picked Up with no active Delivery. That would mean no Delivery Fee Payout, and a 500 if the Trip had been removed.
   - **Fix** (`movers/trips_v3.py`): `mark_picked_up` / `mark_arrived` now filter, under the Order lock, on "this Mover still holds the Delivery". The Trip id is read after the lock.
4. **`ORDERS.total_payment` was not lowered** when an unclaimed Delivery switched to Buyer Pickup.
   - **Fix:** `movers/releases.py`.
5. **Not changed (your call):** `TIME_ZONE` is `"UTC"` in `fth_backend/settings.py`. All Pickup Date rules (the late-release Strike cut-off, the Pickup Date offer, `localdate()` checks elsewhere) therefore start each day at **08:00 Philippine time**. Switching to `Asia/Manila` is a one-line change but affects every date in the app, so I left it. It is listed under Known gaps in ARCHITECTURE.md.

**Tests added:**
- a refund confirmation that beats our save is answered 409, and its retry (same event id) is applied;
- `ORDERS.total_payment` after switching to Buyer Pickup.

**Docs:** ARCHITECTURE (webhook section; removed the fixed gap), API_GUIDE (webhook repeats and the 409 outcome), CHANGELOG.

**Result:** 457 Python tests and 4 JS tests pass; ruff is clean.

---

## Web screens for Buyers, Farmers, Movers and Staff (after the tickets)

You asked for the UI for every role. Before this, the v3 flow was API-only for Buyers and Farmers, and Staff could act on an Order only by typing its number. This needed three small, read-only backend additions, listed first. No migrations.

### Backend additions (to feed the screens)
- **`GET /api/farmers/payouts/` and `GET /api/movers/payouts/`** (`payments/my_payouts.py`) return:
  - the caller's own Payouts (newest 200);
  - `paid_out_total` and `upcoming_total`;
  - for Farmers, amounts owed (`owed`, `owed_total`).
- **`GET /api/movers/strikes/`** (`movers/strikes.py`): the Mover's own Strikes. It doesn't say which Staff member recorded a no-show.
- **v3 Order data gains `mover`** (`{"name", "user_id"}` while a Mover holds the Delivery, else `null`), so Buyers and Farmers can message the Mover (`businesses/order_flow.py`, `mover_data`).
- **The Buyer's Order data gains `unclaimed_choice_open`** (`businesses/orders_v3.py`), so the portal knows when to offer "refund or collect it yourself".

### Shared Order card (`shared/static/shared/orders_v3.js`, `orders_v3.css`)
- **Card contents:**
  - a status pill and status steps (a Buyer Pickup skips Arrived);
  - quantity and price facts (Delivery Fee with distance and the OpenStreetMap credit);
  - a "what happens next" line, which shows the deadlines;
  - any reported problem;
  - a History list.
- **`buyerActions` / `farmerActions`** decide which buttons appear. The server still checks every action.
  - Pay only shows within 24 hours of acceptance.
  - Confirm and Report only show before `confirm_by`.
- **Tests:** `shared/test_orders_v3.js` (6 node tests), added to CI (`.github/workflows/ci.yml` now also runs `shared/test_*.js`).

### Buyer portal (`businesses/templates/businesses/dashboard.html`, `businesses/static/businesses/dashboard.js`, rewritten)
- **Marketplace** uses `v3/listings/`, with "Preorder" and "Farmer delivers" badges, and stock or Preorder room plus the harvest window.
  - **Order / Preorder** opens "Propose an order". It asks for the quantity, your price per kg (prefilled with the Listing price) and delivery or Buyer Pickup.
  - A **live quote** (`quote/`) shows produce, Delivery Fee, distance and total, or the exact Delivery Fee error.
  - Like the old reservation flow, the idempotency key is saved before sending. If the outcome is unknown, **Retry pending proposal** resends the same proposal, so it can't be placed twice.
- **Orders** has filters (In progress / Completed / Ended / All) and shows each Order as a card. The actions are:
  - **Pay with GCash**, which goes to Xendit's checkout page; "Continue to GCash" if a payment is pending;
  - **Withdraw**;
  - **Arrival photo**;
  - **Confirm it arrived well**;
  - **Report a problem** (a note);
  - **Choose refund or pickup** (the unclaimed-Delivery choice);
  - **Message farmer** and **Message Mover**.
- **Back from GCash** (`?payment=success|failed&order=N`): a message is shown, the address is cleaned and Orders opens.
- **Earlier reservations** (v1/v2) are listed under Orders, with cancel and messaging as before.
- **Decision for you:** the web portal no longer *places* v1/v2 reservations. The spec keeps those endpoints for the mobile apps, but the web marketplace now uses the new flow only.

### Farmer portal (`farmers/templates/farmers/dashboard.html`, `farmers/static/farmers/dashboard_web.js`, new `farmers/static/farmers/orders_web.js`)
- **New Orders view** (sidebar and mobile bar). It has filters: **Needs you** (the default), In progress, Completed, Ended, All. The actions are:
  - **Accept**: asks for a Pickup Date. A Preorder's date is limited to the harvest window from the calendar.
  - **Decline**: an optional reason, which the Buyer sees.
  - **Picked up: I'm setting off**: for Orders the Farmer delivers.
  - **Buyer collected it**: for Buyer Pickups; this completes the Order.
  - **Arrived (take photo)**: uploads the photo, then marks the Order arrived.
  - **Arrival photo**, **Message buyer** and **Message Mover**.
- **Home:** the placeholder Earnings, Active sales and "Weekly earnings" are now real:
  - Earnings is the amount paid out.
  - Active sales says how many Orders need you.
  - A **Payouts** panel shows Paid out and On the way, any amount owed, and the latest 20 Payouts.
- **Crop cards** now say who delivers their Orders, with an **"I'll deliver myself" / "Let Movers deliver"** toggle (`farmer_delivers` on the Listing). Before this, only the API could set it.
- **Notifications:** Order, delivery and refund notifications now open Orders.

### Mover portal (`movers/templates/movers/dashboard.html`, `movers/static/movers/dashboard.js`)
- **Profile** shows **Payouts** (Paid out, On the way, the latest 20) and **Strikes** (count and list), next to the Payout number.
- **Open deliveries** is now the default view; it used to be the v1 Deliveries view.
- **Notifications:**
  - v3 Order and delivery notifications open **My deliveries**.
  - v1 `delivery.assigned` and `order.placed` still open Deliveries.
  - To route these, `shared/static/shared/notifications.js` now lets a route name a full kind before its prefix.

### Staff dashboard (`dashboard/marketplace_order_views.py`, `dashboard/templates/dashboard/marketplace_order_list.html`, `marketplace_order_detail.html`, `dashboard/urls.py`)
- **All Marketplace Orders** (`/dashboard/marketplace-orders/all/`): every v3 Order, 50 a page.
  - Search by Order # or part of the Buyer's or Farmer's username.
  - Filter by status (or In progress / Ended), by who carries it, or to Orders with a reported problem.
- **One Order** (`/dashboard/marketplace-orders/<id>/`) shows:
  - the terms;
  - the full history (with the Staff or user who made each change);
  - Mover claims and releases, with their Trip;
  - Strikes;
  - Payments, Payouts, Refunds and the amount owed;
  - the arrival photo.
- **Actions on the Order page:** only the ones open for its status appear: Complete order, Record Mover no-show, Cancel order, Retry refund. They reuse the Marketplace Orders handler and return to the Order page.
- **Marketplace Orders page:** a link to the list at the top, and Order numbers in the problems table now link to the Order page.
- **Access:** the same permission, `businesses.manage_orders`.

### Tests added
- `payments/test_my_payouts.py`:
  - a Farmer's Payouts, totals and amount owed;
  - another role's token is refused;
  - `mover` appears once a Mover chooses the Order;
  - Strikes are the Mover's own only.
- `movers/test_releases.py`: `unclaimed_choice_open` turns on with the offer and off once a Mover chooses.
- `dashboard/test_marketplace_order_pages.py`:
  - the portal pages carry the new screens;
  - the list's search and filters work;
  - the Order page shows everything and offers the right actions;
  - cancelling from it returns to it;
  - Staff without the permission are refused.
- `movers/test_web.py`: the Mover page has the Payouts and Strikes panels.

### Not checked
I couldn't open a browser in this session. The screens are covered by page tests, the shared Order rules by node tests and the scripts by a syntax check, but nobody has clicked through them yet. When you run the server, please check:
- proposing with a live quote, which needs `OPENROUTESERVICE_API_KEY` for delivered Orders; Buyer Pickup quotes work without it;
- the GCash round trip, which needs Xendit sandbox keys;
- taking an arrival photo, which needs R2.

**Docs:** API_GUIDE (new endpoints, the `mover` and `unclaimed_choice_open` fields, the portal and dashboard page rows), ARCHITECTURE (§5 routing, §10 Order data, §12 notification routing, §13 pages, §14 portals, §20 removed the "no v3 screens" gap), CHANGELOG, ADMIN_GUIDE ("Finding an Order").

**Result:** 466 Python tests and 17 JS tests pass (the 17 include ones that were not counted before); ruff check and format are clean; `makemigrations --check` reports no changes.

---

## Test review and user-flow diagrams

### User flows
`docs/user-flows/` has 11 Mermaid files, each one diagram you can paste on its own. All were checked with the Mermaid 11 parser.
- `00-overview`
- `01-accounts-and-access`
- `02-farmer-farms-crops-listings`
- `03-buyer-marketplace-and-orders`
- `04-farmer-orders`
- `05-mover-deliveries-and-trips`
- `06-payments-payouts-refunds`
- `07-staff-dashboard`
- `08-messages-and-notifications`
- `09-legacy-v1-v2-reservations`
- `10-scheduled-jobs`

`README.md` in that folder lists them.

### Test review
Four parallel read-only reviews checked every test file against the spec, tickets, glossary, ADRs and docs; I checked each suggestion before acting.

**Does the suite match what the app should do?** Yes. No test asserts behaviour the redesign dropped. The v1/v2 order tests, the `/api/logistics/` alias tests and the legacy plain-text code tests stay, because the spec keeps those on purpose.

**Removed 21 tests** that duplicated a fuller test, or only checked a constant, Django/DRF's own messages, or that a file exists. The per-file list is in docs/CHANGELOG.md.

**Dead code removed:** `FarmerDashboardRegistrationSerializer` and `FarmerDashboardUpdateSerializer` (`farmers/serializers.py`), which only their tests used.

**Rewritten:** the audit-logs legacy URL test. It ran logged out, so it never reached the redirect it named.

**Added:** `shared/tests.py` `StaticReferenceTests`: every `{% static %}` file referenced by a template must exist. It replaces three file-exists tests and covers every page.

**Suggested removals I kept:**
- `dashboard/test_simulator.py` "unavailable when disabled": the only test that goes through the real on/off switch.
- `dashboard/test_region3.py` legacy-address test: it runs without a database.
- `farmers/tests.py` identity-document types: it guards which documents Staff can request.
- `businesses/tests.py` route test: there is no alias test for Buyer routes.

**Result:** 446 Python tests (was 466) and 17 JS tests pass; ruff is clean.

**Gaps found: rules in the tickets that had no test.** You approved six; they are added below under "Gap tests added". Still without a test (not written; your call):
- A failed Delivery Fee Payout to a Mover.
- A v3 Trip refusing a Delivery another Mover chose; giving back one Delivery from a Trip that has others keeps the Trip.
- Staff manually verifying a Farmer marks all phones and emails verified (ticket 02).
- Buyer V2 registration end to end.
- The lapse job run twice at the same moment (ticket 10).
- Dashboard: a vehicle status change being audited, the audit snapshot before deleting a Farmer, `/dashboard/logistics/` giving 404.

### Gap tests added
Six tests for rules that had none. All pass on the existing code; no app code changed.

| Rule | Test |
|---|---|
| A Buyer can't withdraw a Paid Order (409, Order stays Paid, stock still held, no Refund) | `businesses/test_cancellation.py` `test_a_paid_order_cannot_be_withdrawn` |
| Staff in a group without `manage_orders` can't cancel, record a no-show or refund, from the list page or the Order page | `dashboard/test_marketplace_order_pages.py` `test_the_pages_need_the_manage_orders_permission` (extended) |
| Another Buyer or Farmer gets 404 on an Order's detail | `businesses/test_orders_v3.py` `test_nobody_else_can_open_an_order` |
| Another Farmer declining gives 404; declining an Accepted Order gives 409 and changes nothing | `businesses/test_orders_v3.py` `test_declining_someone_elses_or_an_accepted_order_is_refused` |
| A Mover with no Payout number: the Delivery Fee Payout waits as `no_number`, and is sent once they add a number | `businesses/test_completion.py` `test_a_mover_without_a_payout_number_is_paid_once_they_add_one` |
| A Farmer's recovery code: refused until mailed, wrong code refused, the right one signs in (tokens open `me/`), works once, request ends Completed | `shared/test_account_rules.py` `test_a_farmers_recovery_code_restores_access` |

**Result:** 451 Python tests and 17 JS tests pass; ruff is clean.

## Ticket 27: Money stays Decimal and rounds half-up

**Behaviour:**
- **Payout lists** (`GET /api/farmers/payouts/`, `/api/movers/payouts/`): `amount`, `deducted`, `settled`, `remaining` and the three totals are Decimals rounded half-up to 0.01, like the v3 Order's money fields. Before, they were floats. DRF's JSON encoder writes Decimals as numbers, so the JSON is unchanged.
- **Amounts sent to Xendit** (charges, Payouts, refunds): `exact_amount()` takes the stored Decimal and refuses a float (`TypeError`). `json_body()` writes it into the request as an exact JSON number (`629.00`) without converting it to float.
- **Rate Card** values round half-up to 0.01 (`49.125` → `49.13`; it was half-even, giving `49.12`).
- **A Rate Card save** is one transaction that first reads the bands with `select_for_update()`. Two Staff saving at once take turns, and each audit entry's "before" values are the ones the save actually replaced. The page render no longer passes its unlocked bands to the save.

**Migrations:** none.

**Files:** `payments/my_payouts.py`, `payments/xendit.py`, `dashboard/rate_card.py`; API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md.

**Tests:**
- `payments/test_my_payouts.py` `test_the_farmer_sees_their_payout_and_what_they_owe`: now checks every amount and total is a Decimal equal to the stored value.
- `payments/tests.py` `XenditClientTests`: the charge body carries `"amount": 629.00` exactly; `test_payouts_and_refunds_send_the_exact_stored_amount`; `test_an_amount_given_as_a_float_is_refused`.
- `businesses/test_orders_v3.py` `RateCardDashboardTests`: `test_values_round_half_up_to_the_centavo` (49.125 → 49.13, 7.005 → 7.01); `test_a_save_locks_the_bands_and_audits_what_it_replaced` (the bands are read `FOR UPDATE` inside the save, and the audit "before" shows a change another Staff made after the page was opened).

**Result:** 455 Python tests pass; ruff, `check` and `makemigrations --check` are clean.

## Ticket 26: Preorders take their stock at harvest

**Behaviour:**
- **Entering or editing a Crop's stock takes its accepted Preorders first.** The Farmer's `PATCH /api/farmers/listings/{id}/` with `available_stock_kg` now goes through `enter_stock()`:
  - it locks the Crop's accepted Preorders not yet fully taken (oldest acceptance first), then the Crop;
  - it sets the entered stock and, if it is above zero, takes each Preorder's remaining quantity from it;
  - the response shows what is left for ordinary Orders. 100 kg expected, 80 kg preordered, 100 kg entered: **20 kg left**, so ordinary Orders can no longer buy 100 kg.
- **Taken exactly once.** What each Preorder took is kept in `ORDER_TERMS.preorder_taken_kg`; a database check keeps it between 0 and the quantity.
  - Editing the stock again only sets what is left; nothing is taken twice.
  - Two edits at once: the second waits on the Preorder locks and then finds nothing left to take.
- **A short harvest** (smaller than the accepted Preorders):
  - stock goes to **zero**, never below; Preorders are filled oldest first, and the one that runs out keeps a partial take;
  - the Farmer gets `preorder.short` (body lists each short Order and by how many kg) and `STAFF_ALERT_EMAILS` get an email, to settle the shortfall by hand;
  - a later stock entry finishes the short Preorders before anything is left for ordinary Orders.
- **A Preorder proposed before the harvest and accepted after it** takes its stock at acceptance, like an ordinary Order (409 if there is not enough).
- **Returning stock:** a Preorder withdrawn, lapsed or cancelled before pickup returns exactly what it took (`release_stock()`), so a short Preorder returns only its partial take. A Preorder declined while Proposed never took anything.
- Entering 0, or editing other fields, takes nothing and alerts nobody.
- v1/v2 endpoints are unchanged.

**Not covered:** after a short or exactly-matching harvest leaves stock at 0, the Listing counts as a Preorder Listing again (no stock, expected quantity, harvest window), with whatever room is left under the 80% cap. Any Preorder accepted then takes its stock at the next stock entry.

**Migration:** `businesses/migrations/0017_preorder_taken_kg.py` (column with default 0, plus check `order_terms_preorder_taken_within_quantity`).

**Files:**
- New: `businesses/test_preorder_stock.py`.
- Changed: `businesses/order_flow.py` (`enter_stock`, `waiting_preorders`, `alert_preorder_shortfall`, `is_harvested`; `hold_stock`, `release_stock` and `accept` handle Preorders), `businesses/models.py`, `farmers/marketplace.py` (`FarmerListingDetailView.patch`), `shared/notifications.py` (`PREORDER_SHORT`).
- Docs: `docs/ARCHITECTURE.md` (§10 Preorders, §12 notification kinds, §17 checks, §20 "Not built"), `docs/CHANGELOG.md`, `API_GUIDE.md`, `farmers/MOBILE_API_CHANGELOG.md`.

**Tests:** `PreorderStockTests` (11): the 100/80/100 case can't oversell; editing again takes nothing twice; editing other fields takes nothing; withdrawn and Staff-cancelled Preorders return their stock; a declined Preorder takes nothing; a short harvest goes to zero and alerts the Farmer and Staff; a short Preorder returns only its partial take; more stock later finishes the shortfall once; accepting after the harvest takes stock, or is refused if too little. `ConcurrentStockEntryTests` (1): two stock entries committed from two connections at once take each Preorder once (it fails if the Preorder lock is removed). It is a `TransactionTestCase` that deletes only its own rows, so the prepared test database keeps its seeded rows.

## Ticket 29: Arrival photos aren't left behind when Arrived fails

**Behaviour:**
- **Arrived** (`POST /api/movers/v3/deliveries/<id>/arrived/`, `/api/farmers/v3/orders/<id>/arrived/`) now goes through `businesses.arrival_photos.arrive_with_photo(user, order_id, token, mark_arrived)`. It checks the token and the upload, copies the photo to `deliveries/<order_id>/<uuid>.<ext>`, then calls the carrier's Arrived step with the new key (Mover: `mark_arrived` and `advance_trip` in one transaction; Farmer: `mark_arrived`).
- If that step fails for any reason (for example a `409` because another request marked the Order first), the copy is deleted and the error is raised again, so the response is unchanged. The pending upload is kept, so the same token can be sent again while valid.
- On success the Order points at the copy and only the pending upload is deleted. Before, the pending upload was deleted right after the copy, before the Order was updated.
- `store_photo()` is removed; nothing else used it.

**Migrations:** none.

**Files:** `businesses/arrival_photos.py`, `movers/trips_v3.py`, `farmers/orders_v3.py`; API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md.

**Tests** (`movers/test_trips_v3.py`; `FakeStorage` now records deletions and can run a hook after a copy):
- `test_a_failed_arrived_deletes_the_copied_photo` and `test_a_failed_farmer_arrived_deletes_the_copied_photo`: another request marks the Order Arrived while the photo is copied; the response is 409, the copy is deleted, the pending upload is not, and the Order has no photo key.
- `test_a_successful_arrived_keeps_the_photo` and `test_a_successful_farmer_arrived_keeps_the_photo`: the Order points at the one copy, which is not deleted; only the pending upload is.

---

## Ticket 32: Code uses the glossary's words for Carrier and choosing

**Behaviour:** none changed. This is a rename, so the code, API and stored data use the words in GLOSSARY.md.
- **Carrier** only means a Driver with a Vehicle (`lock_carrier`, `CarrierBusy`, as before). The party paid the Delivery Fee (the Mover, or the Farmer) is **whoever carried the Order**. No new glossary term was needed: the Payout entry already uses that wording.
  - `carrier_of(terms)` is now `who_carried(terms)`. `schedule_delivery_fee_payout(terms, carried_by)`. The Staff page context key `carrier` is now `carried_by`.
  - Page text says "whoever carried it" instead of "the carrier": Staff Marketplace Orders and the Order page, the Buyer's Confirm prompt and Report dialog.
- **Choosing** an Open Delivery:
  - `claim()` is now `choose()`, `ClaimDeliveryView` is now `ChooseDeliveryView`, and `active_claims()` is now `active_deliveries()`.
  - The `chosen_by(mover)` query helper is now `deliveries_chosen_by(mover)`, so its name doesn't clash with the field.
  - `Delivery.claimed_by` / `claimed_at` (reverse `claimed_deliveries`) are now `chosen_by` / `chosen_at` (`chosen_deliveries`).
  - API: the Mover's chosen Delivery object has `chosen_at` instead of `claimed_at`.
  - Notification `delivery.claimed` is now `delivery.chosen` (`Kind.DELIVERY_CHOSEN`).
- **Unchosen** (no Mover chose it):
  - `OrderTerms.unclaimed_alerted_at` / `unclaimed_offered_at` are now `unchosen_*`.
  - `delivery.unclaimed` is now `delivery.unchosen`, and `Requester.UNCLAIMED` is now `UNCHOSEN`. That value is never stored: the cancellation is recorded with role `buyer`, and no audit row is written for it.
  - The Buyer API endpoint `POST v3/orders/<id>/unclaimed-choice/` is now `unchosen-choice/` (URL name `v3_order_unchosen_choice`), and the field `unclaimed_choice_open` is now `unchosen_choice_open`.
  - The helpers are now `alert_unchosen`, `offer_unchosen_choice`, `choose_after_unchosen`, `long_unchosen`, `is_chosen` and `UNCHOSEN_ALERT`.
  - Portal JS action `unchosen`; dialog ids `unchosen-dialog` / `unchosen-form`. The Staff heading is now "Open Deliveries no Mover has chosen for 48 hours", and the Staff alert email subject reads the same.
- Other uses of "carrier" are gone: test Movers named "Carrier" are now "Haulers", and the throttle notes say "mobile networks".
- Kept on purpose: the words `claim` / `unclaimed` in the old migrations (`logistics.0010`, `businesses.0016`), and "claim" in its unrelated senses (JWT claims, upload-token claims). ADR 0004 and earlier CHANGELOG entries are history, so they keep their wording.

**Migrations:**
- `movers/migrations/0012_delivery_chosen_by.py` (label `logistics`): RenameField ×2 and AlterField for the related name. The data is kept.
- `businesses/migrations/0018_unchosen_deliveries.py`: RenameField ×2. The data is kept.
- `shared/migrations/0024_delivery_chosen_kinds.py` (label `api`): RunPython rewrites stored `NOTIFICATIONS.kind` from `delivery.claimed` to `delivery.chosen` and from `delivery.unclaimed` to `delivery.unchosen`. Reversible.

**Files:**
- Code: `businesses/{completion,cancellation,models,orders_v3,api_urls,order_flow,arrival_photos}.py`, `process_order_deadlines`, `businesses/static/businesses/dashboard.js`, `businesses/templates/businesses/dashboard.html`; `movers/{models,open_deliveries,releases,trips_v3,api_urls}.py`; `payments/payouts.py`; `shared/{notifications,throttles}.py`, `shared/static/shared/orders_v3.js`; `dashboard/{marketplace_orders,marketplace_order_views}.py` and their templates.
- Docs: `API_GUIDE.md`, `docs/ARCHITECTURE.md` (new naming note in §11, migration table), `docs/CHANGELOG.md`, `farmers/MOBILE_API_CHANGELOG.md`, `dashboard/ADMIN_GUIDE.md`, `CODEBASE_GUIDE.md`, `docs/WALKTHROUGH.md`, `README.md`, `docs/user-flows/*.mmd`.

**Tests:**
- Updated to the new names: `movers/test_open_deliveries.py` (the choose response has `chosen_at` and no `claimed_at`; notification `delivery.chosen`), `movers/test_releases.py` (`unchosen-choice/`, `unchosen_choice_open`, `delivery.unchosen`), `shared/test_orders_v3.js`, `dashboard/test_marketplace_order_pages.py`, and the Mover fixtures in `businesses/test_workflows.py`, `shared/test_data_quality.py` and `shared/test_notifications.py`.
- New: `shared/test_notifications.py` `test_stored_delivery_kinds_take_the_glossary_words`. Notifications stored under the old kinds are rewritten, others are left alone, and the reversal restores them.

---

## Ticket 28: Throttles and explicit authentication on the new endpoints

**Behaviour:**
- **The Xendit webhook is throttled** per IP with its own scope, `payment_webhook_ip`: 600/minute by default, set with `THROTTLE_PAYMENT_WEBHOOK_IP`.
  - Xendit sends every callback and retry from a few addresses, so the rate sits well above that volume. A `429` is retried by Xendit like any non-2xx answer.
  - Requests with a wrong token count towards the limit, so guessing the token is slow. They are still answered `401`.
- **Arrival photos are throttled.** `photo-slot/` and `arrived/` for Movers (`/api/movers/v3/deliveries/<id>/…`) and Farmers (`/api/farmers/v3/orders/<id>/…`) share one counter per Account: `arrival_photo`, 120/hour, set with `THROTTLE_ARRIVAL_PHOTO`.
- **Shared views name their own authentication.** Each role now has its own subclass, and the routes no longer pass `authentication_classes`:
  - `FarmerPayoutNumberView` and `MoverPayoutNumberView` (`payout-number/`);
  - `FarmerPayoutsView` and `MoverPayoutsView` (`payouts/`);
  - `BuyerProfileView` and `MoverProfileView` (`me/`).

  The shared bases set `authentication_classes = []`, so a bare mount refuses every request.
  - The Farmer profile (`farmers.views.farmer_profile`) already declared its classes.
  - Still on the route-supplied pattern, outside this ticket: `LogoutView` and the conversation and notification views.

**Migrations:** none.

**Files:**
- `shared/throttles.py`: new `UserThrottle`, `ArrivalPhotoThrottle` and `PaymentWebhookIPThrottle`.
- `fth_backend/settings.py`: the two new rates.
- Views and routes:
  - `payments/views.py`: the webhook throttle.
  - `farmers/orders_v3.py` and `movers/trips_v3.py`: the arrival-photo throttle.
  - `shared/payout_numbers.py`, `payments/my_payouts.py` and `shared/account_api.py`: the role subclasses.
  - `farmers/api_urls.py`, `movers/api_urls.py` and `businesses/api_urls.py`: mount the role subclasses.
- Docs: `API_GUIDE.md`, `docs/ARCHITECTURE.md` (§6 and §18), `docs/CHANGELOG.md` and `farmers/MOBILE_API_CHANGELOG.md`.

**Tests:** `shared/test_throttles.py` (3 new):
- the webhook gives `429` past its rate, and a wrong token is `401` until then;
- for both Movers and Farmers, `photo-slot/` and `arrived/` share one per-Account counter and give `429` past it, and another Account is not limited;
- each role view, mounted with no route arguments, lets in its own role's token (200) and refuses another role's token or none (401).

**Result (merged with ticket 27):** 458 Python tests pass; ruff check and format are clean; `manage.py check` and `makemigrations --check` report nothing.

---

## Ticket 31: Trips keep their history

**Behaviour:**
- **A Planned v3 Trip left empty is removed, not deleted.** When its last Delivery leaves (a Mover release or a Staff cancellation), `advance_trip` sets `DELIVERY_TRIPS.deleted_at` and keeps the row, so the Driver, Vehicle and planner stay on record.
- **A removed Trip is out of the Mover's list** (`GET /api/movers/trips/` filters `deleted_at IS NULL`) and **frees its Carrier**: every "active trip" check (planning a Trip, editing or deleting a Vehicle, deleting a Driver) uses `DeliveryTrip.objects.in_progress()`, which is Planned or In transit and not removed.
- **Amounts owed are not changed here.** Ticket 25 drops them and ticket 47 deletes them, so the ticket's second part is left to ticket 47.
- `TripManifest` rows are still deleted when a Delivery leaves a Trip that goes on, so a live Trip's `order_ids` doesn't list Orders no longer on it.

**Migrations:** `logistics.0013_trip_soft_delete`: adds `DELIVERY_TRIPS.deleted_at` (nullable) and rebuilds the partial unique index `uq_driver_one_trip_in_progress` with `deleted_at IS NULL` added to its condition.

**Files:** `movers/models.py` (`TripQuerySet.in_progress`, `DeliveryTrip.deleted_at`, constraint), `movers/trip_progress.py`, `movers/operations.py`, `movers/migrations/0013_trip_soft_delete.py`; API_GUIDE.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md.

**Tests:**
- `movers/test_releases.py` `test_releasing_early_reopens_without_a_strike`: the emptied Trip is still there with `deleted_at` set and its Driver and Vehicle, is not in `GET /api/movers/trips/`, and the same Carrier can be put on a new Trip (passing both the code check and the database index).
- `businesses/test_cancellation.py` `test_farmer_cant_supply_refunds_everything_and_the_farmer_owes`: after a Staff cancellation the emptied Trip is kept with `deleted_at` set and is not in the Mover's list.

---

## Ticket 30: OpenStreetMap credit wherever Movers see a route

**Behaviour:**
- **Open and chosen Delivery objects** (`open_delivery_data`, and so `chosen_delivery_data`): `route_attribution` is "© OpenStreetMap contributors" whenever `distance_km` is set, else `null`, the same rule as `terms_data` for the Buyer and Farmer. Covers `GET open-deliveries/`, `POST open-deliveries/<id>/choose/`, `GET v3/deliveries/` and the v3 Delivery steps.
- **Trip object** (`trip_data`): `route_attribution` is the credit on v3 Trips (priced by road distance) and `null` on v1 Trips. `flow` is now worked out once.
- **Mover portal:** Open deliveries and My deliveries show "12.4 km by road (© OpenStreetMap contributors)" (My deliveries showed no distance before); a v3 Trip shows "Road distances © OpenStreetMap contributors" under its drop-off route. The text comes from the new `ordersV3.roadDistance()` in `shared/orders_v3.js`, which the Mover dashboard now loads before `dashboard.js`.

**Migrations:** none.

**Files:** `movers/open_deliveries.py`, `movers/operations.py`, `movers/static/movers/dashboard.js`, `movers/templates/movers/dashboard.html`, `shared/static/shared/orders_v3.js`; API_GUIDE.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md.

**Tests:**
- `movers/test_open_deliveries.py` `test_open_and_chosen_deliveries_credit_openstreetmap`: the Open Delivery and the chosen Delivery carry the credit with their distance.
- `movers/test_trips_v3.py` `test_chosen_deliveries_from_different_orders_share_a_trip`: a v3 Trip carries the credit.
- `movers/test_web.py` `test_dashboard_loads_the_road_distance_credit_before_its_script`.
- `shared/test_orders_v3.js` "a road distance always credits OpenStreetMap": the text, and `null` with no distance.

---

## Ticket 33: Trips and the Vehicle's volume cap

**Behaviour:** none changed. Decided (b): Trips (v1 and v3) check the Vehicle's weight cap only, as they already did. A Vehicle's `max_volume_capacity_m3` is still required and validated on registration and `vehicles/`, but it is information only; Orders carry no volume. Ticket 21 now asks for the weight cap only.

**Migrations:** none.

**Files:** `.scratch/marketplace-redesign/issues/21-trips.md`; docs/ARCHITECTURE.md (§11 Vehicles, §20 item 13), API_GUIDE.md (registration and `vehicles/` field tables, known-behaviour list), GLOSSARY.md (Vehicle), docs/CHANGELOG.md.

**Tests:** none added; behaviour is unchanged. `movers/test_trips_v3.py` `test_trip_checks_weight_ownership_and_carrier` still covers the weight cap.

## Ticket 34: The "logistics" names that remain

**Behaviour:** none changed. Decided (a): three names keep "logistics" as deliberate exceptions to ticket 06's rename:
- the Mover app's Django label `logistics` (`MoversConfig.label`): migration history, content types, permissions and two table names depend on it;
- the role name `Logistics_Manager`: the role row is already `Mover_Manager` (`logistics.0008`), but Mover registration still accepts the old value from older apps (`LEGACY_MOVER_ROLE`) and saves `Mover_Manager`;
- the R2 folder `logistics/<uid>/documents/` for Mover documents, with the upload-token signing prefix `logistics_registration:`: existing files live there and the purge finds them by prefix.

**Migrations:** none.

**Files:** `.scratch/marketplace-redesign/issues/06-mover-in-code-and-docs.md`; docs/ARCHITECTURE.md (§4 "Deliberate logistics names", replacing the paragraph on the app label), docs/CHANGELOG.md.

**Tests:** none added; behaviour is unchanged. `movers/tests.py` (`Logistics_Manager` saved as `Mover_Manager`) and `movers/test_registration_v2.py` (documents stored under `logistics/<uid>/documents/`) already pin two of the three.

## Ticket 35: Extras no ticket asked for

**Behaviour:** none changed. Decided:
- **Kept:** the own-Payout lists (`GET /api/farmers/payouts/`, `GET /api/movers/payouts/`, `payments/my_payouts.py`) and the user-flow diagrams in `docs/user-flows/`. Both are now recorded in `spec.md` ("Built beyond the tickets (kept)") and in `docs/ARCHITECTURE.md`.
- **Not kept:** late-Payment refunds. They are left in place here; ticket 47 removes them with the rest of the refunds.

**Migrations:** none.

**Files:** `.scratch/marketplace-redesign/spec.md`; docs/ARCHITECTURE.md (related references, §10 Payouts), docs/CHANGELOG.md.

**Tests:** none added; behaviour is unchanged. `payments/test_my_payouts.py` already covers the own-Payout lists.

---

## Ticket 36: The mobile API changelog catches up

**Behaviour:** docs only; no code changed. `farmers/MOBILE_API_CHANGELOG.md` now has a dated entry, with what the mobile app must change, for each item the 2026-12-16 review found missing:
- **Phone number in use (2026-12-15, ticket 03):** V1 `register/` (and `v2/register/`) answer `400 {"phonenumber": ["This phone number is already used by another account."]}`. The same entry notes the lowercase Verification Codes from ticket 01.
- **Crop Stage (2026-12-15, ticket 07):** `crop_stage` (string or `null`, seven keys) on `listings/<id>/calendar/`, and a schedule edit no longer resets `calendar_status`.
- **`farmer_delivers` (2026-12-15, ticket 12):** boolean on the listing object, `POST listings/` and `PATCH listings/<id>/`.
- **New endpoints:** `payout-number/` (2026-12-15, ticket 18), `payouts/` (2026-12-16; Decimal amounts written as JSON numbers, per ticket 27) and the Farmer's v3 Orders (2026-12-15), with a field-by-field type table of the v3 Order object as `terms_data` builds it after ticket 32 (`mover`, `delivery.chosen`, `delivery.unchosen`), and the notification kinds a Farmer now receives.
- **`/api/movers/` (2026-12-15, ticket 04):** a Mover-app entry says to move to `/api/movers/` and repeats the `driver_id` breaking change on `POST trips/`. The older entries (password change, notifications, Mover V2 registration, pagination, messaging) now name `/api/movers/` or "Mover", so `/api/logistics/` appears only in the deprecation entry's heading and as the `logistics` migration app label.
- Tidying: the intro now covers every mobile-visible change, the undated 2026-12-17 headings (tickets 27–29, 32) have their date, and the ticket 32 entry moved up to sit with them.

**Migrations:** none.

**Files:** `farmers/MOBILE_API_CHANGELOG.md`; `docs/ARCHITECTURE.md` (what the mobile changelog holds), `docs/CHANGELOG.md`.

**Tests:** none (docs only). The full suite still passes; names and types were checked against `businesses/order_flow.py` (`terms_data`), `payments/my_payouts.py`, `payments/models.py` (`Payout.Status`), `farmers/marketplace.py`, `farmers/crop_stages.py`, `farmers/serializers.py` and `shared/payout_numbers.py`.

---

## Ticket 39: A Buyer Pickup is paid for at pickup

**Behaviour:** the first slice of paying on receipt (ADR 0005), for **Buyer Pickup** Orders only. Delivered Orders (Mover or Farmer) still pay first until ticket 40.
- **Accepting** a Buyer Pickup asks for nothing. The Buyer's `order.accepted` says they pay once they have collected it, and the 24-hour unpaid lapse skips Buyer Pickups.
- **`POST /api/farmers/v3/orders/<id>/picked-up/`** on an **Accepted** Buyer Pickup: → **Picked Up** with no Payment. It sets `picked_up_at` and the new `payment_requested_at`, and notifies the Buyer (`order.payment_requested`) of the amount: the produce total, never a Delivery Fee (`payment_total()` leaves it out for any Buyer Pickup). Marking it again: 409.
- **`POST /api/businesses/v3/orders/<id>/pay/`**: a Buyer Pickup can be paid only while Picked Up (409 before). The same one-pending-Payment rule as ticket 17.
- **The Payment clears** (webhook): `mark_paid()` makes a Picked Up Buyer Pickup **Completed** exactly once (role `system`, note `Paid: Payment fth-order-…`, `order.completed` to Buyer and Farmer), and the Farmer's Payout is scheduled once, in the same transaction. A repeat confirmation is `duplicate` / `already`. Money for a Buyer Pickup that isn't Picked Up is flagged `needs_refund`, as before.
- **Preorder Buyer Pickups** pay the Farmer at once: `schedule_farmer_payout()` holds a Preorder's Payout for Ready for Delivery only when the Order was paid first (status Paid).
- **Already-Paid Buyer Pickups** (a Delivery switched to Buyer Pickup, ticket 23) still go Paid → Picked Up → Completed in the one `picked-up/` call.
- **Portals** (`shared/orders_v3.js`): the Buyer sees **Pay** on a Picked Up Buyer Pickup until the Payment succeeds, and none on an Accepted one; the Farmer sees "Buyer collected it" on an Accepted Buyer Pickup (it counts as "needs you"). The steps leave out Paid for a Buyer Pickup unless it was paid first, and the next-step text says when to pay. The Buyer's quote says "Total to pay once you have collected it" for Buyer Pickup.

**Migrations:** `businesses/migrations/0019_payment_requested.py` adds `ORDER_TERMS.payment_requested_at` (nullable). Ticket 40 sets it at Arrived and ticket 43 can time the payment window from it.

**Files:**
- `businesses/order_flow.py`: `accept` (notification text), `check_payable`, `mark_paid`, `payment_total`, `lapse_due_orders`, `terms_data` (`payment_requested_at`), module docstring.
- `businesses/completion.py`: `complete_buyer_pickup` became `collect_buyer_pickup` (Accepted → Picked Up and request the Payment, or the old Paid path).
- `businesses/models.py`, `farmers/orders_v3.py`, `payments/payouts.py`, `shared/notifications.py` (`ORDER_PAYMENT_REQUESTED`).
- Portals: `shared/static/shared/orders_v3.js`, `businesses/static/businesses/dashboard.js`, `farmers/static/farmers/orders_web.js`.
- Docs: API_GUIDE.md, docs/ARCHITECTURE.md (gap 15 narrowed to Deliveries), docs/CHANGELOG.md, farmers/MOBILE_API_CHANGELOG.md.

**Tests:**
- New `payments/test_pay_at_pickup.py` (6): Picked Up with no Payment requests it (₱350, no fee) and notifies the Buyer, and a second mark is 409; the Buyer pays produce only, and only once Picked Up; a cleared Payment completes the Order and pays the Farmer exactly once, repeats change nothing; an Accepted Buyer Pickup doesn't lapse unpaid; Delivered Orders still pay first (₱579 with the fee, Paid on confirmation); a Preorder Buyer Pickup's Payout goes out without waiting for the Crop stage.
- `businesses/test_completion.py`: the Buyer Pickup test now covers a Paid Buyer Pickup (switched from a Delivery) completing on `picked-up/`.
- `movers/test_open_deliveries.py`: the Buyer Pickup in two tests is no longer paid first (it can't be).
- `shared/test_orders_v3.js`: new test for the Buyer Pickup buttons, steps and next steps; the completed Buyer Pickup steps no longer show Paid.

## Ticket 40: Delivered Orders are paid for on arrival

**Behaviour:** the rest of paying on receipt (ADR 0005), for Orders a Mover or the Farmer carries. Reuses ticket 39's Payment request (`payment_requested_at`, `order.payment_requested`) and completion on payment. No v3 Order is paid before pickup any more.
- **Accepting** asks for nothing; the Buyer's `order.accepted` says they pay once it has arrived. A Mover's Order is an **Open Delivery** at once: `open_deliveries()`, `choose()`, the chosen list, `v3/trips/`, Trip progress (`advance_trip`), `release/`, Staff no-shows and the unchosen alert/offer all use Accepted where they used Paid. `with_open_since` counts from acceptance.
- **Picked Up:** `mark_picked_up()` takes an Accepted Order (Paid still allowed for the dead paid-first path).
- **Arrived** (`mark_arrived()`, with the photo) sets `arrived_at` and `payment_requested_at` and sends the Buyer `order.payment_requested` for produce plus Delivery Fee (instead of `order.arrived`).
- **`pay/`:** a delivered Order only while Arrived with no reported problem (409 `"A delivered Order is paid once it has arrived."` / `"You reported a problem with this Order; Staff will settle it before you pay."`). The 24-hour-after-acceptance check is gone (`payment_due_by`, `PAYMENT_WINDOW` removed).
- **The Payment clears:** `mark_paid()` completes an Arrived delivered Order (or a Picked Up Buyer Pickup) once via `completion.complete()`, which schedules the Delivery Fee Payout to whoever carried it; `apply_charge_event` schedules the Farmer's Payout in the same transaction. `mark_paid()` no longer makes anything Paid: money for any other state is flagged `needs_refund`. A Preorder's Payout doesn't wait (status is Completed, not Paid).
- **Paying is the confirmation:** `confirm()` refuses an Order with `payment_requested_at` (409 `"Paying for this Order confirms you received it."`), `terms_data` gives it no `confirm_by`, `complete_due_arrivals()` skips it, `lapse_due_orders()` returns 0. `complete(..., paid=False)` from `staff_complete` on an unpaid Order schedules no Delivery Fee Payout (ADR 0005: Payouts only from what the Buyer paid).
- **Withdraw** releases a chosen Delivery (leaves its Trip) and tells the Mover (`order.withdrawn`), so no Delivery is left on a withdrawn Order. Ticket 42 adds the Strike rules.
- **Cancellation:** Staff can cancel Accepted Orders (stock returned); with no Payment nothing is refunded or owed, and the Buyer is told "Nothing was paid, so nothing is owed." The unchosen choice is cancel (still `"refund"`) or Buyer Pickup with no Delivery Fee; neither moves money. Ticket 45/46 rework these.
- **Portals:** `shared/orders_v3.js`: Pay and Report on an Arrived Order with `payment_requested_at` (Report only within 24 hours of arrival; neither once a problem is reported or the Payment succeeded); no Pay on Accepted; `payBy` removed; Farmer "Picked up" on an Accepted Order they deliver; steps show Paid only if the Order was paid first; new next-step texts. Mover portal acts on `accepted`. Buyer, Farmer, Mover and Staff dashboard copy updated (no "24 hours to pay", no refunds on unchosen).
- **Left for ticket 41:** the Paid status, `lapse_due_orders`, `confirm/` and `complete_due_arrivals` (now only for Orders paid first, which nothing creates), the Preorder Payout wait, `collect_buyer_pickup`'s Paid path, `order.paid`/`order.arrived`/`order.lapsed` kinds.

**Migrations:** none.

**Files:**
- `businesses/order_flow.py`: `accept` (text), `withdraw`, `check_payable`, `mark_paid`, `mark_picked_up`, `mark_arrived`, `lapse_due_orders`, `terms_data` (`confirm_by`), module docstring.
- `businesses/completion.py`: `complete(paid=...)`, `confirm`, `staff_complete`, `complete_due_arrivals`, docstring.
- `businesses/cancellation.py` (`CANCELLABLE`, stock, messages), `businesses/orders_v3.py` (`unchosen_choice_open`).
- `movers/open_deliveries.py`, `movers/trips_v3.py`, `movers/trip_progress.py`, `movers/releases.py`, `movers/models.py` (docstring).
- `dashboard/marketplace_order_views.py` (`can_no_show`), dashboard templates, `businesses/management/commands/process_order_deadlines.py`, `payments/payouts.py` (docstring).
- Portals: `shared/static/shared/orders_v3.js`, `businesses/static/businesses/dashboard.js`, `farmers/static/farmers/orders_web.js`, `movers/static/movers/dashboard.js`, and the Buyer, Farmer and Mover dashboard templates.
- Docs: API_GUIDE.md, docs/ARCHITECTURE.md (gap 15 now lists what is dead but not deleted), docs/CHANGELOG.md, farmers/MOBILE_API_CHANGELOG.md.

**Tests:**
- New `payments/test_pay_on_arrival.py` (8): an Accepted Order is an Open Delivery a Mover chooses with no Payment; chosen, Picked Up and Arrived with no Payment, Arrived requests ₱579 (produce + fee) and notifies the Buyer; the Buyer can pay only once Arrived; a cleared Payment completes once and sends the Farmer's ₱350 and the Mover's ₱229 once each, repeats change nothing; the Farmer who delivers earns the Delivery Fee; a delivered Preorder's Payout doesn't wait for the Crop stage; nothing lapses, auto-completes or confirms before the Buyer pays; withdrawing frees a chosen Delivery and its Trip.
- `OrderFlowTestBase.pay_first()` forges the old pay-first state (Paid, cleared Payment, Farmer Payout) for the tests of refunds, amounts owed and the Preorder wait that tickets 41/45-47 remove.
- Reworked for the new flow: `movers/test_trips_v3.py` (`accepted_order`, `order.payment_requested`), `movers/test_open_deliveries.py`, `movers/test_releases.py` (unchosen: cancel or pickup, no refund), `businesses/test_completion.py` (Payment completes; no auto-completion; Staff completion pays no one), `businesses/test_cancellation.py` (new test: cancelling an Accepted Delivery moves no money; refund tests use `paid_first_order`), `businesses/test_orders_v3.py` (nothing lapses), `businesses/test_preorder_stock.py`, `payments/tests.py` (Arrived Orders), `payments/test_payouts.py` (Buyer Pickups paid at pickup), `payments/test_my_payouts.py`, `dashboard/test_marketplace_order_pages.py`; `payments/test_pay_at_pickup.py` drops "Delivered Orders still pay first".
- `shared/test_orders_v3.js`: new test for Pay/Report on Arrived, no Pay on Accepted, steps without Paid and the next steps; the Farmer's and unchosen tests use Accepted.

## Ticket 41: Remove paying first from v3

**Behaviour:** the cleanup after tickets 39-40 (ADR 0005). Nothing pays before receipt, so what only served that flow is gone. v1/v2 untouched.
- **No Paid status.** `OrderTerms.Status` is Proposed, Accepted, Picked Up, Arrived, Completed, Declined, Withdrawn, Lapsed, Cancelled (Unpaid comes in ticket 43); the `order_terms_status_valid` constraint matches. `COMMITTED_STATUSES`, `CANCELLABLE`, `mark_picked_up` (Accepted only), `check_payable` and the dashboard "In progress" filter drop Paid. `collect_buyer_pickup` lost its Paid → Picked Up → Completed path. `mark_paid` always completes or raises, so a second Payment on a Completed Order is flagged `needs_refund`; `apply_charge_event` schedules the Farmer's Payout unconditionally after it.
- **No confirm step, no automatic completion, no unpaid lapse.** `POST /api/businesses/v3/orders/<id>/confirm/` (view, URL, `completion.confirm`) removed: 404. `confirm_by` removed from `terms_data`. `lapse_due_orders` and `complete_due_arrivals` deleted, and `process_order_deadlines` no longer runs or prints them. `CONFIRM_WINDOW` → `REPORT_WINDOW` (24 hours to report a problem). `staff_complete` always passes `paid=False` (the Buyer reported a problem instead of paying).
- **No Preorder Payout wait.** `schedule_farmer_payout` always creates a pending Payout; `Payout.Status.WAITING`, `release_ready_preorders`, `crop_is_ready`/`READY_STAGES`, the release on a Crop Stage change (`farmers/marketplace.py`), the "Waiting for the harvest" dashboard table and `waiting` in `upcoming_total` are gone. `process_payouts`' `released` counts only newly numbered recipients.
- `Kind.ORDER_PAID` and `Kind.ORDER_ARRIVED` removed; `ORDER_LAPSED` kept for ticket 45.
- **Portals:** `shared/orders_v3.js` has no confirm action, no Paid step (the label stays for old histories), no `paid` in `ACTIVE` or the actions; Buyer dashboard drops the Confirm button; Farmer "Buyer collected it" always says the Buyer is then asked to pay. Staff dashboard: "Complete order (unpaid: no Payouts)" and its message, unchosen-Deliveries copy (counted from acceptance, cancel or collect, no money moves).
- **Kept (tickets 45-47):** refunds, amounts owed and `pay_first()`. `pay_first()` now leaves the Order **Accepted** with a cleared Payment and the Farmer's Payout; `refund_amount` refunds the Delivery Fee for a Buyer who changed their mind while the Order is Accepted (was Paid). Withdraw is unchanged (ticket 42 owns it).

**Migrations:** `businesses/migrations/0021_remove_paid_status.py` (any Paid Order → Accepted, keeping its Payment and history; status choices on `ORDER_TERMS` and `ORDER_STATUS_CHANGES`; constraint re-created without `paid`). `payments/migrations/0004_remove_waiting_payouts.py` (waiting Payouts → pending; status choices).

**Files:**
- `businesses/models.py`, `businesses/order_flow.py`, `businesses/completion.py`, `businesses/cancellation.py`, `businesses/orders_v3.py`, `businesses/api_urls.py`, `businesses/management/commands/process_order_deadlines.py`.
- `payments/payouts.py`, `payments/models.py`, `payments/service.py`, `payments/my_payouts.py`, `farmers/marketplace.py`, `farmers/crop_stages.py`, `shared/notifications.py`.
- `dashboard/payouts.py`, `dashboard/marketplace_orders.py`, `dashboard/marketplace_order_views.py`, templates `payouts.html`, `marketplace_orders.html`, `marketplace_order_detail.html`.
- Portals: `shared/static/shared/orders_v3.js`, `businesses/static/businesses/dashboard.js`, `farmers/static/farmers/orders_web.js`.
- Docs: API_GUIDE.md, docs/ARCHITECTURE.md (gap 15 narrowed to refunds and tickets 42-47), docs/CHANGELOG.md, docs/WALKTHROUGH.md, dashboard/ADMIN_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/user-flows (00, 02-07, 10 redrawn for pay on receipt; not run through a Mermaid parser).

**Tests:**
- `businesses/test_orders_v3.py`: new `test_order_statuses_are_the_glossarys` (labels, and the database refuses `paid`); the no-lapse test checks the command output has no unpaid step; `pay_first()` reworked.
- `businesses/test_completion.py`: new `test_paying_is_the_only_confirmation_there_is_no_confirm_step` (404) and `test_only_the_buyer_of_an_arrived_order_can_report_a_problem`; a second Payment can't complete an Order again; `confirm_by` absent; the deadlines command leaves a reported problem Arrived; the Paid Buyer Pickup test deleted.
- `payments/test_pay_on_arrival.py` and `payments/test_pay_at_pickup.py`: run the deadlines command instead of the deleted functions; `confirm/` is 404; a Buyer Pickup has no Arrived step (moved from the deleted completion test).
- Deleted: `payments/test_payouts.py` "a Preorder paid first waits for Ready for Delivery", `businesses/test_cancellation.py` "a paid Order cannot be withdrawn" (no Paid state).
- `shared/test_orders_v3.js`: no confirm step (even with a stale `confirm_by`), no Paid step even with `paid` in the history, `paid` not active; Farmer `paid` case removed.

## Ticket 42: Buyer Strikes, starting with withdrawals

**Behaviour:**
- **Buyer Strikes:** a new `BUYER_STRIKES` table (`businesses.BuyerStrike`): Buyer (`api.User`), Order, reason, note, `recorded_by` (Staff, empty when automatic), `created_at`. Kept apart from Mover `STRIKES` (`movers.Strike`) so neither has a nullable owner.
  - **For tickets 43, 45 and 46:** add a member to `BuyerStrike.Reason` (a choices-only migration) and call `businesses.strikes.strike_buyer(terms, reason, note="", staff_user=None)` inside the transaction holding the Order's lock. A unique constraint on (Order, reason) plus `get_or_create` records at most one Strike per Order and reason, so a command run twice gives one Strike (ticket 43's criterion). Pass `staff_user` for ticket 46's Staff choice.
  - Ticket 48 can count a Buyer's Strikes with `user.buyer_strikes.count()`.
- **Withdrawing** (`POST /api/businesses/v3/orders/<id>/withdraw/`): Proposed or Accepted only; Picked Up or later is 409 `"Only a Proposed or Accepted Order can be withdrawn."` (was "Only an unpaid Order…"). Free while Proposed, and once Accepted until 24 hours before the start of the Pickup Date; later it records a `late_withdrawal` Strike. The response adds `"strike": true/false`. Stock, the chosen Delivery and the Farmer's and Mover's `order.withdrawn` work as ticket 40 left them.
- **One cut-off for both:** `businesses/strikes.py` has `pickup_starts`, `strike_free_until` and `is_late` (24 hours before midnight of the Pickup Date, `TIME_ZONE`). `movers/releases.py` now imports `is_late` from there instead of its own copy (`LATE_RELEASE` and `pickup_starts` removed from it).
- **Buyer order object** adds `withdraw_free_until`: the cut-off for an Accepted Order, `null` otherwise.
- **Buyer portal:** Withdraw warns when it will record a Strike (`ordersV3.withdrawGivesStrike`) and says when one was recorded.
- **Dashboard:** Marketplace Orders has **Buyer Strikes** (per Buyer: username, Business, count, latest) and **Recent Buyer Strikes** (50, with Order link, reason, note, recorded by). An Order's page lists its Buyer Strikes under History.

**Migrations:** `businesses/migrations/0020_buyer_strikes.py`.

**Files:**
- New: `businesses/strikes.py`, `businesses/test_buyer_strikes.py`.
- Changed: `businesses/models.py`, `businesses/order_flow.py` (`withdraw` returns the Strike or None), `businesses/orders_v3.py`, `movers/releases.py`, `dashboard/marketplace_orders.py`, `dashboard/marketplace_order_views.py`, both Marketplace Orders templates, `shared/static/shared/orders_v3.js`, `businesses/static/businesses/dashboard.js`, `businesses/test_cancellation.py` (new 409 message), `shared/test_orders_v3.js`.
- Docs: API_GUIDE.md, docs/ARCHITECTURE.md (gaps 14 and 15), docs/CHANGELOG.md. No Farmer API change, so no mobile changelog entry.

**Tests:**
- New `businesses/test_buyer_strikes.py` (6): withdrawing within 24 hours of the Pickup Date gives one Strike, returns the stock, frees the Delivery and notifies the Farmer and Mover; withdrawing earlier or while Proposed is free; a Picked Up Order can't be withdrawn; Staff see Buyer Strikes on Marketplace Orders and the Order page; the Buyer's order shows `withdraw_free_until`; `strike_buyer` run twice records one Strike.
- `shared/test_orders_v3.js`: `withdrawGivesStrike` before and after the cut-off.

## Ticket 48: A Buyer's record for Farmers and Movers

**Behaviour:**
- **Buyer's record:** the Buyer's Strike count (`BUYER_STRIKES`, every reason) and number of Completed Orders (v3 Orders in `completed`, soft-deleted Orders not counted), as `"buyer_record": {"strikes": n, "completed_orders": n}`.
  - **Farmer:** on every `/api/farmers/v3/orders/…` response (list, detail, accept, decline, picked-up, arrived), via `farmer_order_data` in `farmers/orders_v3.py`. The Buyer's own order object does not carry it.
  - **Mover:** on each Open Delivery from `GET /api/movers/open-deliveries/`. Not on `choose/` or chosen Deliveries (`v3/deliveries/`): the record is for deciding, and the chosen-Delivery queries stay unannotated.
- `businesses/buyer_record.py`: `with_buyer_record(terms_queryset)` annotates `buyer_strike_count` and `buyer_completed_count` as correlated subqueries (one query for a whole list); `buyer_record_data(terms)` reads them. Later tickets that add Strike reasons need no change here.
- Nothing else about the Buyer is exposed: the Farmer's Order keeps only `buyer_id` (as before), the Open Delivery only the drop-off area (as before).
- **Portals:** `ordersV3.buyerRecord(record)` gives "3 Completed Orders · 2 Strikes" ("No Completed Orders yet · No Strikes" for a new Buyer). The shared Order card shows it as a "Buyer's record" fact when present (so on the Farmer portal only); the Mover portal shows "Buyer's record: …" on each Open Delivery.

**Migrations:** none.

**Files:**
- New: `businesses/buyer_record.py`, `businesses/test_buyer_record.py`.
- Changed: `farmers/orders_v3.py`, `movers/open_deliveries.py`, `shared/static/shared/orders_v3.js`, `movers/static/movers/dashboard.js`, `shared/test_orders_v3.js`.
- Docs: API_GUIDE.md (v3 order object, Open Delivery object), docs/ARCHITECTURE.md, docs/CHANGELOG.md, farmers/MOBILE_API_CHANGELOG.md.

**Tests:**
- New `businesses/test_buyer_record.py` (3): the Farmer sees the Buyer's record on a proposal in the list and detail (another Buyer's history and deleted Orders not counted); a Mover sees it on an Open Delivery; nothing else about the Buyer (username, Business name, street, phone number) appears in either.
- `shared/test_orders_v3.js`: `buyerRecord` wording, singular and plural, a new Buyer, and no record.

## Ticket 46: Staff cancellations move no money

**Behaviour:**
- **Staff can cancel any Order before it is Completed:** Proposed, Accepted, Picked Up or Arrived, at the Buyer's or the Farmer's request. "Who asked" now reads "The Farmer asked" / "The Buyer asked" (values `farmer` / `buyer` unchanged).
- **No money moves.** `cancel()` makes no refund and records no amount owed; whoever already carried the Order earns nothing (no Payout is scheduled). `refund_amount` and `settle_farmer_payout` are gone from `businesses/cancellation.py`; `payments/refunds.py`, `OwedAmount`, the Payout deductions and the dashboard refund actions stay, unused by cancellation, until ticket 47.
- **Refused while the Payment is at the gateway:** a `pending` Payment blocks cancelling ("The Buyer's Payment is in progress at the gateway. Cancel once it has failed; if it clears, the Order is Completed."). Checked under the Order's lock, which `start_payment` also takes. An Order with a cleared Payment (only the old pay-first state, which ticket 41 left Accepted) is cancelled without a refund and its Payment flagged `needs_refund` for Staff (`flag_cleared_payments`).
- **Staff's Strike choice:** a "Give the Buyer a Strike" checkbox (POST `strike`) on Marketplace Orders and the Order page calls `strike_buyer(terms, "staff_cancellation", note, staff_user)`. `cancel()` takes `strike=False` and returns `(terms, BuyerStrike or None)` instead of `(terms, refund)`.
- Stock (before pickup), the freed Delivery and its Trip, and `order.cancelled` to Buyer, Farmer and any Mover as before. The Buyer's text says "Nothing was paid, so nothing is owed." plus whether Staff recorded a Strike; a Mover who already picked it up is told no Delivery Fee is paid. Audit `ORDER_CANCELLED_BY_STAFF` records `strike` instead of `refund`.
- The unchosen-Delivery cancel (`movers/releases.py`) uses the same `cancel()`, with no Strike; ticket 45 reworks it.

**Migrations:** `businesses/migrations/0022_staff_cancellation_strike.py` (adds the `staff_cancellation` choice to `BuyerStrike.reason`; renumbered after ticket 41's `0021_remove_paid_status`).

**Files:**
- `businesses/cancellation.py` (rewritten: `CANCELLABLE`, `BEFORE_PICKUP`, `check_no_payment_in_progress`, `flag_cleared_payments`, `cancel(strike=...)`), `businesses/models.py` (`BuyerStrike.Reason.STAFF_CANCELLATION`).
- `dashboard/marketplace_orders.py`, `dashboard/templates/dashboard/marketplace_orders.html`, `dashboard/templates/dashboard/marketplace_order_detail.html`.
- Docs: API_GUIDE.md, docs/ARCHITECTURE.md (cancellation, Buyer Strikes, gap 15), docs/CHANGELOG.md, dashboard/ADMIN_GUIDE.md, user-flow diagrams 03, 04, 06, 07. No Farmer API change, so no mobile changelog entry.

**Tests:**
- `businesses/test_cancellation.py`: new `test_staff_choose_whether_the_buyer_gets_a_strike` (Strike with reason, note and Staff, Buyer told, audited; none when not chosen) and `test_cancelling_waits_while_the_payment_is_at_the_gateway` (refused while pending, allowed once failed, no Payout or refund, Mover told no Delivery Fee); `test_after_pickup_no_stock_comes_back_and_the_carrier_earns_nothing`; `test_a_cleared_payment_from_paying_first_is_flagged_not_refunded`; `test_what_can_be_cancelled` now cancels a Proposed Order and refuses a Completed one. The refund and amount-owed tests moved to `RefundsAndAmountsOwedTests`, starting from a late-Payment refund or an `OwedAmount` recorded directly, until ticket 47 deletes them.
- `payments/tests.py`: `test_money_arriving_for_a_closed_order_is_flagged` (cancel refused while pending; a clearing Payment on a closed Order is still flagged).
- `payments/test_my_payouts.py`: records the amount owed directly instead of cancelling.

## Ticket 45: Orders that never get going

**Behaviour:**
- **Unchosen Delivery** (ticket 23's offer, kept): on the Pickup Date the Buyer of an Open Delivery no Mover chose gets `delivery.unchosen` and answers `POST /api/businesses/v3/orders/<id>/unchosen-choice/`. Neither choice moves any money.
  - **`cancel`** (was `"refund"`; `"refund"` is now 400): **Cancelled** (role `buyer`, note "No Mover chose the Delivery; the Buyer cancelled it"), stock returned, `order.cancelled` to Buyer and Farmer. Free: **no Strike**. It no longer goes through `cancellation.cancel()`, so there is no Payment lookup, refund or amount owed; `Requester.UNCHOSEN` is removed.
  - **`buyer_pickup`:** unchanged: a Buyer Pickup with `delivery_fee` 0, out of the Open Deliveries. The dead refund of the fee (`paid_payment`/`request_refund`) is removed.
- **Uncollected Buyer Pickup:** `process_order_deadlines` runs the new `lapse_uncollected_pickups()` (`businesses/lapses.py`). An **Accepted** Buyer Pickup whose Pickup Date is 4 or more local days ago (the Buyer has the Pickup Date and the 3 days after it) becomes **Lapsed** (role `system`, note "Not collected within 3 days after the Pickup Date"): stock returned (`release_stock`, Preorder-aware), one `uncollected_pickup` Buyer Strike (`strike_buyer`), `order.lapsed` to Buyer and Farmer. Each Order is locked and re-checked in its own transaction, so it lapses once. A Delivery switched to Buyer Pickup lapses the same way. The command prints "Uncollected Buyer Pickups: N lapsed."
- **Portals** (`shared/orders_v3.js`): new `collectBy(pickupDate)`; the Buyer's next step on an Accepted Buyer Pickup adds "If it isn't collected by <Pickup Date + 3>, it lapses and you get a Strike."; Lapsed reads "Lapsed: not collected within 3 days after the Pickup Date." (was "Not paid within 24 hours."). The Buyer dashboard's unchosen dialog sends `cancel` and says it is free with no Strike.
- **Not done:** an unchosen Delivery whose Buyer never answers stays Accepted (and listed for Staff); the ticket doesn't say what should happen.

**Migrations:** `businesses/migrations/0023_uncollected_pickup_strikes.py` (choices only: `BuyerStrike.Reason.UNCOLLECTED_PICKUP`; renumbered after ticket 46's `0022_staff_cancellation_strike`).

**Files:**
- New: `businesses/lapses.py`, `businesses/test_lapsed_pickups.py`.
- Changed: `businesses/models.py`, `businesses/management/commands/process_order_deadlines.py`, `businesses/orders_v3.py` (serializer choices, docstring), `businesses/cancellation.py` (`Requester.UNCHOSEN` removed, docstring), `movers/releases.py` (`CANCEL`, `choose_after_unchosen` split into `_cancel_unchosen` / `_switch_to_buyer_pickup`), `shared/static/shared/orders_v3.js`, `businesses/templates/businesses/dashboard.html`.
- Docs: API_GUIDE.md, docs/ARCHITECTURE.md (§10 lapse, §11 unchosen, notifications, §16 command, migration table, gaps 5, 14, 15), docs/CHANGELOG.md, farmers/MOBILE_API_CHANGELOG.md, dashboard/ADMIN_GUIDE.md, docs/WALKTHROUGH.md (dropped the "unchosen refund" decision), CODEBASE_GUIDE.md, README.md, docs/user-flows 03, 06, 10.

**Tests:**
- New `businesses/test_lapsed_pickups.py` (2): an uncollected Buyer Pickup stays Accepted 3 days after its Pickup Date, lapses on the 4th through the command, exactly once (second run lapses 0), returns its stock, records one `uncollected_pickup` Strike (no Staff), history `system`, one `order.lapsed` each to Buyer and Farmer; a Picked Up Buyer Pickup and a Delivery with old Pickup Dates don't lapse.
- `movers/test_releases.py`: `test_buyer_cancels_free_and_no_money_moves` sends `cancel`, checks no Buyer Strike and that `"refund"` is 400; the choice-needs-an-offer test uses `cancel`.
- `dashboard/test_marketplace_order_pages.py`: the Buyer portal's unchosen dialog sends `value="cancel"`.
- `shared/test_orders_v3.js`: new test for `collectBy` (across a year end), the Farmer's unchanged pickup text and the Lapsed next step; the Accepted Buyer Pickup text names the last day to collect.

## Ticket 43: The payment window, overdue Orders and Unpaid

**Behaviour:**
- **The window:** the Buyer has 24 hours (`order_flow.PAYMENT_WINDOW`) from `payment_requested_at` (ticket 39/40) to pay. `order_flow.awaiting_payment()` is every Order asked to pay and not yet paid: Arrived, or a Picked Up Buyer Pickup, with no reported problem (a problem pauses the window; ticket 44 restarts it).
- **Reminder:** `process_order_deadlines` runs `payment_window.remind_due_payments()`: once 20 hours have passed (4 hours left, `REMINDER_BEFORE`), the Buyer gets `order.payment_reminder` with the amount and the deadline, once (`payment_reminded_at`). Not sent once the window has already run out.
- **Overdue:** `flag_overdue_payments()`: once 24 hours have passed, it sets `payment_overdue_at`, records a `late_payment` Buyer Strike (`strike_buyer`), sends the Buyer `order.payment_overdue`, and emails `STAFF_ALERT_EMAILS` one line per newly overdue Order. Each Order is locked with SKIP LOCKED in its own transaction and re-checked; the stamp (plus the Strike's unique (Order, reason)) makes a second run do nothing.
- **Late Payment:** the Order stays Arrived / Picked Up; `pay/` still works and the cleared Payment completes it and sends the Payouts as before. The Strike stays.
- **No new Orders:** `propose()` (after the idempotent replay check) answers 409 `"Your Payment for an earlier Order is overdue. Pay for it before proposing a new Order."` while `has_overdue_payment(buyer)`: an overdue Order still awaiting payment. Paying it, or Staff closing it as Unpaid, lifts this (the Strike remains for Staff to judge the Account).
- **Unpaid:** new final `OrderTerms.Status.UNPAID`. `payment_window.close_unpaid(order_id, staff_user, note, request)`: only an overdue Order still awaiting payment, no reported problem; refused while a Payment started in the last hour (`PAYMENT_IN_PROGRESS`) is pending. Records `unpaid` by `staff`, audits `ORDER_CLOSED_UNPAID_BY_STAFF`, notifies Buyer, Farmer and whoever carried it (`order.unpaid`). `check_payable()` refuses it (409 `"Staff closed this Order as Unpaid; it can no longer be paid."`) and `mark_paid()` raises, so money that clears later is flagged `needs_refund`; no Payouts. `UNPAID` counts in `COMMITTED_STATUSES` (the produce was delivered).
- **API:** `terms_data` adds `pay_by` (window end while asked to pay, else null) and `payment_overdue_at`, for Buyer and Farmer.
- **Dashboard:** Marketplace Orders has **Overdue Payments** (Order, produce, Buyer, Farmer, owes, asked, overdue since, **Close as Unpaid**). The Order page shows "Payment overdue since" and **Close as Unpaid** (`can_close_unpaid`); `unpaid` is in the "Ended" group. Buyer Strikes copy mentions late Payments.
- **Portals** (`shared/orders_v3.js`): `unpaid` status label and ended; next step "Pay ₱X by <pay_by> …", the overdue warning for Buyer and Farmer, and "Closed as Unpaid: the Buyer never paid, so nobody was paid."

**Migrations:** `businesses/migrations/0024_payment_window_and_unpaid.py` (after tickets 41, 45 and 46's `0021`-`0023`): `ORDER_TERMS.payment_reminded_at`, `payment_overdue_at` (nullable), the `unpaid` status (choices and `order_terms_status_valid`), the `late_payment` Strike reason.

**Files:**
- New: `businesses/payment_window.py`, `payments/test_payment_window.py`.
- Changed: `businesses/models.py`, `businesses/order_flow.py` (`PAYMENT_WINDOW`, `awaiting_status`, `awaiting_payment`, `has_overdue_payment`, `pay_by`, `propose`, `check_payable`, `mark_paid`, `terms_data`, `COMMITTED_STATUSES`), `businesses/strikes.py` (docstring), `businesses/management/commands/process_order_deadlines.py`, `shared/notifications.py`, `dashboard/marketplace_orders.py`, `dashboard/marketplace_order_views.py`, both Marketplace Orders templates, `shared/static/shared/orders_v3.js`, `shared/test_orders_v3.js`.
- Docs: API_GUIDE.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, farmers/MOBILE_API_CHANGELOG.md, dashboard/ADMIN_GUIDE.md, docs/user-flows 03, 07, 10.

**Tests:**
- New `payments/test_payment_window.py` (7): `pay_by` is 24 hours after the request and one reminder goes out at 21 hours even if the command runs twice; when the window runs out the Buyer gets one `late_payment` Strike, one `order.payment_overdue`, Staff one email, and the Order stays Arrived and payable; an overdue Buyer can't propose (another Buyer can) until they pay; a late Payment completes the Order and sends ₱350 + ₱229 Payouts; Staff see Overdue Payments, can't close an Order that isn't overdue, close one as Unpaid (history, audit, notifications), after which `pay/` is 409, no Payouts, and the Buyer can propose again; closing waits for a Payment started in the last hour, and money clearing after the close is flagged for refund with no Payouts; a collected Buyer Pickup has the same window.
- `shared/test_orders_v3.js`: pay-by text, overdue next steps for Buyer and Farmer, Unpaid label, steps and next step.
- `businesses/test_orders_v3.py`: the glossary status list (ticket 41's test) now ends with Unpaid.

## Ticket 47: Remove refunds and amounts owed

**Behaviour:**
- **No refunds, no amounts owed** (ADR 0005). Deleted `payments/refunds.py` (the `Refund` model, `request_refund`, `send_refund`, `retry_refund`, `apply_refund_event`, `process_refunds`), `OwedAmount`, Payout deductions (`deduct_owed`, `Payout.deducted`, the "less PHP … owed" description, a Payout used up by debt marked Paid out), `cancelled_in_flight` (a failed Payout on a cancelled Order taken off what was owed), `XenditGateway.refund_gcash_charge`, `parse_refund_event`, `RefundResult`/`RefundEvent`, `Kind.REFUND_SENT`, and the test helpers `pay_first()` / `paid_first_order()`. A Payout always sends the whole share earned.
- **One Staff flag:** `Payment.needs_refund` → `Payment.needs_attention` ("Staff must look at this Payment by hand"). Set by the webhook when a Payment clears on an Order that can't be paid any more (outcome `flagged`, was `refund`; no Payout, the Order unchanged) and by `cancel()`'s `flag_cleared_payments` (only an Order paid before ticket 41's migration can have one). Staff clear it with **Mark sorted out** and a required note (`action=payment_sorted`, `payment_id`, `note`) on Marketplace Orders or the Order page: `payments.service.mark_sorted` locks the Payment, audits `PAYMENT_SORTED_BY_STAFF` (note in `new_values`) and changes nothing else.
- **Dashboard:** Marketplace Orders drops Refunds (Failed/Retry, "Payments that arrived too late"/Refund in full, Recent) and Amounts owed, and adds "Payments for Staff to sort out". The Order page drops Refunds, "Owed by the Farmer" and the "Owed taken out" column; a flagged Payment says so and has the Mark sorted out form. The Payouts page's "Payments to refund" is "Payments for Staff to sort out". `retry_refund` and `refund_payment` POSTs now fall through to "Choose an Order and an action."
- **Payout lists** (`GET /api/farmers/payouts/`, `/api/movers/payouts/`): no `owed_total`, `owed` or `deducted` (spec.md "Built beyond the tickets"; also ticket 31's leftover). Farmer portal: no "you owe" note, no "owed taken out".
- **`process_order_deadlines`** sends no refunds and prints no Refunds line.
- **Webhook:** refund events are no longer dispatched; `is_refund_payload` stays so a refund made by hand in Xendit is never read as a charge (answered `ignored`).
- **Kept:** `Payout.Status.CANCELLED`, for old rows only (nothing sets it); mapping old cancelled Payouts to `failed` would let Staff retry a Payout for a cancelled Order.
- **Also fixed:** the Buyer portal's unchosen confirmation still compared the choice to `"refund"` (ticket 45 renamed it `cancel`), so it showed the Buyer Pickup message after cancelling. Notification routes drop `refund`.

**Migrations:** `payments/migrations/0005_remove_refunds_and_owed.py` (DeleteModel `Refund` and `OwedAmount`, RemoveField `Payout.deducted`, RenameField `Payment.needs_refund` → `needs_attention`).

**Files:**
- Deleted: `payments/refunds.py`.
- Changed: `payments/models.py`, `payments/payouts.py`, `payments/service.py` (`mark_sorted`, `flagged`), `payments/views.py`, `payments/xendit.py`, `payments/gateway.py`, `payments/my_payouts.py`, `payments/__init__.py`, `businesses/cancellation.py`, `businesses/models.py` and `businesses/order_flow.py` (comments), `businesses/management/commands/process_order_deadlines.py`, `shared/notifications.py`, `dashboard/marketplace_orders.py`, `dashboard/marketplace_order_views.py`, `dashboard/payouts.py`, templates `marketplace_orders.html`, `marketplace_order_detail.html`, `marketplace_order_list.html`, `payouts.html`; portals `farmers/static/farmers/orders_web.js`, `farmers/templates/farmers/dashboard.html`, `businesses/static/businesses/dashboard.js`, `businesses/templates/businesses/dashboard.html`.
- Docs: API_GUIDE.md, docs/ARCHITECTURE.md (payments, Payouts, cancellation, notifications, dashboard, §16 command, data model, migration table; §20 gap 15 removed and gaps 5 and 10 narrowed), docs/CHANGELOG.md, farmers/MOBILE_API_CHANGELOG.md, dashboard/ADMIN_GUIDE.md, CODEBASE_GUIDE.md (also its stale pay-first paragraph), README.md, docs/WALKTHROUGH.md, docs/user-flows 00, 04, 06, 07, 08, 10 and README.

**Tests:**
- `businesses/test_cancellation.py`: `RefundsAndAmountsOwedTests` replaced by `FlaggedPaymentTests` (3): Staff sort out a flagged Payment by hand (listed on Marketplace Orders, the Order page and the Payouts page; no refund actions or amounts owed on the pages; `refund_payment` does nothing; a note is required; clearing is audited once, changes nothing else, and a second try says there is nothing to sort out); Payouts are never reduced (the Farmer's ₱350 sent in full, the Delivery Fee whole) and the deadlines command prints no Refunds; a refund webhook from Xendit is `ignored`. `test_a_cleared_payment_on_a_cancelled_order_is_flagged_to_staff` writes the old cleared Payment directly instead of `pay_first()`. New base helpers `arrived_and_paying`, `clear`, `paid_order` (real pay-on-arrival flow).
- `payments/tests.py`: the closed-Order test expects `flagged` and `needs_attention`, no Payout, and `already` on a repeat; new `test_refunds_and_amounts_owed_are_gone_from_the_database` (no `REFUNDS`, `OWED_AMOUNTS`, `PAYOUTS.deducted`, `PAYMENTS.needs_refund`); the exact-amount test sends a large Payout instead of a refund; a refund payload is not parsed as a charge.
- `payments/test_my_payouts.py`: the Payout list has only `paid_out_total`, `upcoming_total` and `payouts`, no `deducted`, from a Payout paid on arrival.
- `dashboard/test_marketplace_order_pages.py`, `movers/test_releases.py`: Refund/OwedAmount assertions removed; the permission test tries `payment_sorted`.
- `payments/test_payment_window.py` (ticket 43, after the merge): money clearing after Close as Unpaid expects outcome `flagged`.

## Ticket 38: Tidy the duplicated code

**Behaviour:** none changed (refactor). Each review item, on the code after tickets 39-47:
- **Arrived views** (still near-copies): `businesses.arrival_photos.arrived_refusal(user, order_id, status, data, mark_arrived)` checks the token and that the Order is Picked Up, runs `arrive_with_photo` and turns photo errors into 400/503; it returns a refusal or `None`. `FarmerOrderV3ArrivedView` and `DeliveryArrivedView` keep only their own lookup, `arrive(key)` and success body; an `OrderFlowError` is still answered by the view (`flow_error_response` lives in `orders_v3`, which imports `arrival_photos`).
- **Releasing a Delivery** (still twice): `movers.trip_progress.mark_released(delivery)` (leave the Trip, set `released_at`, save), used by `releases._release` and `cancellation.release_delivery`. Cancellation now finds the Delivery with `releases.active_delivery`, which selects `mover__user` (its callers read `delivery.mover.user`).
- **Not-released query** (now about a dozen places): `Delivery.objects.active()` (`DeliveryQuerySet`, no migration) in `order_flow.mover_data`, `open_deliveries` (3), `releases` (2), `trips_v3` (3) and `trip_progress.advance_trip`. Left: `completion.who_carried` (ticket 44 is rewriting completion), `trips_v3.carried_by` (an OrderTerms lookup across the relation) and the dashboard's in-memory filter on prefetched rows.
- **Trip status numbers**: `TRIP_PLANNED`, `TRIP_IN_TRANSIT`, `TRIP_COMPLETED` in `movers/models.py` (beside `TRIP_IN_PROGRESS`, now built from them); `operations.py` and `trip_progress.py` import them as `PLANNED`/`IN_TRANSIT`/`COMPLETED`. `shared.notifications.TRIP_MESSAGES` still keys on 1/2/3: `shared` imports no `movers` code at module level.
- **Money rounding**: `payments/my_payouts.py` imports `businesses.order_flow.money`, which now takes an int too (`Decimal(value)`).
- **Delivery Fee errors**: `shared.routing.RoutingUnavailable(RoutingError)` for a missing key or unreachable service; `delivery_fees.distance_for` checks `isinstance` for its 503 instead of searching the message.
- **`BUYER_PICKUP`**: `order_flow.BUYER_PICKUP = OrderTerms.Fulfilment.BUYER_PICKUP.value`. `movers/releases.py`'s own `CANCEL, BUYER_PICKUP` strings and the serializer's literal `("cancel", "buyer_pickup")` are now `order_flow.CANCEL` and `UNCHOSEN_CHOICES`. `farmers/orders_v3.BUYER_PICKUP` was already an alias of the Fulfilment value: kept.
- **Imports**: cancellation imports `release_stock` by its name. `order_flow._notify` is now `notify_order`, used by `order_flow`, `cancellation`, `lapses`, `payment_window` and `movers/releases`. `_notify = notify_order` stays as an alias for `completion.py` and in-flight tickets 37 and 44; drop it, and switch `completion.py`, once those merge.

**Migrations:** none (`makemigrations --check` clean; the custom manager isn't serialised).

**Files:** `businesses/arrival_photos.py`, `businesses/cancellation.py`, `businesses/delivery_fees.py`, `businesses/lapses.py`, `businesses/order_flow.py`, `businesses/orders_v3.py`, `businesses/payment_window.py`, `farmers/orders_v3.py`, `movers/models.py`, `movers/open_deliveries.py`, `movers/operations.py`, `movers/releases.py`, `movers/trip_progress.py`, `movers/trips_v3.py`, `payments/my_payouts.py`, `shared/routing.py`. Docs: docs/ARCHITECTURE.md (road distance, arrival photos, §11 Deliveries and Trips, notifications), docs/CHANGELOG.md.

**Tests:**
- `shared/test_routing.py`: an unreachable service and a missing key raise `RoutingUnavailable`; no route or a garbage answer raise a plain `RoutingError`.
- `businesses/test_orders_v3.py`: the routing-failure test's fake router raises `RoutingUnavailable` (what the real one raises) for the 503 case.

## Ticket 37: Every cancellation is audited and locks in order

**Behaviour:**
- **Every early end of an Order is audited**, by one helper: `businesses/order_audit.py` `audit_order_ended(terms, action_type, before, caused_by, staff_user=None, request=None, **details)`. Target `ORDER_TERMS` and the Order's id, `user` the Buyer, old and new status, and `caused_by` (`BY_STAFF`, `BY_BUYER`, `BY_SYSTEM`), written inside the transaction holding the Order's lock.
  - Staff cancel (`cancellation.cancel`): `ORDER_CANCELLED_BY_STAFF` with `staff_user`, `requested_by`, `strike`, `note`; now written every time (it skipped the entry when called without a Staff member).
  - Buyer withdraw (`order_flow.withdraw`): new `ORDER_WITHDRAWN_BY_BUYER` with `strike`.
  - Unchosen-Delivery cancel (`movers.releases._cancel_unchosen`): new `ORDER_CANCELLED_BY_BUYER` with the reason "No Mover chose the Delivery".
  - Lapsed (`lapses._lapse`): new `ORDER_LAPSED`, `caused_by: "system"`, with the reason and `strike`.
  - Unpaid (`payment_window.close_unpaid`): `ORDER_CLOSED_UNPAID_BY_STAFF` with `staff_user` and `note`, plus `caused_by`.
  - Staff settling a Payment (`payments.service.mark_sorted`): `PAYMENT_SORTED_BY_STAFF` (target `PAYMENTS`) adds `caused_by` and `order_id`.
  - The unchosen Delivery switched to Buyer Pickup (named in the ticket, not an ending): new `ORDER_SWITCHED_TO_BUYER_PICKUP` with old and new `fulfilment` and `delivery_fee`.
- `withdraw()` and `choose_after_unchosen()` take an optional `request` (the views pass it) so the entry has the Buyer's IP.
- **Refunds:** none exist after ticket 47, so the "every refund" criterion applies to nothing.
- **Lock order:** ticket 46's rewrite already locks the Order, then its Payments (`flag_cleared_payments`), its Crop, its Delivery, then its Trip; a test now pins it. docs/ARCHITECTURE.md "Lock order" adds the Crop's place.
- Not audited: the Farmer's Decline (a refusal of a proposal, not an early end; it is in the Order's history), and `staff_complete` (ticket 44 is reworking it; it is already audited).

**Migrations:** none.

**Files:**
- New: `businesses/order_audit.py`, `businesses/test_order_endings_audited.py`.
- Changed: `businesses/cancellation.py`, `businesses/order_flow.py`, `businesses/orders_v3.py`, `businesses/payment_window.py`, `businesses/lapses.py`, `movers/releases.py`, `payments/service.py`.
- Docs: API_GUIDE.md (withdraw, unchosen-choice, `lapsed`), docs/ARCHITECTURE.md (withdraw, lapse, cancellation, Lock order, §11 unchosen, §16 audit), docs/CHANGELOG.md, dashboard/ADMIN_GUIDE.md. No Farmer API change, so no mobile changelog entry.

**Tests:**
- New `businesses/test_order_endings_audited.py` (8): one entry each, with the Buyer, Staff member (or none) and `caused_by`, for a late withdrawal, the unchosen-Delivery cancel, the switch to Buyer Pickup, a lapse through `process_order_deadlines`, a Staff cancel with a Strike, Close as Unpaid, and Mark sorted out; and cancelling a chosen Delivery on a Trip with a cleared Payment locks `ORDER_TERMS`, `PAYMENTS`, `DELIVERIES`, `DELIVERY_TRIPS` in that order (it fails if `flag_cleared_payments` moves after `release_delivery`).

## Ticket 44: A problem at arrival is settled by Staff

**Behaviour:** reworks ticket 22's problem report. "The carrier's Delivery Fee" is the Delivery Fee Payout of whoever carried the Order (`who_carried`, ticket 32).
- **Reporting** (`businesses/problems.py`, `report_problem(buyer, order_id, kind, note)`): `POST /api/businesses/v3/orders/<id>/report-problem/` takes `kind` (`short`, `damaged`, `wrong`; required) and `note`. Allowed on the Buyer's own Order while its Payment is requested and unpaid (Arrived, or a Picked Up Buyer Pickup), before `pay_by`, once, and not while a Payment started in the last hour is pending (`payment_window.payment_in_progress`). 409s: already reported, not asked to pay, 24 hours run out, Payment in progress. The Order keeps its status; the Farmer and whoever carried it get `order.problem`. `REPORT_WINDOW` is gone: the report window is the payment window.
- **The window stops:** `order_flow.problem_open(terms)` (reported, not settled). `awaiting_payment()` leaves out open problems, so no reminder, overdue flag or Strike; `pay_by` is null; `check_payable()` refuses (Buyer Pickups too); `close_unpaid()` refuses an open problem.
- **Settling** (`settle_problem(order_id, amount, farmer_shortfall, staff_user, note, request)`): Staff set what the Buyer owes (0 to the full total) and how much of the shortfall the Farmer's Payout bears; the Delivery Fee Payout bears the rest (0 to the fee; none for a Buyer Pickup). Rounded half-up to centavos; must add up exactly, else 400-style errors shown on the page. Locks the Order, audits `ORDER_PROBLEM_SETTLED_BY_STAFF` (old total, kind, note; new amount, both shortfalls, note), stores `problem_settled_at`, `settled_amount`, `farmer_shortfall`, `delivery_fee_shortfall`, writes `ORDERS.total_payment`, and sends `order.problem_settled` (new kind) to Buyer, Farmer and whoever carried it.
  - **Amount > 0:** `payment_requested_at` = now, `payment_reminded_at` / `payment_overdue_at` cleared: a fresh 24-hour window that ticket 43's sweeps handle as usual. `payment_total()` returns `settled_amount` (new `full_total()` is the unsettled total).
  - **Amount 0:** `complete(..., Role.STAFF, paid=False)`: Completed, no Payment, no Payouts.
  - A settled problem can't be reported or settled again.
- **Payouts shrink by exactly the split** (`payments/payouts.py`): `schedule_farmer_payout` pays produce − `farmer_shortfall`, `schedule_delivery_fee_payout` pays fee − `delivery_fee_shortfall`; a Payout that comes to nothing isn't created.
- **A Payment for the old amount:** `start_payment` no longer returns a pending Payment whose amount differs from what is owed now; it retires it (`failed`, "The amount to pay changed.") and starts a new one. `apply_charge_event`: a Payment clearing on an Order still awaiting payment for another amount than owed is flagged `needs_attention` (ticket 47's flag for Staff), left `failed` (so `uq_one_live_payment_per_order` holds and the Buyer can still pay), and completes nothing (outcome `flagged`).
- **Removed:** `completion.staff_complete`, dashboard POST `action=complete`, the **Complete order** buttons and `can_complete`; `ORDER_COMPLETED_BY_STAFF` stays only in old audit rows.
- **API:** `terms_data` adds `problem_kind`, `problem_settled_at`, `farmer_shortfall`, `delivery_fee_shortfall` (null until settled); `total` is the settled amount once settled. Buyer and Farmer see them.
- **Dashboard:** Reported problems lists open problems (Arrived or Picked Up, not settled) with the kind and a **Settle** form (`dashboard/templates/dashboard/settle_problem_form.html`: amount, Farmer's share, note); the Order page shows the kind, the settlement and the same form (`can_settle`); the list's `problem=1` filter and marker mean open problems.
- **Portals** (`shared/orders_v3.js`): `problemOpen`; `owes` and Pay respect it; Report shows on an Arrived Order or collected Buyer Pickup within 24 hours of `payment_requested_at`; next steps for a settled problem ("Staff settled the problem you reported. Pay ₱X by … to complete the Order." / "Staff settled the problem. Waiting for the Buyer's Payment; …"); the card shows `problemText` (with the kind) and `settledText`. Buyer Report dialog asks what is wrong (`kind`).

**Migrations:** `businesses/migrations/0025_problem_settlement.py`: `ORDER_TERMS.problem_kind`, `problem_settled_at`, `settled_amount` (nullable), `farmer_shortfall`, `delivery_fee_shortfall` (default 0), and check constraint `order_terms_problem_settled_within_amounts`.

**Files:**
- New: `businesses/problems.py`, `businesses/test_problem_settlement.py`, `dashboard/templates/dashboard/settle_problem_form.html`.
- Changed: `businesses/models.py`, `businesses/order_flow.py` (`problem_open`, `full_total`, `payment_total`, `check_payable`, `awaiting_payment`, `pay_by`, `terms_data`; `REPORT_WINDOW` removed), `businesses/completion.py` (`report_problem` moved out, `staff_complete` removed), `businesses/payment_window.py` (`payment_in_progress`, `close_unpaid`), `businesses/orders_v3.py`, `payments/payouts.py`, `payments/service.py`, `shared/notifications.py` (`ORDER_PROBLEM_SETTLED`), `dashboard/marketplace_orders.py` (`open_problems`, `pesos`, `settle` action), `dashboard/marketplace_order_views.py`, templates `marketplace_orders.html`, `marketplace_order_detail.html`, `marketplace_order_list.html`, `shared/static/shared/orders_v3.js`, `businesses/static/businesses/dashboard.js`, `businesses/templates/businesses/dashboard.html`.
- Docs: API_GUIDE.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, farmers/MOBILE_API_CHANGELOG.md, dashboard/ADMIN_GUIDE.md, docs/user-flows 03, 04, 07.

**Tests:**
- New `businesses/test_problem_settlement.py` (9): reporting stops the window (no reminder, Strike or overdue at 30 hours; `pay/` 409; one report); what can be reported and when (not before the Payment request, bad kind or empty note 400, another Buyer 404, not after 24 hours, a collected Buyer Pickup can); Staff settle ₱479 of ₱579 with ₱60 on the Farmer (audit with amounts, Buyer/Farmer/Mover told, `total` 479, Payment 479, Payouts ₱290 + ₱189); settling restarts the 24 hours (fresh `pay_by`, a second reminder, then overdue with the settled amount); settling at nothing completes with no Payment or Payouts; splits must add up and settle once (six refusals, none audited); a Buyer Pickup's shortfall falls on the Farmer; a Payment started before the report: report refused while it is in progress, a new Payment for the settled amount, the old one clearing is flagged and completes nothing; an old Payment clearing before the Buyer pays again is flagged and the Buyer can still pay.
- `businesses/test_completion.py`: reports send `kind`; Staff settle at nothing instead of Complete order (audit `ORDER_PROBLEM_SETTLED_BY_STAFF`); the 24 hours count from the Payment request. `businesses/test_cancellation.py`: report sends `kind`. `dashboard/test_marketplace_order_pages.py`: no Settle form on an Order without a problem.
- `shared/test_orders_v3.js`: new test for a reported and settled problem (actions, next steps, `problemText`, `settledText`, a Buyer Pickup); Report from the Payment request; a collected Buyer Pickup can report.

## Tickets 37 and 44 together (after merging 44)

- `settle_problem`'s `ORDER_PROBLEM_SETTLED_BY_STAFF` entry adds `caused_by: "staff"` (`order_audit.BY_STAFF`), like ticket 37's entries.
- `businesses/order_flow.py`'s `_notify` alias (kept by ticket 38 for 37 and 44) removed; `completion.py` and `problems.py` call `notify_order`.
- `completion.who_carried` uses `Delivery.objects.active()`.
- **Migrations:** none. **Tests:** `businesses/test_problem_settlement.py` expects `caused_by` in the settlement entry.

## Code review fixes

Branch `review-fixes`, from `marketplace-v3` at `35887be`. The user's decisions of 2026-12-17 are recorded on ticket 25 and in GLOSSARY.md.

**Behaviour:**
- **Unanswered unchosen choice** (decision 1, `movers/releases.py`): `open_deliveries()` leaves out Orders with `unchosen_offered_at`, and `choose()` answers 404 for them, so an offered Delivery is never an Open Delivery again. `cancel_unanswered(now)` (run by `process_order_deadlines`; `unanswered()` finds them) cancels each Accepted Mover Delivery offered at least `order_flow.ANSWER_WITHIN` (2 days) ago, locking and re-checking it: role `system`, note `UNANSWERED`, stock returned, no Strike, `order.cancelled` to the Buyer and the Farmer, audited `ORDER_CANCELLED_UNANSWERED` (`caused_by: "system"`, `strike: false`). The offer notification says so; the Buyer's Order adds `unchosen_choice_until`. The dashboard's 48-hour unchosen list drops its always-empty "Buyer asked" column.
- **Refusing at arrival** (decision 2): GLOSSARY only; there never was a refusal Strike in code. `strikes.py`'s docstring says it is the late-payment Strike.
- **Unpaid keeps the block** (decision 3): `order_flow.unpaid_blocks()` / `has_unpaid_block(buyer)`; `propose` answers 409 "An earlier Order of yours was closed as Unpaid. Contact Farm to Home before proposing a new Order." `payment_window.lift_unpaid_block(order_id, staff_user, note, request)`: Unpaid only, note required, once; stamps `unpaid_block_lifted_at`; audited `BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF` (`caused_by: "staff"`, note). Dashboard POST `action=lift_block` on the Order page (**Lift the block**), refused without `businesses.lift_unpaid_block` (new, on `OrderTerms`; needed on top of `manage_orders`). The Buyer's `order.unpaid` says they can't propose until the block is lifted.
- **Reporting a Problem** (decision 4, `problems.report_problem`): the "24 hours to pay have run out" refusal is gone; any Order whose Payment is requested and unpaid can be reported once, not while a Payment is in progress. A `late_payment` Strike stays (settling resets `payment_overdue_at`; `get_or_create` never gives a second one).
- **Paying with a Problem open** (bug 5): `apply_charge_event` flags a Payment that clears while `problem_open()` (left `failed`, `needs_attention`, reason "Cleared while a reported Problem waited for Staff."), as it already did for an outdated amount; it completes nothing and makes no Payouts, and the Buyer can still pay what Staff settle at. `mark_paid` also refuses an open Problem. Failed rather than succeeded, so the Order's live Payment doesn't read as paid and the overdue sweep can still run after a settlement; the dashboard shows the reason on a flagged Payment.
- **A late switch to Buyer Pickup** (bug 6): `_switch_to_buyer_pickup` stamps `switched_to_pickup_at`. `lapses.uncollected()` needs both the Pickup Date and the switch's day to be 4+ days back, so the Buyer has the later of the two plus 3 days. The lapse note, notifications and audit reason say "after switching to Buyer Pickup" when it was switched. The v3 Order adds `switched_to_pickup_at`; the portal shows the last day to collect from it.
- **One "Payment in progress" rule** (bug 7): `cancellation.check_no_payment_in_progress` uses `payment_window.payment_in_progress` (pending, started within `PAYMENT_IN_PROGRESS`, 1 hour), as Close as Unpaid and reporting a Problem do.
- **Soft-deleted Orders** (bug 8): new `order_flow.in_awaiting_status()` (the query form of `awaiting_status`, with `order__deleted_at__isnull=True`); `awaiting_payment()` (and so the reminder and overdue sweeps, `overdue_orders()`, `has_overdue_payment()`) and `dashboard.marketplace_orders.open_problems()` (which now uses the same status rule) build on it. `unpaid_blocks()` also leaves out soft-deleted Orders.
- **Wording** (item 9): GLOSSARY adds **Problem**; Order Status says settling a Problem at nothing completes the Order with no Payment (and covers the automatic cancel, the switched lapse and the Unpaid block); Open Delivery says when it leaves. `problems.py` docstrings and the dashboard text no longer call the Payouts' shares "a split" or "a settlement" (code names such as `_check_split` kept).
- **Tidy, no behaviour change** (items 10-14): `shared.notifications.email_staff(subject, body, failure_message)` replaces the three `STAFF_ALERT_EMAILS` sends (the Preorder one still waits for commit); `completion.farmer_and_carrier(terms, carried_by=None)` replaces three recipient lists; `arrival_photos.arrived_refusal` renamed `arrive_with_photo_or_error`; `lapses._lapse` audits `strike=True` (it always was); `strikes.py` docstring lists today's rules; `dashboard/rate_card.parse_band` rounds with `order_flow.money()`. Unused loggers removed.
- **Portals** (`shared/static/shared/orders_v3.js`): `canReport` no longer stops at 24 hours; overdue text mentions reporting; a Buyer Pickup switched after its Pickup Date shows "collect by" from the switch (`switchedLate`, `collectFrom`) and its lapse reason; the Buyer's Unpaid text mentions the block. Unused `HOUR` removed.

**Deferred** (since done in tickets 49-51, below): the import cycle around `businesses/order_flow.py` (ticket 51), the Buyer Pickup checks repeated across five places (ticket 49), and the free-text `caused_by` strings (ticket 50). What remains is docs/ARCHITECTURE.md §20 gap 15: `orders_v3` still imports `movers.releases` inside a function.

**Migrations:**
- `businesses/migrations/0026_unpaid_block_lift.py`: `ORDER_TERMS.unpaid_block_lifted_at` (nullable) and permission `lift_unpaid_block` on `OrderTerms`.
- `businesses/migrations/0027_switched_to_pickup_at.py`: `ORDER_TERMS.switched_to_pickup_at` (nullable).

**Files:**
- Changed: `businesses/order_flow.py`, `problems.py`, `payment_window.py`, `cancellation.py`, `lapses.py`, `completion.py`, `strikes.py`, `arrival_photos.py`, `orders_v3.py`, `models.py`, `management/commands/process_order_deadlines.py`; `movers/releases.py`, `open_deliveries.py`, `trips_v3.py`; `farmers/orders_v3.py`; `payments/service.py`; `dashboard/marketplace_orders.py`, `marketplace_order_views.py`, `rate_card.py`, templates `marketplace_orders.html`, `marketplace_order_detail.html`; `shared/notifications.py`, `shared/static/shared/orders_v3.js`.
- Docs: GLOSSARY.md, API_GUIDE.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, farmers/MOBILE_API_CHANGELOG.md, dashboard/ADMIN_GUIDE.md, ticket 25.

**Tests:**
- `businesses/test_problem_settlement.py`: a Problem reported after 25 hours, with the Strike kept through settlement; a Payment clearing while a Problem is open is flagged, completes nothing, no Payouts, and Staff still settle; a soft-deleted Order leaves the dashboard's Problems and the `problem=1` list. The old "not after 24 hours" check removed.
- `payments/test_payment_window.py`: a soft-deleted Order is never reminded, struck, flagged or blocking; Unpaid still blocks proposing; Staff lift the block with a note (refused before Unpaid, without a note, and twice; audited with the note); lifting needs `lift_unpaid_block` on top of `manage_orders`.
- `businesses/test_cancellation.py`: a pending Payment over an hour old no longer stops a Staff cancel.
- `businesses/test_completion.py`: a Problem can be reported after 24 hours (replaces the old refusal test).
- `movers/test_releases.py`: an offered Delivery leaves Open Deliveries and can't be chosen; an unanswered offer is cancelled after 2 days, once, free, by `system`, audited, both told; an answered one isn't; a late switch gets 3 full days from the switch, then lapses with a Strike; `unchosen_choice_until` and `switched_to_pickup_at` are returned.
- `shared/test_orders_v3.js`: Report offered after 24 hours and when overdue; the late-switch collect-by and lapse texts; the Buyer's Unpaid text.

## Ticket 50: `caused_by` is a choice type, not bare strings

Branch `ticket-49-51`, from `marketplace-v3` at `86a5c28`. Refactor, no behaviour change.

**Behaviour:**
- `businesses/order_audit.py`: `CausedBy` (TextChoices: `STAFF = "staff"`, `BUYER = "buyer"`, `SYSTEM = "system"`) replaces `BY_STAFF`, `BY_BUYER`, `BY_SYSTEM`. Stored values are unchanged, so existing audit rows read the same.
- `audit_order_ended` stores `CausedBy(caused_by).value`, so an unknown cause raises ValueError before anything is written.
- Every caller uses it: `order_flow.withdraw`, `cancellation.cancel`, `lapses._lapse`, `payment_window` (close as Unpaid, lift the block), `problems.settle_problem`, `movers/releases.py` (unanswered cancel, the Buyer's cancel and switch), `payments/service.py` (Payment sorted out).

**Migrations:** none.

**Files:**
- Changed: `businesses/order_audit.py`, `order_flow.py`, `cancellation.py`, `lapses.py`, `payment_window.py`, `problems.py`; `movers/releases.py`; `payments/service.py`.

**Tests:**
- `businesses/test_order_endings_audited.py` `CausedByTests` (2): the causes' values and labels, a cause serialised as `"system"`; an unknown cause is refused before anything is written. The existing audit tests (exact `"caused_by": "staff"` etc. in stored JSON) pass unchanged.

## Ticket 49: Fulfilment rules live in one place

Branch `ticket-49-51`. Refactor, no behaviour change.

**Behaviour:**
- `OrderTerms.Fulfilment` (`businesses/models.py`) gains two properties: `delivered` (the Farmer or a Mover carries it, so it has a Delivery Fee; False for Buyer Pickup) and `paid_at` (the Order Status in which the Buyer is asked to pay: `arrived` when delivered, `picked_up` for Buyer Pickup). `OrderTerms.fulfilment_rules` returns the choice for a stored Order, whose `fulfilment` is a plain string.
- They are asked by `order_flow.propose` (quote `delivered`), `accept` (the "you pay once…" text), `check_payable` (status against `awaiting_status`), `awaiting_status` (`paid_at`), `in_awaiting_status` (one `Q(fulfilment, status=paid_at)` per Fulfilment), `full_total` (Delivery Fee only when `delivered`), `orders_v3.ListingQuoteV3View`, `farmers/orders_v3.FarmerOrderV3PickedUpView` (the Buyer collected it when not `delivered`) and `dashboard/settle_problem_form.html` (the Delivery Fee shown only when delivered).
- Left as identity checks, not rules: `fulfilment_for` (turns the Buyer's choice into a Fulfilment), `lapses.uncollected` (which Orders lapse uncollected), the Mover-only filters (`mover_data`, Open Deliveries, the unchosen choice) and `completion.who_carried`.

**Migrations:** none (properties only).

**Files:**
- New: `businesses/test_fulfilment_rules.py`.
- Changed: `businesses/models.py`, `order_flow.py`, `orders_v3.py`; `farmers/orders_v3.py`; `dashboard/templates/dashboard/settle_problem_form.html`.

**Tests:**
- New `businesses/test_fulfilment_rules.py` (3): each Fulfilment's `delivered` and `paid_at`; `fulfilment_rules` on a stored string and `awaiting_status`; `full_total` adds the Delivery Fee only when delivered.
- `businesses/test_problem_settlement.py`: the settle form shows the Delivery Fee for a delivered Order and not for a Buyer Pickup ("Full amount ₱350.00: produce ₱350.00.").

## Ticket 51: No import cycle around `order_flow`

Branch `ticket-49-51`. Refactor, no behaviour change.

**Behaviour:**
- New `businesses/order_core.py` holds what the Order modules share, moved unchanged from `order_flow.py`: `OrderFlowError`, `CENT`, `money`, `produce_total`, `full_total`, `payment_total`, `record`, `crop_label`, `notify_order`, `locked_terms`. It imports no flow module.
- New `movers/deliveries.py` holds `active_delivery` (from `movers/releases.py`) and `release_delivery` (from `businesses/cancellation.py`), unchanged.
- Imports point one way: `order_core` <- `movers.deliveries`, `payments.payouts`, `completion` <- `order_flow` <- `cancellation`, `problems`, `payment_window`, `lapses`, `movers.releases`. `order_flow` imports `completion.complete`, `movers.deliveries.release_delivery` and `movers.models.Delivery` at the top (they were inside `withdraw`, `mark_paid` and `mover_data`).
- Also moved to the top: `orders_v3.buyer_order_data`'s `payments.service` import and `payments.service.apply_charge_event`'s `payouts` import.
- Every caller imports the shared pieces from `order_core` (no re-exports from `order_flow`).
- Not done: `orders_v3.OrderV3UnchosenChoiceView` still imports `movers.releases` inside the function, because `movers/open_deliveries.py` imports `flow_error_response` from `orders_v3`. Recorded as docs/ARCHITECTURE.md §20 gap 15.

**Migrations:** none.

**Files:**
- New: `businesses/order_core.py`, `movers/deliveries.py`, `businesses/test_import_order.py`.
- Changed: `businesses/order_flow.py`, `completion.py`, `cancellation.py`, `lapses.py`, `payment_window.py`, `problems.py`, `orders_v3.py`; `movers/releases.py`, `open_deliveries.py`, `trips_v3.py`; `farmers/orders_v3.py`; `payments/payouts.py`, `service.py`, `views.py`, `my_payouts.py`; `dashboard/marketplace_orders.py`, `marketplace_order_views.py`, `rate_card.py`; test imports in `businesses/test_buyer_record.py`, `test_completion.py`, `test_fulfilment_rules.py`, `payments/tests.py`.
- Docs (tickets 49-51): docs/ARCHITECTURE.md (§4 conventions, §10, §11 Open Deliveries, §16 audit, §20 gap 15 narrowed), docs/CHANGELOG.md, CODEBASE_GUIDE.md.

**Tests:**
- New `businesses/test_import_order.py` (2): no import inside a function in `order_core`, `movers.deliveries`, `payments.payouts`, `completion`, `order_flow`, `cancellation` or `movers.releases`; each of them imported first in a fresh interpreter (after `django.setup()`) imports cleanly and pulls in none of the modules above it.
