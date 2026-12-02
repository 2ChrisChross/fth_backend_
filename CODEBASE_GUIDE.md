# Farm to Home backend: codebase and database guide

This guide describes the repository based on commit `dd5a6cf` and a schema-only
PostgreSQL export of the Render database supplied on 18 November 2026. It is
for developers maintaining the backend, not a guarantee of production readiness.
See the linked source files when changing behavior.

## What the system does

This is a Django and Django REST Framework backend for farmers, bulk buyers,
logistics managers, and staff. Farmers register, manage farms and crop listings,
receive messages, and view orders. Buyers browse listings and reserve stock.
Logistics managers manage vehicles and assigned deliveries. Staff use a
server-rendered dashboard to review accounts, issue verification codes, and
manage records.

Orders are reservations and quotes, not payments. Dispatch, refunds,
notifications, document uploads, and a complete messaging platform are not
implemented. The simulators are development tools, not the mobile application.

## Project layout

| Location | Responsibility |
| --- | --- |
| [manage.py](manage.py), [fth_backend/](fth_backend/) | Django entry points, settings, WSGI/ASGI and root URL configuration. |
| [shared/](shared/) | Shared users, addresses, contact details, orders, documents, audit records, enum resolution, account authentication and account-verification workflows. Its Django app label is `api`, retained for migration compatibility. |
| [farmers/](farmers/) | Farmer registration, JWT authentication, farms, crops, listings, orders, messages, verification and document-request workflows. |
| [businesses/](businesses/) | Bulk-buyer registration, marketplace listing queries, order reservations and cancellation. |
| [logistics/](logistics/) | Logistics registration, companies, vehicles, delivery assignments, manifests and trip transitions. |
| [dashboard/](dashboard/) | Staff dashboard, permissions, reports, audit logs, verification queues and local-only simulators. |
| [database_migrations/](database_migrations/) | Historical application schema, local test seed and compatibility SQL. These scripts are not general-purpose upgrade scripts. |
| [package.json](package.json), [package-lock.json](package-lock.json) | MapLibre dependency and lockfile for the local address picker. |
| [pyproject.toml](pyproject.toml), [requirements.txt](requirements.txt) | Ruff configuration and runtime Python dependencies. |

[farmers/API.md](farmers/API.md), [businesses/API.md](businesses/API.md), and
[dashboard/ADMIN_GUIDE.md](dashboard/ADMIN_GUIDE.md) document endpoint payloads
and staff operations in more detail.

## Request routing and authentication

[fth_backend/urls.py](fth_backend/urls.py) mounts:

- `/dashboard/` and related dashboard paths: session-authenticated staff UI.
  `/admin/` is the separate Django admin.
- `/api/farmers/`, `/api/businesses/`, `/api/logistics/`: role-specific JSON
  APIs. Their routes are in each app's `api_urls.py`.
- `/api/register/` and `/api/verify-code/`: legacy aliases for farmer
  registration and verification.

Staff are Django `auth_user` accounts; application users are separate rows in
`USERS`. Farmer JWT handling is in [farmers/authentication.py](farmers/authentication.py)
and [farmers/tokens.py](farmers/tokens.py). Buyer and logistics role checks,
login, profiles, refresh, and logout are in
[shared/account_api.py](shared/account_api.py). Access tokens last 15 minutes;
refresh tokens last seven days and rotate. Refresh revocations use
`FARMER_REVOKED_REFRESH_TOKENS`, including for the shared account flows.

[dashboard/permissions.py](dashboard/permissions.py) enforces staff roles.
Superusers have access; importantly, a staff account with no groups is also
granted full dashboard access by the current policy. POST forms use CSRF
protection. Consult the admin guide before assigning roles.

## Key workflows

### Registration, verification and documents

Farmer registration is validated in
[farmers/serializers.py](farmers/serializers.py) and saved transactionally by
[farmers/registration.py](farmers/registration.py). It creates a user,
personal and farm addresses, a farm, a phone, document references, and a
pending verification request. Buyer and logistics registration live in their
respective `serializers.py` and `views.py` and create an account request.
Documents are URLs, not uploaded files.

Staff review requests, issue a one-time code, and record mailing. Codes are
hashed, expire 14 days after issue, and are consumed on use. Farmer review and
document requests are implemented in [farmers/workflows.py](farmers/workflows.py);
buyer/logistics verification is in
[shared/code_workflows.py](shared/code_workflows.py). The unified dashboard
queue is in [dashboard/verification_views.py](dashboard/verification_views.py).
Recovery codes grant farmer API access; see the farmer API reference before
altering this behavior. These endpoints currently lack rate limiting.

### Farms and marketplace

[farmers/marketplace.py](farmers/marketplace.py) implements owner-scoped farms,
crops, listings and order views. Farm address updates create a new address so
existing pickup addresses are not silently changed. A listing may create a crop
and calendar or reference an existing owned crop. Stock belongs to the crop and
is shared by its listings.

[businesses/commerce.py](businesses/commerce.py) selects available listings
and creates single-item reservations in a transaction. It locks the listing
and crop, checks stock, stores the quoted price, and reduces unreserved stock.
Cancellation restores stock if the order is not already assigned to a trip.
There is currently no idempotency key: blindly retrying a create can make
another order.

[logistics/operations.py](logistics/operations.py) scopes vehicles and
assignments to the manager's company, checks vehicle capacity, and progresses
trips from planned to in transit to completed. Completing a trip updates its
reservations. Assignment is explicit; there is no automatic routing or partial
delivery.

Verified buyers and logistics managers can send farmer messages via
[shared/farmer_messages.py](shared/farmer_messages.py). Farmers have an inbox;
there are no replies, moderation, notifications or rate limits.

### Dashboard and audit

[dashboard/views.py](dashboard/views.py), [dashboard/farmer_views.py](dashboard/farmer_views.py),
[dashboard/account_views.py](dashboard/account_views.py), and
[dashboard/services.py](dashboard/services.py) implement lists, details,
filtering, reports and related display logic. [dashboard/workflows.py](dashboard/workflows.py)
handles supported status changes. Templates are under
[dashboard/templates/dashboard/](dashboard/templates/dashboard/); the
auto-applying dashboard filters are in
[dashboard/static/dashboard/filters.js](dashboard/static/dashboard/filters.js).

Staff workflows record audit events through [shared/audit.py](shared/audit.py)
and dedicated farmer audit models. The legacy `_log_audit_change` helper
silently suppresses exceptions; `log_staff_audit_change` does not. Audit
snapshots can contain personal details and need appropriate access and retention.

### Local simulators and Region III picker

[dashboard/simulator.py](dashboard/simulator.py) provides farmer, buyer and
logistics test pages and the map endpoints. Access requires `DEBUG=True`,
`ENABLE_LOCAL_SIMULATOR=true`, a loopback client and PostgreSQL host, no
forwarded-client header, and dashboard-management permission. It is intentionally
not available on Render. Simulator actions write to the connected **local**
database; farmer simulation can act on a selected farmer without their password.

The interface is [simulator.html](dashboard/templates/dashboard/simulator.html)
and [simulator.js](dashboard/static/dashboard/simulator.js). The picker uses
MapLibre, bundled locality/boundary data and locally hosted tiles. It validates
new simulator addresses and requires a confirmed pin; existing addresses and
public API rules are not automatically changed. Boundary lookup can be ambiguous,
and source boundaries may be inaccurate or outdated, especially near borders.
Verify coordinates and postal codes independently. Angeles and Olongapo are
independent cities grouped geographically for the current address model.

Run `npm ci` locally and provide
`local_map_data/philippines.mbtiles` for the map. This approximately 490 MB file
and `node_modules/` are ignored by Git. The map uses OpenStreetMap Shortbread
tiles from [BBBike](https://data.bbbike.org/osm/mbtiles/region/asia/philippines/);
obtain the Philippines MBTiles Shortbread archive, extract the MBTiles file at
that path, and retain the displayed source attributions. Locality polygons and
font licenses are under [dashboard/static/dashboard/](dashboard/static/dashboard/).

## Database map

The core schema is PostgreSQL. Quoted uppercase table names are intentional;
use the exact names when writing SQL.

| Area | Tables and relationships |
| --- | --- |
| Identity and contact | `USERS` references `ADDRESSES`; `PHONE_NUMBERS` and `EMAIL_ADDRESSES` reference users. Django staff accounts, groups, permissions and sessions use separate lowercase Django tables. |
| Shared data | `ENUMERATED_VALUES` stores type, value and ordering. `ELECTRONIC_DOCUMENTS` reference users and optionally vehicles. `AUDIT_LOGS` record changes and may reference users and staff. |
| Farmers | `FARMS` reference users and addresses; `CROPS` reference farms and crop types; `CROP_CALENDARS` reference crops and pickup addresses; `MARKETPLACE_LISTINGS` reference crops and calendars. |
| Verification | `FARMER_CODE_REQUESTS`, `ACCOUNT_CODE_REQUESTS`, `FARMER_DOCUMENT_REQUESTS`, `FARMER_ADMIN_AUDIT_EVENTS`, and `FARMER_REVOKED_REFRESH_TOKENS` record workflow and token state. `FARMER_MESSAGES` connects senders and farmer recipients. |
| Buyers and orders | `BULK_BUYERS` reference a user and address. `ORDERS` reference buyers; `ORDER_ITEMS` reference orders and calendars. `businesses_orderreservation` links one order to its crop and optional pickup/destination addresses. |
| Logistics | `LOGISTICS_COMPANIES` reference a manager and address; `VEHICLES` reference a manager/company. `DELIVERY_TRIPS`, `TRIP_MANIFESTS`, `VEHICLE_STATUS_HISTORY` and `logistics_deliveryassignment` capture delivery work. An assignment has one order and may belong to a trip. |

Model definitions are in [shared/models.py](shared/models.py),
[farmers/models.py](farmers/models.py), [businesses/models.py](businesses/models.py)
and [logistics/models.py](logistics/models.py). Several historical fields and
foreign keys are nullable; deletions frequently use soft-delete timestamps.
The ORM's `on_delete` behavior and database-level foreign-key actions are not
interchangeable when executing raw SQL.

### Render schema review and limits

The supplied schema-only export contained 39 tables. A comparison against the
current Django models found all 35 registered managed model tables and their
columns; 283 model column types and nullability settings matched the export.
The export also contains database indexes and foreign keys, including unique
order links for reservations and delivery assignments.

This was a review of a **snapshot**, not a connection to the live server. It
did not inspect application rows, migration-history contents, query plans,
table sizes, index usage, locks, backups, privileges, or runtime load. Therefore
it cannot establish that data is clean, migrations are recorded correctly,
backups restore successfully, or any particular query is slow.

On 18 November 2026, `manage.py check` succeeded, model migration detection
reported no changes, and 186 project tests passed against an isolated,
preinitialized PostgreSQL test database. The migration-history consistency check
against the default local database could not run without its password; it was
not a check of Render's migration history.

## Database improvement backlog

These are recommendations, not changes made to Render. Check existing data,
take a verified backup, test migrations on a production-like copy, and plan
locking/rollback before enforcing new constraints or indexes.

### Higher priority

1. **Make fresh setup migration-driven.** The historical tables originate in
   [20260930_local_dev_schema.sql](database_migrations/20260930_local_dev_schema.sql),
   outside ordinary Django table creation. On an empty database `migrate` alone
   can fail at the logistics rename. Design and test a migration baseline that
   supports both fresh and existing installations without recreating tables.
   Do not edit already-applied migrations casually or use `--fake` as a shortcut.
2. **Protect numeric and state invariants in the database.** The exported
   `CROPS` table permits negative stock/prices, and several statuses use integer
   or string fields without corresponding database checks. API serializers
   validate some inputs, but imports or other write paths can bypass them.
   Decide which values and nulls are valid, identify existing violations with
   aggregate-only checks, then add staged `CheckConstraint` migrations.
3. **Make enum identifiers unambiguous.** `ENUMERATED_VALUES` uniquely
   constrains `(type, value)` but not `(type, ordering)`; lookup is
   case-insensitive while that uniqueness is case-sensitive. Multiple values
   could therefore represent the same stored number, or differ only by case.
   Audit duplicates, establish canonical codes and case rules, and add suitable
   uniqueness constraints after compatibility review. See
   [shared/models.py](shared/models.py) and
   [shared/registration.py](shared/registration.py).
4. **Clarify phone identity and lookup.** Verification and recovery search
   `PHONE_NUMBERS.mobile_number`, while the export has an index on `user_id`
   but no index on `mobile_number`. Phone formatting permits multiple textual
   forms and the schema does not enforce a uniqueness policy. Decide whether
   numbers can be shared or reused, normalize them safely, audit duplicates,
   and evaluate an index or conditional uniqueness appropriate to that policy.
5. **Replace region strings masquerading as coordinates.**
   [farmers/registration.py](farmers/registration.py) falls back to region text
   for `gps_coordinates` if coordinates are absent. The column is a nullable
   string, so it cannot enforce coordinate validity. Preserve and classify legacy
   data before migrating to validated latitude/longitude fields; do not infer
   exact coordinates from region names.

### Next

6. **Bound list queries and remove avoidable per-order queries.**
   [businesses/commerce.py](businesses/commerce.py) returns full listing/order
   lists; `order_data()` looks up each delivery assignment and accesses each
   reservation. Prefetch related data and introduce pagination with an explicit
   API compatibility plan. The farmer inbox is also unpaginated.
7. **Measure queue and search indexes.** Verification queues filter by status
   and order by request time, but the exported request-table indexes are mainly
   single-column foreign-key indexes. Consider composite indexes only after
   checking representative `EXPLAIN` plans and write overhead. Likewise,
   measure phone, listing and audit queries before adding indexes.
8. **Improve order reliability.** Add a client-supplied idempotency key with a
   database uniqueness rule for order creation. Keep the existing transaction
   and row-locking strategy, and test concurrent ordering, retries and
   cancellation. Decide how existing legacy orders should appear.
9. **Make retention and audit failures observable.** Expired revoked tokens
   are cleaned when a token is blacklisted, not on a schedule; consider an
   indexed expiry and a scheduled cleanup. Define retention for messages,
   documents and audit records. Replace silent audit failures with explicit
   logging or transaction-aware failure handling without logging secrets.
10. **Harden deployment configuration.** `DEBUG` defaults to true and
    `SECRET_KEY` has a development fallback in
    [settings.py](fth_backend/settings.py). Use a unique secret, set
    `DEBUG=False`, configure hosts, HTTPS/cookie security, static-file serving,
    monitoring and tested backups. Verification and messaging need abuse
    protection before relying on them in production.

## Database setup and migrations

`DATABASE_URL` takes precedence over the `POSTGRES_DB`, `POSTGRES_USER`,
`POSTGRES_PASSWORD`, `POSTGRES_HOST`, and `POSTGRES_PORT` environment variables.
Provide credentials through environment/secret management, never Git.

For a **new, empty application schema**, the historical SQL script must run
before `python manage.py migrate`. It creates schema only; the separate local
seed contains test records and must not be used on production. Migrations add
the newer tables, fields, roles and enum values. If application tables already
exist, do not rerun the fresh script: back up and inspect the schema and
migration history first. A failed migration can leave earlier Django migrations
recorded; do not delete those records or fake a migration without investigation.

The local `seed_users` and `seed_farms` management commands deliberately reject
non-local database hosts. Their reset options delete test records; use them only
when their exact scope is understood.

## Running and testing

Use the project's Python environment and dependencies in `requirements.txt`;
`requirements-dev.txt` adds development tools. Configure PostgreSQL privately,
then run `python manage.py migrate` and `python manage.py runserver` locally.
Create a staff superuser with `python manage.py createsuperuser` if necessary.
For production, collect static files during the build as described in the
[dashboard admin guide](dashboard/ADMIN_GUIDE.md); WhiteNoise serves them.

Typical checks:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test farmers businesses logistics shared.tests dashboard
python -m ruff check .
```

Database-backed integration tests marked by `FTH_DATABASE_TESTS=1` need a
**disposable**, separately preinitialized PostgreSQL test database containing
the historical schema; use `--keepdb` only with that test database. Never point
test setup or the local seed at Render. Tests cover permissions, registration,
verification, marketplace, orders, deliveries, dashboard and Region III logic;
passing tests do not establish production data quality or performance.
