# Farm to Home backend: system architecture

> **Living document.** This describes the system as it is *now*. Every change to
> code, schema, configuration or endpoints must update the affected section here
> and add an entry to [CHANGELOG.md](CHANGELOG.md) in the same piece of work.
>
> **Documented state:** branch `super-fth`, marketplace redesign tickets 01–13, 15 and 17–24 (2026-12-15).
> **Last updated:** 2026-12-24.
>
> **Server branch:** `fth-web-v3` (from 2026-12-18). It holds everything from
> `ui-refresh`, and the server deploys from it.

Related references (more detail, not repeated here):
[WALKTHROUGH.md](WALKTHROUGH.md) (guided tour and change recipes),
[API_GUIDE.md](../API_GUIDE.md) (every endpoint: auth, request, response, errors),
[farmers/MOBILE_API_CHANGELOG.md](../farmers/MOBILE_API_CHANGELOG.md)
(every API change the mobile apps must know about, dated, with the app change
needed),
[dashboard/ADMIN_GUIDE.md](../dashboard/ADMIN_GUIDE.md) (staff operations),
[CODEBASE_GUIDE.md](../CODEBASE_GUIDE.md) (database review and backlog),
[GLOSSARY.md](../GLOSSARY.md) (domain terms), [adr/](adr/) (design decisions) and
[user-flows/](user-flows/) (one Mermaid user-flow diagram per module; kept by
ticket 35, so update the matching diagram when a flow changes).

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
10. [Buyer domain: marketplace, orders and payments](#10-buyer-domain-marketplace-and-orders)
11. [Mover domain: vehicles, Drivers, Open Deliveries, trips](#11-mover-domain)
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
| **Buyer** | `USERS` row, role `Bulk_Buyer`, plus a Business in `BULK_BUYERS` | Mobile app and buyer web portal |
| **Mover Manager** | `USERS` row, role `Mover_Manager`, plus one Mover in `MOVERS` | Mobile app and the Mover web portal |
| **Staff** | Django `auth_user` (separate from `USERS`) | Server-rendered dashboard at `/dashboard/` and Django admin |

Core flow:

```mermaid
flowchart LR
    F[Farmer] -- registers + documents --> S[Staff dashboard]
    B[Buyer] -- registers + documents --> S
    L[Mover Manager] -- registers + documents --> S
    S -- approve, issue code, mail code --> F & B & L
    F -- farms / crops / listings --> M[(Marketplace)]
    B -- v3: propose at an Agreed Price --> O[Order]
    F -- accept + Pickup Date / decline --> O
    O -- Accepted, Mover carries --> OD[Open Delivery]
    L -- choose, Trip, Picked Up, Arrived --> OD
    B -- on receipt: pay (GCash via Xendit) or report a problem --> P[Payment]
    P -- completes the Order; Payouts --> F & L
    B -- v1/v2: reserve stock --> M
    M -- order + optional Mover --> A[Delivery assignment]
    L -- vehicles, trips --> A
    A -- trip completed --> D[Reservation delivered]
    F <-- conversations --> B
    B <-- conversations --> L
    F <-- conversations --> L
```

There are two order flows. v1/v2 Orders are **reservations at the Listing
price** that hold stock at once, with no payment. v3 Orders are **proposals at
an Agreed Price** that the Farmer accepts or declines; stock is held only on
acceptance, and a Delivery Fee from the Rate Card is added (§10). Accepted
Orders a Mover carries become **Open Deliveries** at once, which Movers choose
and put on Trips (§11). The Buyer pays on receipt (ADR 0005): once the Order
has Arrived, or once a Buyer Pickup is collected, they pay the whole amount to
Farm to Home through GCash (Xendit). The Payment completes the Order, and Farm
to Home sends the Farmer's **Payout** and the Delivery Fee to whoever carried
it. Payments run against the Xendit
**sandbox** only until `PAYMENTS_LIVE_MODE` is set. In development,
`PAYMENTS_GATEWAY=fake` swaps Xendit for **Fake GCash**: a checkout page
served by this backend, with a QR code to scan with a phone (§12). Order
updates can be texted (two-way SMS through one port, ADR 0008, §12 "SMS");
there is no push notification, and Staff mail verification codes by hand.

## 2. Technology stack

| Layer | Choice |
|---|---|
| Language/runtime | Python 3.14 |
| Framework | Django 6.1.1, Django REST Framework 3.18.1 |
| Auth tokens | djangorestframework-simplejwt 5.5.1, with custom revocation (the simplejwt blacklist app is not installed) |
| Database | PostgreSQL only, via psycopg2. `DATABASE_URL` must be PostgreSQL. |
| Object storage | Cloudflare R2 through boto3 (S3 API) |
| Static files | WhiteNoise (`CompressedManifestStaticFilesStorage`: fingerprinted names; see "Static files" under Deployment) |
| App server | gunicorn (Render) |
| Maps | MapLibre GL 5.11 (npm) and OpenStreetMap Shortbread MBTiles served locally |
| Road distance | Hosted OpenRouteService directions and matrix APIs (driving-car), then OSRM `route` and `table` (by default the public server) when it has no key or is down; both called with `urllib` ([shared/routing.py](../shared/routing.py), ADR 0003, ADR 0006, ADR 0007) |
| PDF | ReportLab 5.1.3, for the printable code letter ([shared/code_letter.py](../shared/code_letter.py), capstone ticket 45) |
| Encryption | `cryptography` Fernet, for the kept copy of issued Verification Codes ([shared/code_vault.py](../shared/code_vault.py), ADR 0011) |
| Payments | Xendit (GCash e-wallet charges, Payouts API v2), called with `urllib` from [payments/xendit.py](../payments/xendit.py) only (ADR 0002) |
| Lint | Ruff ([pyproject.toml](../pyproject.toml)) |

## 3. Runtime topology and configuration

```mermaid
flowchart LR
    Client[Mobile app / browser] -->|HTTPS| Render[Render web service<br/>gunicorn + Django + WhiteNoise]
    Render --> PG[(PostgreSQL)]
    Render -->|presign, HEAD, copy, delete| R2[(Cloudflare R2 bucket)]
    Render -->|road distance, cached 7 days| ORS[OpenRouteService]
    Render -->|charges, Payouts| X[Xendit]
    X -->|webhook /api/payments/xendit/webhook/| Render
    Client -->|GCash checkout page| X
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
| `REFERENCE_PRICE_OLD_AFTER_DAYS` | settings, [farmers/reference_prices.py](../farmers/reference_prices.py) | Default `14`. A Reference Price observed more than this many days ago is shown to Farmers as old (capstone ticket 03). |
| `MESSAGE_UNSEND_MINUTES` | settings, [shared/unsend.py](../shared/unsend.py) | Default `15`. How long after sending a chat message its sender may still unsend it (capstone ticket 36). |
| `CACHE_BACKEND` | settings | Default: database cache (table `fth_cache`). `locmem` gives per-process memory. |
| `API_GZIP` | settings, [shared/middleware.py](../shared/middleware.py) | Default on. JSON answers under `/api/` of 1 KB or more are gzipped for requests that send `Accept-Encoding: gzip` (performance ticket 08; "Other defaults" below). `off`/`false`/`0` turns it off without a code change, for example if an app mishandles compressed answers. |
| `THROTTLE_*` | settings | Override individual rate limits (§18) |
| `DATABASE_URL` | settings | Takes precedence. Must be PostgreSQL. |
| `POSTGRES_DB/USER/PASSWORD/HOST/PORT` | settings | Used when `DATABASE_URL` is unset. Default DB `fth_local_test_env`. |
| `DB_CONN_MAX_AGE` | settings (`CONN_MAX_AGE`) | Default `60`. Seconds a worker keeps its database connection open between requests (performance ticket 07), for `DATABASE_URL` and the `POSTGRES_*` settings alike; `CONN_HEALTH_CHECKS` is always on, so a connection the database dropped (restart, failover) is replaced at the start of the next request. `0` closes it after every request, as before 2026-12-24: set it in Render to undo, no code change. Anything but a whole number stops startup. Each gunicorn worker thread holds at most one connection, so keep workers × threads, plus one per running cron job and a few for `migrate` and shells, under the PostgreSQL plan's connection limit (see "Deployment (Render)"). |
| `ENABLE_LOCAL_SIMULATOR` | settings | `true` enables the loopback-only simulator |
| `ENABLE_LIVE_SIMULATOR` | settings | `true` enables the simulator on a deployed server |
| `ENABLE_MOCK_BUYERS` | settings | `true` enables the farmer mock-buyer feature |
| `CONTACT_PHONE`, `CONTACT_EMAIL` | settings, [shared/account_pages.py](../shared/account_pages.py) | How people reach Farm to Home, shown as tap-to-call and mail links under "Trouble signing in?" on the Farmer, Buyer and Mover sign-in pages. Both default to empty; then the page only says to get in touch. **Set them in production.** |
| `CODE_ENCRYPTION_KEY` | settings, [shared/code_vault.py](../shared/code_vault.py) | **Secret.** A Fernet key that encrypts the copy of each issued Verification Code, so Staff who issue codes can see it again and print its letter while it works (capstone ticket 45, ADR 0011). Make one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Empty (default) or not a valid key: no copy is kept and a code is shown once, as before (a WARNING is logged for an invalid key). Changing it hides codes already issued; reissue them. Not needed on the cron jobs. |
| `CODE_LETTER_CONTACT_PHONE`, `CODE_LETTER_CONTACT_EMAIL`, `CODE_LETTER_CONTACT_ADDRESS` | settings, [shared/code_requests.py](../shared/code_requests.py) (`letter_for`) | The help lines at the foot of a printed code letter (ticket 45). Phone and email default to `CONTACT_PHONE` and `CONTACT_EMAIL`; the address has no default. An empty one is left out of the letter; nothing is made up. |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`, `R2_ENDPOINT_URL` | [farmers/r2.py](../farmers/r2.py) | If any is missing, R2 features return 503 |
| `EMAIL_HOST` | settings | Turns on SMTP for the `default` mailer. Without it email is printed to the console and `check --deploy` reports mail.E001. |
| `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_TIMEOUT` | settings | SMTP options; defaults 587, empty, empty, on, 10 s |
| `DEFAULT_FROM_EMAIL` | settings | Sender address. Default `Farm to Home <no-reply@farmtohome.invalid>`; set a real one. |
| `NOTIFICATION_CHANNELS` | settings | Comma-separated channel classes (§12). Default `shared.notifications.EmailChannel,shared.sms_notifications.SmsChannel,shared.push.PushChannel` (SMS since capstone ticket 15, push since ticket 35). |
| `SMS_INBOUND_TOKEN` | settings, [shared/sms_inbound.py](../shared/sms_inbound.py) | The shared token the SMS provider sends in the `X-SMS-Token` header to `POST /api/sms/inbound/` (compared in constant time). Empty (default): every inbound text is refused (401). Set it with the provider (ticket 21). |
| `SMS_KEYWORD` | settings, [shared/sms_parser.py](../shared/sms_parser.py) | Optional service keyword before a command (`FTH LIST …` = `LIST …`), any case; default `FTH`; empty means none. A shared provider number may deliver a text only if it starts with it. |
| `SMS_TEXTS_PER_HOUR` | settings, [shared/sms_inbound.py](../shared/sms_inbound.py) | Inbound texts one phone may send in an hour (default 30); more are logged and ignored, with no reply. |
| `SMS_PROVIDER` | settings, [shared/sms.py](../shared/sms.py) | The SMS provider (ADR 0008). `fake` ([shared/fake_sms.py](../shared/fake_sms.py)) sends nothing and records every text; it is the default with `DEBUG` on and under `manage.py test`. Empty, the production default until a provider is chosen (ticket 20), turns SMS off: texts are skipped and logged, never an error. While it is `fake`, the Staff SMS tester (§13, ticket 29) works with `DEBUG` on or off; any other value hides it (404). |
| `SMS_PROVIDER` | settings, [shared/sms.py](../shared/sms.py) | The SMS provider (ADR 0008). `fake` ([shared/fake_sms.py](../shared/fake_sms.py)) sends nothing and records every text; it is the default with `DEBUG` on and under `manage.py test`. Empty, the production default until a provider is chosen (ticket 20), turns SMS off: texts are skipped and logged, never an error. |
| `PUSH_PROVIDER` | settings, [shared/push.py](../shared/push.py) | The push provider (ADR 0010). `fake` ([shared/fake_push.py](../shared/fake_push.py)) sends nothing and records every push; it is the default with `DEBUG` on and under `manage.py test`. `fcm`, the production default, sends through Firebase Cloud Messaging once a service account is set; until then push is off. Empty turns push off. Off, pushes are skipped and logged, never an error. |
| `FCM_SERVICE_ACCOUNT_JSON` | settings, [shared/fcm.py](../shared/fcm.py) | **Secret.** The Firebase service account key (the JSON file Firebase gives, pasted whole) for push (capstone tickets 35, 38). Empty (default): push is off. Unreadable, or lacking `project_id`, `private_key` or `client_email`: push is off with a WARNING. Needs the `cryptography` library (not in requirements.txt yet, ADR 0010). Set it on the web service and the Order deadlines cron job. |
| `FCM_SERVICE_ACCOUNT_FILE` | settings, [shared/fcm.py](../shared/fcm.py) | Instead of the JSON: the path of that file, such as a Render secret file `/etc/secrets/fcm-service-account.json`. Used only when `FCM_SERVICE_ACCOUNT_JSON` is empty. |
| `ROUTING_PROVIDERS` | settings, [shared/routing.py](../shared/routing.py) | Road-distance sources, asked in this order (ADR 0006). Default `openrouteservice,osrm`. A source with no key or URL, or one that is down or refusing, is skipped. If none is configured, Delivery quotes and proposals return 503 "Road distance is not configured."; Buyer Pickup still works. |
| `OPENROUTESERVICE_API_KEY` | settings, [shared/routing.py](../shared/routing.py) | Turns on OpenRouteService, the first road-distance source. Free key at openrouteservice.org. Without it, OSRM is used. |
| `OPENROUTESERVICE_URL` | settings | Optional. Default `https://api.openrouteservice.org/v2/directions/driving-car`. |
| `OPENROUTESERVICE_MATRIX_URL` | settings, [shared/routing.py](../shared/routing.py) | Optional. The travel-time matrix for the Suggested Stop Order (ADR 0007). Default `https://api.openrouteservice.org/v2/matrix/driving-car`. The demo points it at its stand-in. |
| `OSRM_URL` | settings, [shared/routing.py](../shared/routing.py) | The OSRM server, the second road-distance source. Default `https://router.project-osrm.org`, the public server (fair use); empty turns OSRM off; empty by default under `manage.py test`. Point it at a self-hosted OSRM when traffic grows. |
| `XENDIT_SECRET_KEY` | settings, [payments/gateway.py](../payments/gateway.py) | **Required for Payments and Payouts.** Without it `pay/` returns 503 and Payouts stay pending. Use a test key (`xnd_development_…`). |
| `XENDIT_CALLBACK_TOKEN` | settings, [payments/xendit.py](../payments/xendit.py) | The "Verification token" from Xendit Dashboard → Settings → Webhooks. Without it every webhook is refused (401). |
| `XENDIT_API_URL` | settings | Default `https://api.xendit.co` |
| `PAYMENTS_GATEWAY` | settings, [payments/gateway.py](../payments/gateway.py) | Default `xendit`. `fake` uses **Fake GCash** ([payments/fake_gcash.py](../payments/fake_gcash.py)): no Xendit key needed, no money moves, Buyers pay on a page with a QR code. Refused (503) unless `DEBUG` is on. |
| `PAYMENTS_LIVE_MODE` | settings | Default off (`1`/`true`/`yes` turn it on). While off, any key that is not a test key is refused, so no real money moves. Turn it on only after the legal opinion (ticket 16). |
| `PAYMENT_RETURN_URL` | settings, [payments/views.py](../payments/views.py) | Where the gateway sends the Buyer after paying; default the Buyer web dashboard. `?payment=success&order=<id>` (or `payment=failed`) is appended. |
| `LOG_LEVEL` | settings `LOGGING` | Level for the project's own loggers and Django's: default `INFO` (`CRITICAL` under `manage.py test`, so expected failures stay quiet; `assertLogs` still sees them). Other libraries log from `WARNING` up. |
| `STAFF_ALERT_EMAILS` | settings, [movers/releases.py](../movers/releases.py) | Comma-separated Staff addresses emailed about Open Deliveries no Mover has chosen for 48 hours and about harvests short of their Preorders ([businesses/order_flow.py](../businesses/order_flow.py)). Empty (default): dashboard only. |

For local development, settings read a git-ignored `.env` file in the repo
root. Real environment variables always take precedence over it.

Other defaults:

- **`REST_FRAMEWORK`** defaults are deny-by-default: no authentication classes
  and `IsAuthenticated`. A view that forgets to declare its classes therefore
  rejects everyone. Every real view declares its own.
- **Cache:** the database cache `fth_cache`, shared by all workers. It is
  created by migration `api.0019`. It holds rate-limit counters and road
  distances (7 days per pair of map pins). Tests use in-memory caching.
- **Middleware:** `shared.middleware.DeprecatedLogisticsApiMiddleware` adds
  `Deprecation: true` and a `Link: </api/movers/…>; rel="successor-version"`
  header to every response under the deprecated `/api/logistics/` prefix.
- **Compression** (performance ticket 08): `shared.middleware.ApiGZipMiddleware`,
  second in `MIDDLEWARE` (after `SecurityMiddleware`, so it sees each answer
  last), gzips an answer only when all hold: the path is under `/api/`; it
  is `application/json`, whole (not streamed or a file) and at least 1 KB;
  it has no `Content-Encoding` yet; the request sends `Accept-Encoding:
  gzip` with q > 0 and no session cookie. It then sets `Content-Encoding:
  gzip`, the new `Content-Length`, and weakens a strong `ETag`; every
  answer it could have compressed gets `Vary: Accept-Encoding`. HTML is
  never compressed (portal and dashboard pages carry CSRF tokens: BREACH),
  nor are the session-authenticated Staff routes under `/api/farmers/admin/`;
  the app's Bearer-token calls can't be made by another site. Like Django's
  `GZipMiddleware` it adds up to 100 random bytes to each gzip header.
  Static files are WhiteNoise's own (precompressed at `collectstatic`). The
  Xendit webhook and SMS inbound answers are tiny, so they stay plain. A
  Farmer's `notifications/` of 3,561 items: 544 KB → 22 KB, no measurable
  time added. `API_GZIP=off` turns it off. Whether Render's edge also
  compresses no longer matters: an answer that already has a
  `Content-Encoding` is passed on as it is, so the survey's `curl` check
  for the owner (§3.2) is not needed; after this deploy it shows
  `Content-Encoding: gzip` either way.
- **When `DEBUG` is off:** secure session and CSRF cookies, an HTTPS redirect,
  HSTS, and `X-Forwarded-Proto` is trusted. Always: `X_FRAME_OPTIONS=DENY` and
  HTTP-only session cookies.
- **Logging** (ops-safety ticket 01): `LOGGING` sends every log line to
  stderr as `time LEVEL logger: message`, where Render collects it (no paid
  log service). The app loggers (`businesses`, `dashboard`, `farmers`,
  `fth_backend`, `movers`, `payments`, `shared`, `tools`) and `django` log at
  `LOG_LEVEL`; other libraries at `WARNING`. This covers notification-channel
  and Staff-email failures (`shared.notifications`), gateway and Payout
  failures (`payments.*`), storage errors, failed deadline sweeps and failed
  health checks, and Django's own request errors (500 tracebacks, which
  before reached the console only with `DEBUG` on). Log lines name records by
  id, not by phone number, email, address or secret. No error emails: `ADMINS`
  is not set.
- **Health check:** `GET /` ([shared/views.py](../shared/views.py) `index`,
  unauthenticated) runs `SELECT 1` and one cache read, so it checks the
  database and the `fth_cache` table. `200 {"message": "FTH API is
  running."}` when both work, otherwise `503 {"message": "FTH API is
  unavailable."}` with the cause only in the log (`shared.views`).
- Email uses SMTP when `EMAIL_HOST` is set (Django 6.1 `MAILERS`), otherwise the console backend.
- `TIME_ZONE` is `Asia/Manila` (`USE_TZ` on), since 2026-12-18. Datetimes
  are still stored in UTC; "today" (`timezone.localdate()`) and every day
  boundary turn over at Manila midnight: "Pickup Date not in the past",
  the late-release and late-withdrawal Strike cut-offs, the Pickup Date
  offer to the Buyer, the uncollected Buyer Pickup lapse and the growth
  photo's "not in the future" check. Serializer timestamps now carry
  `+08:00`; values a view passes straight from the database still end in `Z`. The
  portals' JavaScript counts days in Manila too (`fthFormat.today`).

### Deployment (Render)

Build: install requirements, `collectstatic --noinput` (required, see
"Static files" below), then `npm ci && python manage.py
prepare_simulator_assets`. The last command downloads about 374 MB and installs
about 490 MB of tiles.

The deploy is written down in [render.yaml](../render.yaml), a Render
Blueprint (since 2026-12-18). Until the owner connects it (below), the live
services are still the ones configured by hand in the Render dashboard, and
render.yaml changes nothing on Render. It describes:

| Service | Type | Commands |
|---|---|---|
| web | `web`, `runtime: python` | build `pip install -r requirements.txt && python manage.py collectstatic --noinput && npm ci && python manage.py prepare_simulator_assets`; pre-deploy `python manage.py migrate --noinput`; start `gunicorn fth_backend.wsgi:application`; health check `/` |
| Order deadlines | `cron`, `*/15 * * * *` | build `pip install -r requirements.txt`; run `python manage.py process_order_deadlines` |
| Daily maintenance | `cron`, `0 19 * * *` (03:00 Manila; Render schedules in UTC) | build `pip install -r requirements.txt`; run `python manage.py run_daily_maintenance` |

Every environment variable in it is `sync: false`: Render asks for the value
once, when the Blueprint is first created, and ignores it on later syncs; the
public repository never holds a value. Each cron job lists only what its
command reads (database, `SECRET_KEY`, and Xendit and email for the deadline
job, R2 for the daily one). `tools/test_deploy_config.py` checks the file
parses, the commands and schedules above, that every management command it
names exists, and that no variable carries a value.

**Owner to fill** (marked `OWNER` in the file): each service's `name` (the
exact name of the existing hand-made service), `plan` and `region` (not
stated anywhere in the docs; Render's defaults for a new service are
`0.5c-512mb` and `oregon`), `PYTHON_VERSION` (fully qualified, e.g. `3.14.x`),
and a check that the start command and the daily job's time match the
dashboard. `preDeployCommand` needs a paid instance type.

**Adopting the Blueprint without breaking the hand-made services:**

1. In the dashboard, note each existing service's exact name, plan, region,
   build, pre-deploy and start commands, cron schedules and environment
   variable names. (Render can also generate a Blueprint from the selected
   services, without values, to compare against.)
2. Put those names, plans and regions into render.yaml and make any command
   or schedule that differs agree with the documented one on purpose, in a
   reviewed commit. A name that matches an existing service makes Render
   apply the file to that service; a name that matches nothing creates a
   **new** service, so a second deadline job would run beside the old one.
3. Back up the database. In Render, create the Blueprint from the repository
   and branch (`fth-web-v3`, the server branch), and read the plan it shows before applying: it must list
   updates to the three existing services and no new service. Cancel if it
   creates anything.
4. When prompted for `sync: false` values, existing services keep their
   current variables (Render preserves variables a Blueprint omits, and
   ignores `sync: false` ones on an existing service); fill only those the
   prompt requires.
5. After the first sync, check a deploy log (build, migrate, start), the next
   run of each cron job, and the site. From then on, change build, start or
   schedule in render.yaml, not in the dashboard: a sync overwrites dashboard
   edits. Auto Sync can be turned off in the Blueprint's settings to apply
   changes by hand.
6. Don't manage the same service from two Blueprints, and don't delete a
   Blueprint-managed service by hand (the next sync recreates it).

**Database connections** (performance ticket 07): each web process keeps
its connection open for `DB_CONN_MAX_AGE` seconds (default 60) instead of
opening one per request (locally 27 ms each; on Render the database is on
another host, so more). The connections held at once are at most
`WEB_CONCURRENCY` (gunicorn workers; 1 when unset) × threads per worker
(1 for the default sync worker), plus one per cron job while it runs, plus
`migrate` and any `manage.py shell` during a deploy. During a deploy the old
and the new instance both run for a moment, so count the web service twice.
Example: 3 workers × 1 thread × 2 instances + 2 cron jobs + 2 spare = 10.
Keep that under the PostgreSQL plan's connection limit (shown on the
database's Render page; PostgreSQL also keeps a few for superusers). Ticket
09 (workers and threads) must redo this sum. To undo, set `DB_CONN_MAX_AGE=0`.

Required on Render:

- `SECRET_KEY` and `ALLOWED_HOSTS`.
- `CSRF_TRUSTED_ORIGINS` for the web portals and the dashboard.
- Run `python manage.py migrate` on every deploy. Among other things, it creates
  the rate-limit cache table.
- Once, after deploying capstone ticket 30: `python manage.py
  repair_calendar_pickup_addresses --dry-run`, then, if it counts any,
  `python manage.py repair_calendar_pickup_addresses --apply` (§20 item 28).
- Before the first deploy with deny-by-default Staff access (§13
  "Permissions"), run `python manage.py list_ungrouped_staff` and put every
  listed account in a group.
- A daily cron job running `python manage.py run_daily_maintenance`.
- A cron job **every 15 minutes** running
  `python manage.py process_order_deadlines` (payment reminders and overdue
  Payments, unchosen Deliveries, uncollected Buyer Pickups, Payouts and the
  day-3 Ratings Due reminder, §16; the daily job is not frequent enough).
- Road distance for Delivery Fees: nothing to set when the public OSRM server is acceptable; `OPENROUTESERVICE_API_KEY` adds OpenRouteService as the first source (ADR 0006).
- `XENDIT_SECRET_KEY` (test key) and `XENDIT_CALLBACK_TOKEN` for Payments, and
  the webhook URL `https://<host>/api/payments/xendit/webhook/` registered in
  the Xendit dashboard for e-wallet and Payout callbacks.
- `STAFF_ALERT_EMAILS` for unchosen-Delivery and Preorder-shortfall alerts (optional).

#### Static files (since 2026-12-18)

- **Production** (DEBUG off) uses `whitenoise.storage.CompressedManifestStaticFilesStorage`.
  `collectstatic` writes each file twice, as `login_web.js` and
  `login_web.<12-hex hash>.js`, plus `staticfiles.json` (the manifest).
  `{% static %}` links the hashed name, which WhiteNoise serves with
  `Cache-Control: max-age=315360000, public, immutable`; a changed file gets a
  new name, so no browser keeps an old script after a deploy. A plain name
  (anything built by hand) is still served, with `max-age=60`.
- **`collectstatic` is required at build time.** Without the manifest every
  page that uses `{% static %}` fails with a 500 ("Missing staticfiles
  manifest entry"). It also fails the build if a CSS `url()` or a
  `sourceMappingURL` comment names a missing file.
- **Development** (DEBUG on, `runserver` and the demo):
  `whitenoise.runserver_nostatic` (in `INSTALLED_APPS` before
  `django.contrib.staticfiles`) stops runserver serving static files itself,
  so the WhiteNoise middleware serves them from the app folders with
  `Cache-Control: max-age=0, public` and a `Last-Modified`: the browser
  revalidates on every load and gets a `304` if nothing changed.
  `{% static %}` links plain names with DEBUG on, so no manifest is needed.
- **Tests:** `manage.py test` forces DEBUG off but has no manifest, so
  `TESTING` keeps `CompressedStaticFilesStorage`.
  `shared/test_static_files.py` checks the production setting in a
  subprocess, runs `collectstatic` with the manifest storage into a temporary
  folder (the Farmer sign-in page must link `login_web.<hash>.js`, served
  `immutable`), and checks runserver's handler sends `max-age=0` with DEBUG on.
- No script builds a `/static/...` URL by hand: icons are an inline sprite
  (`{% icon_sprite %}`, `fthLook.icon`), and the region JSON files reach the
  scripts through `data-…-url="{% static %}"` attributes. MapLibre's JS and
  CSS are served by views (`map/assets/…`, from `node_modules`), not static
  files, and carry no cache headers.

## 4. Code layout

| Path | Responsibility |
|---|---|
| [fth_backend/](../fth_backend/) | Settings, root URLconf, WSGI/ASGI |
| [shared/](../shared/) | **App label `api`** (kept for migration compatibility). Users, addresses, phones, emails, enum values, documents, audit logs, orders, Region III localities, Buyer and Mover account API, the one Code Request workflow for every role (`code_requests.py`, architecture ticket 11), Buyer and Mover Manager code redemption and new-code requests (`code_workflows.py`, with code normalisation in `verification_codes.py`), the encrypted copy of issued codes (`code_vault.py`) and the printable code letter (`code_letter.py`, ReportLab, built from plain values with no database), conversations, notifications, road distance (`routing.py`), Payout numbers (`payout_numbers.py`), the deprecated-API middleware (`middleware.py`), the shared look of the web portals (`look.py`, `templatetags/look.py`, `static/shared/look.{css,js}`, `format.js`, `icons/`, `templates/shared/frame.html`; §14), mock-buyer models, Django admin registration, seed/purge/audit/map-asset commands. |
| [farmers/](../farmers/) | Farmer models (farms, crops, calendars, listings, expenses, stage photos, code and document requests, token revocation, admin audit events), JWT tokens and auth, V1/V2 registration, R2 helper, marketplace views, Crop Stages (`crop_stages.py`), the Farmer side of v3 Orders (`orders_v3.py`: accept, decline, and carrying Farmer-delivered Orders and Buyer Pickups), workflows, mock buyers, farmer web portal. **Also declares the original dashboard permission codenames.** |
| [businesses/](../businesses/) | Businesses (`BULK_BUYERS`), v1/v2 order reservations, idempotent order requests, the v3 Order lifecycle (`order_flow.py`, Buyer views in `orders_v3.py`), who carried an Order (`completion.py`), Staff cancelling (`cancellation.py`), arrival photos (`arrival_photos.py`), Delivery Fees (`delivery_fees.py`) and the Rate Card model, a Farmer's profile for Buyers (`farmer_profile.py`), the `process_order_deadlines` command, buyer V2 registration and uploads, buyer web portal |
| [movers/](../movers/) | **App label `logistics`** (see below). Movers, vehicles, Drivers, trips, manifests, delivery assignments, operations API (`operations.py`), Open Deliveries (`open_deliveries.py`), Consolidation Groups (`consolidation.py`, the pure rule, and `consolidation_groups.py`), v3 Trip views (`trips_v3.py`), the Trip module (`trips.py`: planning v1 and v3 Trips, and how a Trip follows its Deliveries), releases, Strikes and unchosen Deliveries (`releases.py`), Mover V2 registration, Mover web portal |
| [payments/](../payments/) | Payments and Payouts (ADR 0002; no refunds, ADR 0005). `gateway.py` (what the rest of the code sees: `get_gateway()`, the live-mode guard), `xendit.py` (**the only module that knows Xendit**), `fake_gcash.py` + `fake_gcash_views.py` + `templates/payments/` (Fake GCash, development only), `service.py` (start a Payment, apply charge events, clear a flagged Payment), `payouts.py`, `views.py` (`pay/` and the webhook) |
| [dashboard/](../dashboard/) | Staff UI, permissions, verification queue (`verification_views.py`; Show code and Download letter: `code_views.py`), reports, message reports, filters, the Rate Card (`rate_card.py`), Payout Numbers (`payout_numbers.py`), Payouts (`payouts.py`), Strike Reviews (`strike_reviews.py`), Ratings (`rating_moderation.py`, capstone ticket 39) and Marketplace Orders (`marketplace_orders.py`) pages, Region III validation, map data serving, simulators |
| [database_migrations/](../database_migrations/) | Historical raw SQL schema and local seeds. **Not** general upgrade scripts. |
| [tools/demo/](../tools/demo/) | **Development only, never deployed.** The local demo and browser check (`python -m tools.demo`): reset and seed a demo database, serve it with Fake GCash and local stand-ins for road distance and photo storage, Orders in every state, skip-ahead, page screenshots, the 26 scripted flows and the button audit. Own requirements in `tools/demo/requirements.txt` (Playwright, moto). See §19. |

**Deliberate "logistics" names (ticket 34).** Ticket 06 renamed Logistics to
Mover everywhere users can see it. Three names keep the old word on purpose,
because each protects existing data and none is visible to users:

1. **The app label `logistics`.** The package was renamed from `logistics/`
   to `movers/`, but `MoversConfig.label` stays `"logistics"`. The label is
   part of the database's identity: Django's migration history, content
   types, permissions and the `logistics_deliveryassignment` /
   `logistics_moverdocumentupload` table names all use it. Changing it would
   mean hand-editing Django's bookkeeping tables. So `makemigrations
   logistics`, `"logistics.Vehicle"` and `logistics.0008` are correct even
   though the folder is `movers/`.
2. **The role name `Logistics_Manager`.** The role row itself is
   `Mover_Manager` (renamed by `logistics.0008`; Accounts store the role's
   ordering, 3, which did not change). The old name stays as
   `movers.models.LEGACY_MOVER_ROLE`: Mover registration still accepts it from
   older mobile apps and saves `Mover_Manager`, and `api.0010` seeded it.
   Refusing it would break registration in apps not yet updated.
3. **The R2 folder `logistics/<uid>/documents/`.** Mover registration
   documents are still stored there (`MOVER_DOCUMENTS.folder`), and the
   upload-token signing prefix stays `logistics_registration:`. Existing files
   live under that folder, and the purge of rejected applicants' documents
   finds them by prefix; tokens issued before a deploy stay valid.

Other uses of the word are the deprecated `/api/logistics/` alias and the old
portal redirect (§5), past migrations, the old `--kind logistics` purge option
and audit history (§16), and the changelog's history.

Module conventions inside apps:

| File | Purpose |
|---|---|
| `api_urls.py` | JSON API routes, mounted under `/api/<app>/` |
| `web_urls.py` | Web portal pages, mounted under `/users/frontend_access/<app>/` |
| `urls.py` | In farmers, businesses and movers, an empty placeholder (`app_name` only) that nothing includes. In dashboard, the real staff routes. |
| `*_v2.py` | Newer mobile/web flows with R2 uploads. V1 stays for the existing mobile app. |
| `workflows.py`, `code_workflows.py`, `code_requests.py` | State transitions with audit logging |
| `order_flow.py` | The **Order lifecycle** (§10, architecture ticket 03): every v3 Order Status change, the only writer of an Order's history, and the one ending checklist; `cancellation.py`, `problems.py`, `lapses.py`, `payment_window.py` and `movers/releases.py` build on it and only say who, which Order and what. It builds on `order_core.py` (the shared error, totals, `locked_terms`), `order_notices.py` (who is told what of each Order event, architecture ticket 06) and `completion.py` (who carried an Order); imports point one way, all at module top (ticket 51) |
| `marketplace.py`, `commerce.py`, `operations.py`, `orders_v3.py`, `open_deliveries.py`, `trips_v3.py` | Domain views for Farmers, Buyers, Movers and v3 Orders |

## 5. Routing map

**Pagination (opt-in), [shared/pagination.py](../shared/pagination.py).**
Without `?limit=`, these list endpoints return the plain JSON array they
always have:

- buyer `listings/`, `orders/`, `v3/listings/` and `v3/orders/`
- farmer `farms/`, `crops/`, `listings/`, `orders/` and `v3/orders/`
- Mover `vehicles/`, `drivers/`, `deliveries/`, `open-deliveries/`,
  `v3/deliveries/` and `trips/`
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
| `users/frontend_access/movers/` | Mover web portal ([movers/web_urls.py](../movers/web_urls.py)) |
| `users/frontend_access/logistics/…` | Permanent (301) redirect to the same path under `movers/`, keeping the query string |
| `""` → `dashboard/…` | Staff dashboard and simulators ([dashboard/urls.py](../dashboard/urls.py)) |
| `api/farmers/` | Farmer API ([farmers/api_urls.py](../farmers/api_urls.py)) |
| `api/businesses/` | Buyer API ([businesses/api_urls.py](../businesses/api_urls.py)) |
| `api/movers/` | Mover API ([movers/api_urls.py](../movers/api_urls.py)) |
| `api/logistics/` | **Deprecated** alias: the same `movers/api_urls.py` under the `logistics_api` namespace, marked by `DeprecatedLogisticsApiMiddleware`. Reversing `logistics_api:*` gives this prefix; `movers_api:*` gives `/api/movers/`. |
| `api/payments/` | `xendit/webhook/`: gateway confirmations; `fake-gcash/<reference_id>/` and `fake-gcash/payouts/`: Fake GCash pages, development only ([payments/urls.py](../payments/urls.py)) |
| `api/` | Legacy aliases `register/` and `verify-code/` → farmer V1 views |
| `""` | Health check: JSON "FTH API is running." |

### Farmer API (`/api/farmers/`)

| Group | Endpoints |
|---|---|
| Account | `register/` (V1), `v2/register/upload-urls/`, `v2/register/`, `login/`, `token/refresh/`, `logout/`, `me/` (GET/PATCH), `v2/me/password/`, `v2/me/phone/` |
| Verification and recovery | `verify-code/`, `code-requests/`, `recover/` |
| Document requests (credentials in the body) | `document-requests/`, `document-requests/<id>/submit/` (V1 URL), `v2/document-requests/<id>/upload-url/`, `v2/document-requests/<id>/submit/` |
| Farms | `farms/` (GET/POST), `farms/<id>/` (PATCH), `v2/farms/` (POST with validated address), `v2/farms/<id>/photo/` |
| Crops | `crop-types/` (each with its `reference_price` and `proposal_status`), `crop-types/proposals/` (GET/POST, capstone ticket 43), `crop-types/<id>/calendar/` (Regional Crop Calendar), `crop-types/<id>/reference-price/` (capstone ticket 33), `crops/` (GET; POST a Crop without a Listing, ticket 43), `crops/<id>/` (PATCH its crop type while never listed), `crops/<id>/calendar/` (GET/PATCH), `v2/crops/<id>/photo/`, `v2/crops/<id>/stage-photos/[<photo_id>/]` |
| Uploads | `v2/uploads/` (image slot) |
| Listings | `listings/` (GET, each item with its `calendar`, mobile-app asks ticket 02; POST), `listings/<id>/` (PATCH; DELETE, mobile-app asks ticket 01), `listings/<id>/calendar/` (dates and `crop_stage`), `listings/<id>/expenses/[<expense_id>/]`, `listings/<id>/pricing/` |
| Orders | `orders/` (v1/v2, read-only), `v3/orders/`, `v3/orders/<id>/`, `v3/orders/<id>/accept/`, `v3/orders/<id>/decline/`, and for Orders the Farmer carries `v3/orders/<id>/picked-up/` (also marks a Buyer Pickup collected, which requests its Payment), `photo-slot/`, `arrived/`, `photo/` |
| Payouts | `payout-number/` (GET/PUT), `payouts/` (GET: own Payouts and totals; `payments/my_payouts.py`) |
| Analytics | `analytics/` (GET `?from=&to=`: active Listings, Orders by status, kg sold, revenue and estimated revenue, per Crop and per month; [farmers/analytics.py](../farmers/analytics.py), capstone tickets 04, 26) |
| Mock buyers (flag) | `mock-buyers/`, `mock-buyers/<id>/`, `mock-buyers/<id>/replies/<message_id>/` |
| Staff (session auth) | `admin/code-requests/…` (list, detail, review, issue-code, mark-mailed), `admin/farmers/<id>/document-requests/`, `admin/document-requests/<id>/revoke/`, `admin/farmers/<id>/verify/` |
| Messaging and notifications | `conversations/…`, `notifications/…` (see §12) |
| Push (capstone ticket 35) | `devices/` (POST register, DELETE forget an FCM token), `push-settings/` (GET/PUT/PATCH) (§12 "Push notifications"; the same under the Buyer and Mover APIs) |
| Ratings | `ratings/to-give/`, `ratings/orders/<id>/`, `ratings/orders/<id>/<buyer\|mover>/` (PUT), `ratings/received/`, `ratings/summary/` (§10 "Ratings"; the same under the Buyer and Mover APIs) |
| Ratings | `ratings/to-give/`, `ratings/orders/<id>/`, `ratings/orders/<id>/<buyer\|mover>/` (PUT), `ratings/received/`, `ratings/summary/`, and from ticket 39 `ratings/given/`, `ratings/given/<id>/comment/` (PUT), `ratings/received/<id>/review/` (POST) (§10 "Ratings"; the same under the Buyer and Mover APIs) |
| Ratings | `ratings/to-give/`, `ratings/orders/<id>/`, `ratings/orders/<id>/<buyer\|mover>/` (PUT), `ratings/received/`, `ratings/summary/`; Ratings Due: `ratings/due/`, `ratings/due/orders/<id>/skip/` (POST), `ratings/due/skip-all/` (POST) (§10 "Ratings" and "Ratings Due"; the same under the Buyer and Mover APIs) |

### Buyer API (`/api/businesses/`)

`register/` (V1), `v2/register/upload-urls/`, `v2/register/`, `v2/reapply/`,
`verify-code/`, `code-requests/`, `login/`, `token/refresh/`, `logout/`, `me/`,
`strikes/` (own Strikes and Unpaid blocks, each with its next step and
Strike Review; `businesses/standing.py`), `strikes/<id>/review/` (POST:
ask for a Strike Review),
`listings/`, `delivery-companies/`, `orders/` (GET/POST V1), `v2/orders/`
(idempotent POST), `orders/<id>/cancel/`, `farmers/<id>/` (GET: a Farmer's
profile for Buyers, `businesses/farmer_profile.py`, mobile-app-asks ticket
03), `v3/listings/`,
`v3/listings/<id>/quote/`, `v3/orders/` (GET/POST), `v3/orders/batch/`
(POST: several Orders at once, capstone ticket 07), `v3/orders/<id>/`,
`v3/orders/<id>/withdraw/`, `v3/orders/<id>/pay/` (view in
`payments/views.py`), `v3/orders/<id>/arrival-photo/`,
`v3/orders/<id>/report-problem/`,
`v3/orders/<id>/unchosen-choice/`, `conversations/…`, `notifications/…`,
`ratings/…` (§10 "Ratings"), `devices/` and `push-settings/` (§12 "Push
notifications").
Buyers have no Payout number.

### Mover API (`/api/movers/`, deprecated alias `/api/logistics/`)

`register/` (V1), `v2/register/upload-urls/`, `v2/register/`, `v2/reapply/`,
`verify-code/`, `code-requests/`, `login/`, `token/refresh/`,
`logout/`, `me/`, `vehicles/` (GET/POST), `vehicles/<id>/` (PATCH/DELETE),
`payout-number/` (GET/PUT), `payouts/` (GET, own Delivery Fee Payouts), `strikes/`
(GET, own Strikes, each with its next step and Strike Review;
`movers/strikes.py`), `strikes/<id>/review/` (POST: ask for a Strike Review,
architecture ticket 07), `drivers/` (GET/POST), `drivers/<id>/`
(GET/PATCH/DELETE), `deliveries/` (v1/v2), `open-deliveries/` (with
filters and `sort`), `open-deliveries/filters/` (GET/PUT, saved defaults),
`open-deliveries/<order_id>/choose/`, `open-deliveries/groups/` and
`open-deliveries/groups/choose/` (Consolidation Groups, capstone ticket 10),
`v3/deliveries/`, `v3/trips/` (POST),
`v3/deliveries/<order_id>/picked-up/`, `…/photo-slot/`, `…/arrived/`,
`…/photo/`, `…/release/`, `trips/` (GET/POST), `trips/<id>/` (PATCH status,
v1 Trips only), `conversations/…`, `notifications/…`, `ratings/…`, `devices/`
and `push-settings/` (§12 "Push notifications").

## 6. Identity, roles and authentication

### Two separate user systems

- **Application users** live in `USERS` (`shared.models.User`). `role` is an
  integer: the `ordering` value of an `ENUMERATED_VALUES` row of type `role`
  (`Farmer`, `Bulk_Buyer`, `Mover_Manager`; the last was `Logistics_Manager`
  with the same ordering 3, renamed by `logistics.0008`). `is_verified` is `0`
  (unverified), `1` (verified) or `2` (rejected). Verified belongs to the
  whole Account: Businesses and Movers have no verified flag of their own. Passwords are in
  `password_hash`. `deleted_at` is a soft delete: Staff "Delete Farmer" sets
  it and keeps every row (soft deletes ticket 01); a deleted Account can't
  sign in (`active_user`, the logins), and Staff (`farmer_users()`, and
  for Buyers and Movers `buyer_businesses()` and `mover_companies()`, soft
  deletes ticket 02) and Buyers (the feeds, the Farmer profile) no longer
  see it.
- **Staff** are Django `auth_user` accounts, signed in with a session at
  `/dashboard/login/`. `AUTH_USER_MODEL` is the default, so every
  `settings.AUTH_USER_MODEL` foreign key (`reviewed_by`, `issued_by`,
  `staff_user` …) points to staff.

### Enum resolution

[shared/registration.py](../shared/registration.py) `resolve_enum_order_id(type, value)`:

- A numeric string is returned as an int.
- Otherwise it looks up the row case-insensitively and returns its `ordering`.
  It reads the legacy `order_id` column where the database still has it, else
  `ordering`. Which one is found once per process from the table's columns
  (performance ticket 01); it no longer tries `order_id`, fails and rolls back
  on every lookup.
- Each process remembers the values it has found (performance ticket 01):
  once known, a lookup costs no query. It ran on every authenticated request
  and hundreds of times per conversation list. A value not found is looked up
  again each time. Saving or deleting an `EnumeratedValue` through Django, or
  migrating, forgets them all (`clear_enum_cache`); a change made straight in
  the database is seen after the next deploy or restart. Enumerated values
  are written only by migrations, and their numbers are stored in
  `USERS.role` and elsewhere, so they are not edited live.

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
  - `BuyerAuthentication` and `MoverAuthentication` ([shared/account_api.py](../shared/account_api.py))

  So a buyer token is rejected on farmer endpoints, and the reverse.
- Views shared by several roles name their authentication in a subclass per
  role instead of relying on the route: `FarmerPayoutNumberView` /
  `MoverPayoutNumberView`, `FarmerPayoutsView` / `MoverPayoutsView`, and
  `BuyerProfileView` / `MoverProfileView`. Their bases set
  `authentication_classes = []`, so a bare mount refuses every request.
- Revocation: refresh-token `jti`s go into `FARMER_REVOKED_REFRESH_TOKENS` on
  rotation and logout, for every role (`FarmerTokenRefreshSerializer` for
  Farmers, `RefreshView` in shared/account_api.py for Buyers and Movers), so a
  refresh token works once ([shared/test_token_rotation.py](../shared/test_token_rotation.py)).
  simplejwt's own blacklist app is not installed and `SIMPLE_JWT` has no
  `BLACKLIST_AFTER_ROTATION`. Expired rows are pruned only when a new token is
  revoked.

Web portals keep tokens in `sessionStorage`. Their `api()` helper retries once
after a single-flight refresh.

### Codes beside the words the app matches (mobile-app-asks ticket 04)

The mobile app (build v27) chooses what to do by finding eight phrases in
error messages. Each of those answers now also carries a string `code`; the
words, status codes and fields are unchanged. The words and codes are module
constants beside the code that raises them:

| Phrase | `code` | Raised by |
|---|---|---|
| "verification is required" | `verification_required` (403) | `farmers/views.py` `login_user` (`NOT_VERIFIED_TEXT`, `VERIFICATION_REQUIRED`) |
| "cannot use farmer login" | `wrong_role_login` (403) | the same (`WRONG_ROLE_TEXT`, `WRONG_ROLE_LOGIN`) |
| "cannot log in here" | `cannot_log_in_here` (403) | `shared/account_api.py` `LoginView` (Buyer, Mover Manager): one code for both reasons, as one message |
| "no map pin" | `map_pin_missing` (400) | `delivery_fees.route_for` (`FARM_NO_PIN`, `BUSINESS_NO_PIN`); `routing.parse_gps` (`NO_PIN`) |
| "map pin is not valid" | `map_pin_invalid` (400) | `routing.parse_gps` (`INVALID_PIN`); not reached by a Delivery Fee today, since `has_pin` answers an unreadable pin as missing first |
| "no road route" | `no_road_route` (400) | `routing` (`NO_ROUTE`) |
| "road distance" | `road_distance_unavailable` (503) | `routing.RoutingUnavailable` (`UNAVAILABLE`, `NOT_CONFIGURED`) |
| "request key" | `request_key_reused` (409) | `order_flow.propose` (v3, and so each batch item) and `commerce.OrdersView.post` (v2), from `order_core` (`REQUEST_KEY_REUSED_TEXT`, `REQUEST_KEY_REUSED`) |

How it travels: `RoutingError(message, code=None)` has a `code`
(`RoutingUnavailable` always `road_distance_unavailable`; a matrix with too
many places has none); `route_for` hands it to `DeliveryFeeError(message,
status_code, code)`; the quote view answers `{"detail", "code"}` and
`propose` raises `OrderFlowError(message, status, "delivery_choice",
code=…)`. `OrderFlowError` gained an optional `code`, and
`orders_v3.flow_error_body` puts it beside the field's list or `detail`,
never in the list, as the Trip refusals do (`{"delivery_choice": [msg],
"code"}`); every refusal without a code answers as before. The batch
already lifted a shared `code` to the top of its body, so a batch whose
items all fail with one of these messages has it there too. The weight
band's refusal has no code. The Mover's road matrix (`v3/road-matrix/`) and
stop order keep their bodies without a code: the app does not match them.

The readers that showed every value of an error body leave a string `code`
out, as the Buyer portal's `portal.flatten` has since architecture ticket
04: the Farmer portal's own `flatten` (`farmers/static/farmers/portal.js`,
which drew the Farmer login's 403) and the Buyer selection's per-item
`said` (`businesses/static/businesses/dashboard.js`). A field named `code`
(a list of messages) is still shown.

Tests: `businesses/test_word_matched_codes.py` (one HTTP test per phrase
with its words and code, over the real router with a faked connection;
a guard that each of the eight phrases is still in its messages and the
codes keep their names); `farmers/test_portal_refresh.js` and
`businesses/test_buyer_basket.js` (the code is never shown).

## 7. Registration and verification

### Registration variants

| Flow | Documents | Notes |
|---|---|---|
| Farmer V1 `POST /api/farmers/register/` | 4 http(s) URLs (`file_url`) | Used by the current mobile app. [farmers/registration.py](../farmers/registration.py) |
| Farmer V2 `v2/register/upload-urls/` → R2 PUT → `v2/register/` | 5 R2 uploads: Utility Bills, Valid_ID, Owner_Address, Farm_Ownership, Profile_Photo | Farm size unit conversion (0.1–1000 ha). The residence and Farm addresses go through `check_address` (Region III catalogue, map pin, postal code; capstone ticket 22), keyed `personal_address` / `farm_address`, built by `residence_address()` / `farm_address()` in [farmers/registration.py](../farmers/registration.py) so what is checked is what is stored. The house numbers and streets are optional (capstone ticket 46). V1 stays unchecked (legacy). [farmers/registration_v2.py](../farmers/registration_v2.py) |
| Buyer V1 `POST /api/businesses/register/` | 4 URLs | [businesses/views.py](../businesses/views.py) |
| Buyer V2 `v2/register/upload-urls/` → R2 → `v2/register/` | 4 R2 uploads: birth_certificate, business_utility_bill, business_permit, national_id | `v2/reapply/` replaces documents after a rejection. [businesses/registration_v2.py](../businesses/registration_v2.py) |
| Mover V1 `POST /api/movers/register/` | 7 URLs | Also creates the Mover and the first vehicle. [movers/views.py](../movers/views.py) |
| Mover V2 `v2/register/upload-urls/` → R2 → `v2/register/` | 7 R2 uploads: ltfrb_franchise_for_trucking, vehicle_photo, vehicle_driver_license, national_id, official_receipt, certificate_of_registration, nbi_clearance | Same body as V1 plus `password_confirm` and `uploads`; both addresses need a confirmed map pin. The vehicle photo is linked to the first vehicle. `v2/reapply/` replaces purged documents. [movers/registration_v2.py](../movers/registration_v2.py) |

Buyer and Mover V2 share one implementation,
[shared/account_documents.py](../shared/account_documents.py). Each app declares a
`DocumentSet` (kind, role, document types, R2 folder, token prefix, claim table,
audit action) and calls the shared helpers for upload slots, registration,
document storage and reapplication. Each upload token can be claimed once
(`BuyerDocumentUpload` / `MoverDocumentUpload`, unique `upload_key`).
Mover registration still accepts the legacy role value `Logistics_Manager`
and saves it as `Mover_Manager`.

Every registration creates, in one transaction: addresses, an unverified `USERS`
row, a `PHONE_NUMBERS` row, the role-specific rows, the documents, and a code
request in `pending_review`.

**One phone number per Account.** Every registration serializer (Farmer,
Buyer, Mover Manager; V1 and V2) calls `phone_number_in_use()`
([shared/registration.py](../shared/registration.py)), which rejects a number
that an active (non-deleted) Account holds in any spelling: "This phone
number is already used by another account." There is no database rule yet,
because existing shared numbers must be sorted out first;
`audit_data_integrity` lists them by Account id.

### Registering without a map pin (capstone ticket 48)

A pin can be left out **only when the request says so**: `personal_no_pin` /
`farm_no_pin` on the Farmer's flat fields (`FarmerRegistrationSerializer`,
V1 and V2), `no_pin` inside each address object for Buyers and Movers
(`AddressInputSerializer`, V1 and V2) and the Farmer web `address-check/`.
A pin with the flag is refused ("Send a map pin or no_pin, not both.");
without the flag a missing pin is refused as before. The V2 paths call
`check_address(address, allow_no_pin=True)` ([farmers/web_views.py](../farmers/web_views.py)),
which still checks the place and postal code through
`dashboard.region3.validate_address(address, pin=False)`. Adding a Farm later
(`v2/farms/`) still calls it with the default `allow_no_pin=False`. The
address is stored with `gps_coordinates = ""`.

[shared/map_pins.py](../shared/map_pins.py) is the rule module:

- `has_pin(address)` means `shared.routing.parse_gps` reads the value, so
  `""`, `NULL` and legacy region text ("Region III") are all "no pin".
- `needed_pins(user)` lists the addresses a distance waits for: each Farm
  that is not deleted, the Business address (`delivery_fees.business_address`)
  and the Mover company address. A home address is never needed.
- `add_pin(address, gps, staff_user=None, reason="")` adds a pin to an
  address that has none. The pin must resolve, through the Region III
  catalogue, to the address's own barangay, town and province
  (`pin_problem`). Staff adds are audited (`MAP_PIN_ADDED` on `ADDRESSES`).
- `remind_missing_pins(user)` sends `map_pin.missing` once per Account. It is
  called from `shared.code_requests.mark_contacts_verified`, which every
  verification path goes through.

The holder adds a pin through `GET/POST {role}/map-pins/`
([shared/map_pin_api.py](../shared/map_pin_api.py), mounted by each role's
`api_urls.py`) or the portals' "Add your map pin" banner
(`shared/map_pin.html` + `shared/map_pin.js`). Staff use
`POST /dashboard/map-pins/<address_id>/` ([dashboard/map_pins.py](../dashboard/map_pins.py)).

**Holds**, only where a distance is needed, each with a message that says how
to fix it:

| Hold | Enforced in |
|---|---|
| A Farm without a pin can't be listed (active Listing created, or turned active; SMS `LIST`) | `refuse_unpinned` in the Listing module [farmers/listings.py](../farmers/listings.py) (code `farm_no_pin`, architecture ticket 05); the SMS adapter texts it as `reply.farm_no_pin` |
| No Delivery Fee to or from an address without a pin (quote, proposal, batch); Buyer Pickup still works | `route_for` in [businesses/delivery_fees.py](../businesses/delivery_fees.py) (`FARM_NO_PIN`, `BUSINESS_NO_PIN`) |
| A Mover without a pin can't use the distance filters; Open Deliveries still list, unsorted by distance | `NO_BASE` in [movers/open_delivery_filters.py](../movers/open_delivery_filters.py) |

The other distance users need no change: routing (`shared/routing.py`)
already refuses an address without a pin, and every Delivery has both pins
because its fee needed them, so the Suggested Stop Order, Ready Loads and the
road matrix are not reached without one. Consolidation Groups and Shared
pickup use the town and province. Nothing guesses a point or a straight line.

The portal registration forms show "Can't use the map?" under each pin, and
the skip panel opens by itself after 10 seconds without a map or on a map
error ([shared/static/shared/pin_skip.js](../shared/static/shared/pin_skip.js),
fed by the picker's `data-map` and `region3-map` event). The picker now fills
the province, town and barangay lists even when the map can't be drawn.

### Code request state machine

Farmers use `FARMER_CODE_REQUESTS`; Buyers and Mover Managers use
`ACCOUNT_CODE_REQUESTS` (kind `businesses`/`movers`). Both tables stay, and
one module runs Staff's steps over both (architecture ticket 11):
[shared/code_requests.py](../shared/code_requests.py).

- **Kinds:** `FARMERS`, `BUSINESSES` and `MOVERS` are the one interface over
  the two tables (`kind_named("movers")`, `kind_of(code_request)`). A kind
  knows its requests (`requests()`, `with_purpose()`), the role its Accounts
  hold, its audit table and snapshot, its letter role, and its messages.
  What differs stays in the kind: Farmers have a purpose (verification or
  recovery), a second record of each step (`FARMER_ADMIN_AUDIT_EVENTS`),
  document requests that must be answered first, and are verified by hand
  from their Account (logged on `USERS`); Buyers and Mover Managers are
  verified from a request (logged on `ACCOUNT_CODE_REQUESTS`) and a deleted
  Account is refused.
- **Steps:** `review`, `issue` (and reissue), `mark_mailed` and
  `verify_by_hand`, each taking a kind. `CODE_LIFETIME` (14 days),
  `OPEN_STATUSES`, `REISSUABLE_STATUSES` and `SHOWN_STATUSES` live there.
  Every step locks the Account, then the request. Errors are
  `CodeRequestValidationError` and `CodeRequestConflict` (also known as
  `FarmerWorkflow…`/`AccountWorkflow…`).
- **Entry points kept:** [farmers/workflows.py](../farmers/workflows.py)
  (`review_farmer_code_request`, `issue_farmer_code`,
  `mark_farmer_code_mailed`, `manually_verify_farmer`, plus Farmer document
  requests) and [shared/code_workflows.py](../shared/code_workflows.py)
  (`review_account_code_request`, `issue_account_code`,
  `mark_account_code_mailed`, `manually_verify_account`, plus
  `verify_account_code` and `request_new_account_code`) call it. Redeeming
  stays per role: [farmers/verification.py](../farmers/verification.py) and
  `verify_account_code`.
- **Staff pages:** the Code Requests queue
  ([dashboard/verification_views.py](../dashboard/verification_views.py))
  builds one row set per kind and unions them; Show code and Download letter
  ([dashboard/code_views.py](../dashboard/code_views.py)) load a request by
  kind. Only the per-kind detail pages and their URLs stay separate.

```mermaid
stateDiagram-v2
    [*] --> pending_review: registration / code-requests / phone change
    pending_review --> approved: staff review
    pending_review --> rejected: staff review (reason required)
    approved --> code_issued: staff issues code (shown, with its letter)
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
  expiry 14 days after issue. They are single use. The alphabet and length
  live in [shared/verification_codes.py](../shared/verification_codes.py);
  `normalize_code()` removes spaces and dashes and upper-cases a typed code
  before it is checked, so lowercase or separated input works. Plain-text
  codes from before the review workflow still need an exact match.
- **Seeing a code again** (capstone ticket 45, ADR 0011): with
  `CODE_ENCRYPTION_KEY` set, issuing also stores the code encrypted
  (Fernet, with the Account's id inside) in `USERS.verification_code_copy`
  ([shared/code_vault.py](../shared/code_vault.py)). Redeeming still checks
  the hash only. `User.save()` wipes the copy whenever the code is cleared
  (redeemed, recovery used, verified by hand, replaced by a new Code
  Request, phone changed); a reissue replaces it; an expired copy is wiped
  when someone tries to show it and by `run_daily_maintenance`.
  `code_for` in [shared/code_requests.py](../shared/code_requests.py) shows
  a code only while its request is issued or mailed, it is the Account's
  current code (same purpose and expiry), unexpired, and the copy opens and
  matches the hash. Without a key nothing is kept and a code is shown once.
- **The code letter** ([shared/code_letter.py](../shared/code_letter.py)):
  one Letter ("short bond") page for a #10 window envelope, folded in
  three: wordmark with a drawn leaf, the Account holder's name and home
  address (`USERS.personal_address`, where the registration pages say the
  code is posted) in `ADDRESS_WINDOW`, date issued, Code Request number and
  role, the code in two groups of four, valid until (Manila date), how to
  use it (portal sign-in; `VERIFY <code>` for an SMS-only Farmer; account
  recovery for a recovery code), safety lines and the
  `CODE_LETTER_CONTACT_*` lines that are set. Built on demand, never stored.
- **Farmer purposes:** `verification` (makes the farmer verified) and `recovery`
  (`POST recover/` returns tokens for a verified farmer who lost access).
  Verification codes cannot be issued or redeemed while staff document requests
  are pending.
- **`code-requests/`** always returns 202, whether or not anything matched, so it
  doesn't reveal which accounts exist.
- **Redeeming:** `verify-code/` always returns 200 `{valid: bool}`. On success the
  user becomes verified, `mark_contacts_verified()` marks **all** its phone
  numbers and email addresses verified, and the request moves to `completed`.
  Every verification path (code, legacy code, Staff manual verify) uses that
  helper.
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
| Permanent keys | `farmers/<uid>/<doctype>/…`, `farmers/<uid>/requests/<rid>/…`, `farmers/<uid>/farms/<farm_id>/…`, `farmers/<uid>/crops/<crop_id>/[<stage>/]…`, `businesses/<uid>/documents/…`, `logistics/<uid>/documents/…` (Mover documents; the folder keeps its old name because the purge finds files by that prefix), `messages/<conv>/…`, `deliveries/<order_id>/…` (arrival photos, [businesses/arrival_photos.py](../businesses/arrival_photos.py); the slot's purpose is `arrival:<order_id>` and the token must belong to the uploading user) |

The database stores **object keys**, never URLs. Viewing always goes through a
short-lived presigned GET, issued only after a permission check. Staff document
views write a `DOCUMENT_VIEWED` audit entry. `python manage.py check_r2` runs an
end-to-end round trip against the bucket.

## 9. Farmer domain

Code: [farmers/marketplace.py](../farmers/marketplace.py) and [farmers/photos_v2.py](../farmers/photos_v2.py).
Every query is scoped to the caller's farms.

- **Farm:** has an address and a size in hectares. Changing the address
  (capstone ticket 30, [farmers/farm_addresses.py](../farmers/farm_addresses.py))
  moves every crop calendar of the Farm whose pickup address was the Farm's
  old address to the new one, in the same transaction, because ordering reads
  the calendar's pickup address (its map pin sets the Delivery Fee). A
  calendar with a pickup address of its own is left alone. The `ADDRESSES`
  row is changed where it is when nothing else references it (any foreign key
  to `ADDRESSES`, hidden ones included); otherwise, for example when an
  Order's reservation keeps it as where its produce was collected or another
  Farm shares it, the Farm gets a new row and the old one is unchanged.
  `repair_calendar_pickup_addresses [--dry-run|--apply]` moves calendars left
  on an old address by the edit before this fix (§20). V2 farm
  creation validates the address against the Region III catalogue and a
  confirmed map pin; the house number and street are optional there and in
  `farms/` (capstone ticket 46). A farm can have one photo.
- **Nothing a Farmer gave us is erased** (soft deletes ticket 01, the
  owner's rule of 2026-12-24). An expense line and a crop growth photo the
  Farmer deletes get `deleted_at` (`farmers.0028`) and are kept, files
  included; both models' managers have `not_deleted()`, which every list,
  total, count and Buyer feed uses (`expenses/`, `pricing/`, the `EXP`
  total, `stage-photos/` and its 10-per-stage limit, the feeds' Prefetch,
  the Staff Farmer page and photo link). A Crop's or a Farm's main photo the
  Farmer replaces or removes keeps its file and gets a `PAST_PHOTOS` row
  (`PastPhoto`: owner, Farm or Crop, key, `replaced`/`removed`, `ended_at`;
  `photos_v2.keep_past_photo`). `_discard` only erases the pending copy of
  a claimed upload or a file whose request failed. The guard
  `shared/test_no_hard_deletes.py` lists every `.delete(` and
  `delete_object(` left in code, with why; a new one fails it. Two live
  links still go when they end, each copied to a history table first in
  the same transaction (soft deletes ticket 02): unblocking
  (`MESSAGE_BLOCK_HISTORY`, §12) and a Delivery leaving its Trip
  (`TRIP_MANIFEST_HISTORY`, §11).
- **Crop Type** (`CROP_TYPES`, capstone ticket 05): a kind of produce,
  kept by Staff on the Crop types page (§13). Its `category` is `fruit`,
  `vegetable`, `grain` or `legume` (paper Delimitation 3; database check
  `crop_type_category_supported`) or empty. `GET crop-types/` lists only
  crop types with a category, with the category so apps group the picker,
  and `POST listings/` refuses one with none ("can't be listed: Farm to Home
  sells fresh fruits, vegetables, grains and legumes only"); Listings
  already made stay. `farmers.0016` mapped the old free-text values (Fruit,
  Vegetable(s), Root Crop → vegetable, Grain, Cereal, Legume, Pulse; case
  ignored). What it could not map (in the review seed: Spice, Mushroom) is
  kept in `unmapped_category`, printed by the migration and listed on the
  Crop types page until Staff choose a category.
- **Region III Crop Types** (`farmers.0026_region_iii_crop_types`, capstone
  ticket 44): a data migration that seeds 128 Crop Types grown in Central
  Luzon (PSA OpenSTAT production 2023–2025; research in
  `.scratch/capstone-scope/region-iii-crop-types.md`) on every `migrate`,
  so a fresh or wiped database has them. Categories: vegetable 74, fruit
  42, legume 7, grain 3 and nut 2 (Cashew, Pili Nut), the migration adding
  the Produce Category `nut` "Nuts" if there is none (one already named
  Nuts under another key is used). Plant parts are separate rows (Green
  Papaya, Taro Leaves, Sweet Potato Tops). 31 carry a
  `base_shelf_life_days` (Pechay 2, the owner's choice of Acedo 1997's
  measured figure); the weakly sourced ones (Banana, Pineapple, Taro,
  Mature Coconut, Duhat, Lime, Asparagus, Radish, Spinach, Baby Corn,
  Basil) and those with no source are NULL. It adds a Crop Type only if no
  Crop Type has that name (case and spaces ignored), leaves an existing
  one's name and category alone and fills its shelf life only if empty.
  It adds 131 local names as Crop Aliases (lower case) on the Crop Type of
  that name, the oldest if there are several, skipping any that is a Crop
  Type's name or already an alias of any Crop Type. Reverse is a no-op.
  The data is a frozen tuple in the migration;
  `database_migrations/region_iii_crop_types_review_seed.sql` is the
  readable list with the sources and now fills only empty shelf lives too.
  Tests: `farmers/test_region_iii_crop_seed.py`.
- **Produce Category** (`PRODUCE_CATEGORIES`, capstone ticket 25;
  [farmers/produce_categories.py](../farmers/produce_categories.py)): a
  table Staff keep on the Crop types page (§13) instead of ticket 05's four
  fixed choices. Each row has an integer id, a `slug` key that never
  changes, a `name` (unique, case ignored) and `retired_at`.
  `CROP_TYPES.category` is now a foreign key to the `slug`
  (`on_delete=PROTECT`, column still `category`, so the key is what the
  column holds and what the API calls `category`); the field class
  `ProduceCategoryKey` also accepts a key string when set
  (`CropType(category="vegetable")`), as code and tests did before; read
  `category_id` for the key. `farmers.0024` seeded fruit, vegetable, grain
  and legume, dropped the check `crop_type_category_supported` and made
  every crop type whose name has the whole word onion, garlic, ginger or
  mushroom (plural s allowed, case ignored) a vegetable. Only an
  **active** category (`retired_at` empty) takes new Listings
  (`refuse_unlistable()` in the Listing module `farmers/listings.py`, asked
  by `POST listings/` and the SMS `LIST` command: "<crop> can't be listed: <category> takes no new
  Listings."), is offered for a crop type, appears in `GET crop-types/`
  (which adds `category_name`) and can be filtered by in the Buyer
  `v3/listings/?category=` (§ browse filters), whose choices are listed by
  `GET /api/businesses/v3/produce-categories/`. A retired category keeps its
  crop types and the Listings already up.
- **Proposed Crop Type** (capstone ticket 43;
  [farmers/crop_type_proposals.py](../farmers/crop_type_proposals.py),
  API in [farmers/crop_type_proposals_api.py](../farmers/crop_type_proposals_api.py)):
  a row of `CROP_TYPES` a Farmer proposed. `proposal_status` is `approved`
  (every crop type Staff add, and every row from before `farmers.0025`),
  `waiting`, `rejected` or `matched`; `proposed_by` (the Farmer's
  `api.User`), `proposed_name` (as typed; `crop_name` is what Staff
  approved), `proposed_at`, `decided_by` (Staff), `decided_at`,
  `rejection_reason` and `matched_to` record the rest. **Every query of
  Crop Types goes through the manager's** `CropType.objects.approved()`
  (Buyers, browse filters, Staff pages, `seed_farms`) or
  `.visible_to(farmer)` (approved, plus that Farmer's own `waiting` and
  `rejected`: the Farmer API's `crop-types/` and its calendar and
  reference price, `POST listings/` mode B, and the SMS crop lookup
  `named()` used by `LIST`); the reverse relation `category.crop_types`
  still counts every row, since a proposal also holds its category
  (`PROTECT`). `POST crop-types/proposals/` (`propose()`) locks the
  Farmer's `USERS` row, refuses (409, with the crop type) a name that is a
  crop type the Farmer sees or a Crop Alias of one (case and spaces
  ignored), and allows 5 `waiting` per Farmer; names are 1–60 characters
  (the Crop Alias length, so a match can keep it). `GET crop-types/` adds
  the Farmer's own `waiting` ones (`pickable_crop_types()`), which
  `POST crops/` (a Crop with no stock, price or Listing),
  `PATCH crops/<id>/` (crop type, only while the Crop has no Listing) and
  `crops/<id>/calendar/` (the Crop's latest calendar, copied first when a
  Listing or Order item uses it; the one `POST listings/` mode A copies)
  accept. `refuse_unlistable()` refuses `waiting` ("can't be listed until
  Staff approve it.") and `rejected`/`matched` ("Staff did not approve
  it...") before the category checks, for the API and `LIST`. Staff
  decide on the Crop types page (§13): `approve()` (a name no approved
  crop type or Crop Alias has, an active category, a shelf life or none),
  `reject()` (a reason, at most 500 characters) and `match()` (to an
  approved crop type: `CROPS.crop_type` moves in one update, and the
  lower-cased proposed name becomes a `CROP_ALIASES` row of the target
  unless a crop type or alias already has it or it is too long); each
  locks the row, refuses one no longer `waiting`, writes
  `CROP_TYPE_APPROVED` / `_REJECTED` / `_MATCHED` (Staff, and the Farmer
  as `user`) and notifies the Farmer (`crop_type.*`, §12). A harvest's
  `expires_at` is not recomputed by an approval or a match, as for any
  shelf-life change.
- **Suggested shelf life** ([farmers/shelf_life_reference.py](../farmers/shelf_life_reference.py),
  capstone ticket 24): a table kept in the code (no external service) of
  shelf-life figures from primary sources (Acedo 1997, Acedo et al. 2009,
  ACIAR 2019, USDA Agriculture Handbooks 66 and 668), each with its
  figure, temperature, conditions, citation, URL and date checked
  (research: `.scratch/capstone-scope/shelf-life-sources.md`).
  `suggestion_for(names)` matches a crop type's name, then its Crop
  Aliases, case and spaces ignored (`crop_type_suggestion(crop_type)`), and
  returns the range of its room-temperature figures (whole days, rounded
  down; the low end the safer choice), or, with only cold-storage figures,
  those figures and no range. The Crop types page (§13) shows it beside
  each shelf life and in the edit form; it never fills in
  `base_shelf_life_days`, and no API returns it. Rows now: pechay,
  kangkong, eggplant, mango, banana and garlic with room-temperature
  figures; tomato, okra, calamansi, onion, bitter gourd, string bean,
  squash and ginger with cold storage only.
- **Freshness** ([farmers/freshness.py](../farmers/freshness.py), capstone
  tickets 01 and 23): `CROPS.harvested_at` and `expires_at` hold the current
  harvest. `record_harvest()` starts one when the Farmer enters stock for a
  Crop with none (`POST listings/` mode B with stock, `PATCH listings/{id}/`
  from 0 or unset) or reports the Crop Stage `harvesting` /
  `ready_for_delivery`; `stock_entered_at` (`farmers.0017`) tells a harvest
  whose stock ran out (the next stock entry starts a new one) from one
  reported but not yet stocked (stock entered then keeps its time).
  `expires_at` (`expires_at_for()`) is 00:00 in Manila on the harvest's
  Philippine day plus the crop type's `base_shelf_life_days` (none: no
  Freshness): the day after the **last good day**. `freshness()` gives
  `{harvested_at, good_until, best_before, days_left, level}`: `good_until`
  is the last good day (ticket 23; a 7-day harvest from Dec 18 is good
  until Dec 24), `best_before` the day after (deprecated, kept for older
  apps), `days_left` the days on sale from today (1 on the last good day),
  `level` `fresh`, `use_soon` (`days_left` ≤ a third of the shelf life) or
  `past` (from the day after the last good day), in Philippine days. It
  is on the Farmer's Listings, the Buyer's `v3/listings/`, v3 Orders (§10)
  and Mover Deliveries (§11). The v1 and v3 feeds and `hold_stock` already
  leave out Crops whose `expires_at` has passed. The portals show it with
  "An estimate from the harvest date and the crop's shelf life, not proof
  of quality." (`fthFormat.freshness`, "Fresh · good until Thu, Dec 24" or
  "Past · was good until Thu, Dec 24", and `FRESHNESS_NOTE` in
  `shared/format.js`; Order details in `shared/orders_v3.js`, the Buyer's
  Listing cards and the Farmer's Crop cards).
- **Crop:** belongs to a farm and has a crop type, `available_stock_kg`,
  `price_per_kg`, an image and stage photos (land_preparation, planting,
  growing, harvesting, packing; at most 10 per stage). **Stock belongs to the
  crop and is shared by all its listings.**
- **Listing** (`MARKETPLACE_LISTINGS`): references a crop and a calendar, with a
  price per kg, a markup, `is_active` and `farmer_delivers` ("Farmer
  delivers": the Farmer carries delivered v3 Orders instead of a Mover).
  **The Listing module** ([farmers/listings.py](../farmers/listings.py),
  architecture ticket 05) holds every rule for posting one (`post`, a
  `NewListing` on an `ExistingCrop` or a `NewCrop`), changing its price,
  stock or anything else (`change`, a `ListingChange`) and taking it down
  (`take_down`, the change `TAKE_DOWN` that never asks the New Commitment
  gate; SMS `OFF`, architecture ticket 08; putting it back on sale is a
  change that does ask it, SMS `ON`, architecture ticket 12), and deleting it (`delete`,
  mobile-app asks ticket 01: `take_down`, then `deleted_at`, all in one
  transaction; never asks the gate either); `check_post`/`check_change` ask every rule and write nothing. Each
  action takes `now` once (the Listing's `created_at`, the harvest, the
  gate). The rules, in order: no negative price or stock; the gate
  (`POST_LISTING`, `CHANGE_LISTING`); only the Farmer's own active Farm,
  Crop or Listing and a crop type they see; a listable crop type for a new
  Listing (`refuse_unlistable`); and **one map-pin rule**: a visible
  Listing needs a pinned Farm, a hidden one may wait (`refuse_unpinned`:
  posting it visible, or putting a hidden one up; a Listing already up is
  left alone). A refusal is `ListingRefused(code, field, message)`, codes
  `price_negative`, `stock_negative`, `farm_not_found`, `crop_not_found`,
  `crop_type_not_found`, `listing_not_found`, `crop_has_no_type`,
  `crop_type_waiting`, `crop_type_rejected`, `crop_type_not_supported`,
  `category_retired`, `farm_no_pin`; `field` is the Farmer API's name for
  the input it is about (the pin's is `farm_id`, `crop_id` or `is_active`,
  where the Farm came from). Adding stock calls `order_flow.enter_stock`
  (imported at the top; `farmers.listings` is the top layer of
  `test_import_order.py`), so accepted Preorders take their share first.
  **Adapters only translate:** `farmers/marketplace.py` reads the JSON
  (`CropListingInput`, `CropListingUpdate`: types, lengths and which of
  mode A/B, no amount rule) and `http_error()` answers 404 with DRF's old
  `"No <Model> matches the given query."` for the four `*_not_found`, else
  400 `{field: [message]}` (`crop_has_no_type`'s message bare, as always);
  `farmers/sms_commands.py` reads the parser's words and
  `listing_refused()` texts `reply.farm_no_pin`, `reply.listing_unknown`,
  `reply.no_farm` (a Farm or crop type gone before `YES`) or
  `reply.not_done` with the message. Neither carries the code on the wire.
  Tests: `farmers/test_listings.py` (one per rule and code, no API client),
  `farmers/test_listing_refusals.py` (each refusal over HTTP and by text,
  written against the code before the module and passing on both).
  - **Deleting a Listing** (`DELETE listings/<id>/`, `delete_listing()` in
    `farmers/marketplace.py`, answers `204`; mobile-app asks ticket 01) is
    a soft delete, never an erase: `MarketplaceListing.deleted_at` is set and `is_active` is 0
    (the database constraint `listing_deleted_is_inactive`). The row stays,
    since `ORDER_TERMS.listing` protects it and Orders, Payouts and history
    name it. `owned_listings()` leaves deleted Listings out, so every
    Farmer route of one (`PATCH`, `calendar/`, `expenses/`, `pricing/`,
    a second `DELETE`), the SMS Commands (`reply.listing_unknown`) and the
    Farmer analytics' active Listings treat it as gone (`listing_not_found`,
    the same `404` as `PATCH`); `orderable_listings()` and
    `available_listings()` leave it out explicitly too. Orders on it carry
    on as after taking it down: the Order lifecycle never asks whether a
    Listing is on sale. Tests: `farmers/test_listings.py` (`DeletingTests`),
    `farmers/test_listing_delete.py` (HTTP).
  - **`GET listings/` items carry `calendar`** (mobile-app asks ticket 02):
    `listings_with_calendars()` adds `listing_calendar_data()`, the body of
    `GET listings/<id>/calendar/` (`ListingCalendarSerializer`, every field
    null without a calendar; `null` for a calendar of another Crop, which
    that route answers with a 400). The calendars come with
    `select_related("calendar")` and the Crop Stage orderings are read once
    per page (`stage_orderings` in the serializer context), so the number of
    queries doesn't grow with the Listings (`farmers/test_listing_list_calendar.py`).
    `POST`/`PATCH` answers keep the listing object without it.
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
- **Crop Stage** ([farmers/crop_stages.py](../farmers/crop_stages.py)): the
  stage the Farmer reports with `crop_stage` on the calendar endpoint
  (`land_preparation` … `ready_for_delivery`, `delivered`, or `null`). It is
  stored as `CROP_CALENDARS.calendar_status` (an enum ordering) and is never
  worked out from dates; editing dates keeps it. The dashboard shows "Not
  reported" when it is unset and "No calendar" when there is no calendar.
  Nothing waits for a Crop Stage: a Preorder's Payout goes out when the
  Buyer's Payment clears, like any other (ticket 41).
- **Regional Crop Calendar** ([farmers/regional_calendar.py](../farmers/regional_calendar.py),
  `REGIONAL_CROP_SEASONS`, capstone ticket 08): per crop type, any number
  of seasons (area, planting months optional, harvest months, availability
  months optional (the harvest months otherwise), note, source). Months are
  1–12 and a range may cross the new year; constraints keep them in range and
  each range whole. `GET crop-types/<id>/calendar/` returns them with
  sentences ("Tomato is usually harvested in Pampanga from January to
  April.") and a disclaimer; the Farms page's crop calendar dialog shows
  them; a v3 Preorder Listing's `regional_season` is the first season whose
  harvest or availability months include its `harvesting_start` month
  (one query per Preorder Listing in the feed). Informational only: nothing
  checks a Listing's calendar against it.
- **Preorders:** a calendar with an expected quantity and both harvesting
  dates, on a Crop with no stock, lets the Listing take v3 Preorders (§10).
- **Expenses and pricing:** `LISTING_OPERATING_EXPENSES` (tag, amount ≥ 0, date;
  `deleted_at`, a soft delete, soft deletes ticket 01).
  `GET pricing/` suggests a price: total expenses ÷ expected quantity +
  `markup_per_kg`, and gives `reference_price`, the latest Reference Price
  for the Crop's type ([farmers/reference_prices.py](../farmers/reference_prices.py),
  `REFERENCE_PRICES`, capstone ticket 03): not retired, latest
  `observed_on` then latest recorded, with `is_old` once observed more than
  `REFERENCE_PRICE_OLD_AFTER_DAYS` (14) days ago. The Farms page shows it
  beside the suggestion and in the Listing's form, "A reference, not a set
  price." Before a Listing exists (capstone ticket 33), the same object is
  on each `GET crop-types/` item (all crop types' latest prices in one
  `DISTINCT ON` query, `latest_by_crop_type`) and at
  `GET crop-types/<id>/reference-price/`, and the Farms page's Add crop
  dialog shows the chosen crop type's under the crop picker. The markup only feeds this suggestion; buyers are charged
  `listing_price_per_kg`. `CROP_OPERATING_EXPENSES` is the older per-crop table,
  which no API view uses.
- **Orders (farmer view):** v1/v2 orders reserving the farmer's crops, with
  `delivery_status` (not_assigned, awaiting_trip, planned, in_transit,
  completed); and v3 Orders on the Farmer's Listings, which the Farmer
  accepts or declines, and marks Picked Up / Arrived when they carry it
  themselves or the Buyer collects it
  ([farmers/orders_v3.py](../farmers/orders_v3.py)).
- **Analytics** ([farmers/analytics.py](../farmers/analytics.py), capstone
  tickets 04 and 26): `GET analytics/?from=&to=` sums the Farmer's v3 Orders
  over a range of Philippine days (default the last 90, at most 366). Kg sold
  and revenue count each Completed Order on its `completed_at` day (ticket
  26; `proposed_at` when `completed_at` is unset, for Orders completed before
  it was recorded); Orders, Orders by status and estimated revenue on the
  `proposed_at` day. `COUNTED_ON` says so and is in the answer as
  `counted_on`. Two queries: Orders proposed in the range and Orders
  completed in it. Per group (all, each Crop, each month): Orders by status;
  kg sold and revenue from Completed Orders (produce at the Agreed Price less
  the Farmer's Problem shortfall: the Payout amount, no Delivery Fees);
  estimated revenue from Accepted, Picked Up and Arrived Orders; and the same
  for the Preorders among them. It is computed in Python over the range's
  Orders (a Farmer has few), rounding half-up per Order with `money()`.
  Active Listings are counted now, not over the range.
- **Payout number:** one GCash number per Farmer (and per Mover Manager) in
  `PAYOUT_ACCOUNTS` ([shared/payout_numbers.py](../shared/payout_numbers.py)).
  The first one takes effect at once and releases Payouts held for want of a
  number; a change is a `PAYOUT_NUMBER_CHANGES` row that Staff approve or
  reject (at most one pending per Account, enforced by the database), and
  Payouts keep going to the current number until then.
- **No delete endpoints** for farms or crops; Listings, expense lines and
  growth photos are soft-deleted. Soft-delete columns exist and every query
  respects them.

## 10. Buyer domain: marketplace and orders

Code: [businesses/commerce.py](../businesses/commerce.py) (v1/v2) and
[businesses/order_flow.py](../businesses/order_flow.py),
[businesses/order_core.py](../businesses/order_core.py),
[businesses/orders_v3.py](../businesses/orders_v3.py),
[businesses/delivery_fees.py](../businesses/delivery_fees.py),
[businesses/completion.py](../businesses/completion.py),
[businesses/cancellation.py](../businesses/cancellation.py) and
[payments/](../payments/) (v3).

A listing is visible to buyers in the v1 `listings/` feed when all of these hold:

- it is active;
- its crop and farm are not deleted;
- stock is above 0 and the price is at least 0;
- its calendar belongs to the same crop;
- the crop has not expired.

`farmer_id` appears only for verified farmers.

**A Farmer's profile for Buyers** (mobile-app-asks ticket 03,
[businesses/farmer_profile.py](../businesses/farmer_profile.py)):
`GET farmers/<farmer_id>/` takes the feed's `farmer_id` (the Farmer's user
id, which `listing_data` sends only for a verified, undeleted Farmer;
`listing_farmer_id` in `orders_v3.py` is the same id unfiltered). The view
finds the Farmer with `shared.account_api.active_user(id, "Farmer")`, the
same test the authentication classes use, so anything else (removed,
`is_verified` 0 or 2, another role, no such id) is 404 "Farmer not found."
`USERS` has no suspension flag of its own, so a suspended Farmer is covered
only as one who is no longer Verified (or is removed). `farmer_profile_data` builds `farmer_id`, `name` (the
Party name's short form, `party_names.farmer_name(user, first Farm,
short=True)`, since the page names the Farms), `verified` (always true),
`farms` (undeleted, by `farm_id`, each `farm_name` plus `delivery_fees.area`
of its address: barangay, town and province only), `farmer_rating`
(`ratings.summary_of_user_id`, the feed's summary) and `listings`
(`orderable_listings()` of that Farmer, by `listing_id`, through
`listings_v3_data`, so each item is the feed's item). No phone, email,
street, house number, map pin or GPS value reaches the body. HTTP tests:
`businesses/test_farmer_profile.py` (shape, privacy over every key and
value, the 404s, items equal to the feed's, the rating summary).

**A Block hides a Farmer from the Buyer** (business blocks ticket 01,
[shared/blocks.py](../shared/blocks.py); GLOSSARY: Block). A live
`MESSAGE_BLOCKS` row either way between the Buyer and a Farmer (set from
chat, §12) stops new business between them, and every answer is the one
for something that isn't there (owner's decisions of 2026-12-24 in
`.scratch/business-blocks/spec.md`). `available_listings(buyer)` (v1/v2)
and `orderable_listings(now, buyer)` (v3) take the viewing Buyer, optional
so every other caller is unchanged, and leave out Listings whose Farmer
(`crop__farm__user_id`) has a live block with them:
`blocks.without_blocked(queryset, user, *fields)` adds one
`NOT EXISTS (MESSAGE_BLOCKS either way)` per field to the same SQL, so a
feed costs no extra query, none per row, and its `count` agrees. The Buyer
is passed by `GET listings/`, `v3/listings/` (and its `count`),
`v3/listings/<id>/quote/` (the same 404), the v1/v2 proposals `orders/` and
`v2/orders/` and `order_flow.propose` behind `v3/orders/` and each item of
`v3/orders/batch/` (400 "Listing is not available."). `GET farmers/<id>/`
answers 404 "Farmer not found." for a Farmer blocked either way (one
`EXISTS`, after `active_user`). Nothing about hiding is stored, so unblocking
(both, if both blocked) shows everything on the next request. Orders
already made carry on: accept, decline, pay, ratings and an idempotent
replay of a proposal made before the block are untouched. With no block the
answers and query counts are as before (the SQL only gains the
`NOT EXISTS`). HTTP tests: `businesses/test_business_blocks.py` (both
directions, the third Buyer and the other Farmer, unblock, both-blocked,
an Order made before the block through to Payment, every hidden answer
equal to that of a switched-off Listing or a missing Farmer, feed queries
flat in rows).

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
4. Optional Mover (`delivery_company_id`). Its Mover Manager must be verified,
   the buyer needs a business address and the calendar needs a pickup address.
5. Write `ORDERS`, `ORDER_ITEMS` and an `OrderReservation` (`reserved`), and
   reduce the crop stock. Write a `DeliveryAssignment` if a Mover was chosen.
   V2 also writes an `OrderRequest`.

### Reservation states

```mermaid
stateDiagram-v2
    [*] --> reserved: order placed (stock reduced)
    reserved --> cancelled: buyer cancels, only while not on a trip (stock restored)
    reserved --> delivered: the Mover completes the trip
```

`ORDERS.order_status` is **not** maintained by these flows; the reservation
status is the source of truth. The buyer web portal saves a pending order in
`sessionStorage`, so an order with an unknown outcome can be retried with the
same idempotency key.

### v3 Orders: the Order lifecycle

v3 is a separate flow on new endpoints (`/api/businesses/v3/…`,
`/api/farmers/v3/orders/…`, and the Mover's `open-deliveries/` and `v3/…`).
v1/v2 are untouched, and v3 Orders never appear in their lists. A v3 Order
reuses one `ORDERS` row and one `ORDER_ITEMS` row (at the Agreed Price), and
keeps its terms in **`ORDER_TERMS`** (`OrderTerms`, one-to-one with the
Order): Listing, Crop, Farmer, quantity, Agreed Price, Order Status, Pickup
Date, `stock_held`, `is_preorder`, `preorder_taken_kg`, `fulfilment`, `distance_km`,
`delivery_fee`, `decline_reason`, the progress timestamps (`picked_up_at`,
`arrived_at`, `completed_at`), `payment_requested_at` (when the Buyer was
asked to pay on receipt; ticket 39), `payment_reminded_at` /
`payment_overdue_at` (the payment window; ticket 43), `arrival_photo_key`,
`problem_kind` / `problem_reported_at` / `problem_note` (the Buyer's report)
and `problem_settled_at` / `settled_amount` / `farmer_shortfall` /
`delivery_fee_shortfall` (how Staff settled it; ticket 44),
`unchosen_alerted_at` / `unchosen_offered_at`, `switched_to_pickup_at` (when
the Buyer switched an unchosen Delivery to Buyer Pickup) and
`unpaid_block_lifted_at` (Staff lifted the block an Unpaid Order puts on its
Buyer; review fixes of 2026-12-17), and `harvested_at` / `expires_at` (the
Freshness of the harvest its stock was held from, copied from the Crop by
`hold_stock` and, for a Preorder, by `enter_stock`; capstone ticket 01). Every
status change is written to **`ORDER_STATUS_CHANGES`** with who made it
(`buyer`, `farmer`, `mover`, `staff` or `system`), when (the action's `now`)
and an optional note; its `kind` (API `type`, `businesses.0035`) is `status`,
or `switched_to_buyer_pickup` for the switch to Buyer Pickup, which keeps the
Order Status it was made in (architecture ticket 03, Q14). Check constraint
`order_status_change_kind_valid`.

The Order data both sides see (`terms_data` in `order_flow.py`) includes
`freshness` (`order_freshness()`: the held harvest's once `stock_held`, else
the Crop's current harvest; ticket 01; the Mover's Open and chosen
Deliveries carry the same), `farm_name` (the name of the Farm the Crop grows on, or null; UI refresh
ticket 04; the lists load the Farm with the Order through `TERMS_RELATED`, so
it adds no query per Order), `farm_area` (barangay, town and province of
where it is collected, no street), `farmer_name` ("Ana Dela Cruz", or null
without a first or last name) and `farmer_first_name` (UI refresh ticket 19;
read-only, no extra query: `TERMS_RELATED` loads the Farmer and the pickup
address). The Farmer's adds `buyer_name`, the Buyer's Business name (an
annotation, no query per Order). A Mover's chosen Delivery
(`chosen_delivery_data`, `v3/deliveries/`) adds `farm_name`, `farmer_name`,
`farmer_first_name` and `buyer_name`; an Open Delivery names nobody, since
its Mover is not yet a party of the Order. Names go only to the parties of
that Order (the owner's decision of 2026-12-18),
`mover` (name and Manager user id while a Mover holds the Delivery, so the
portals can offer "Message Mover"; a list looks the Deliveries, their
Movers and the Movers' Ratings up once with `order_flow.Carriers(page)`,
performance ticket 04, a single Order with one query),
`pay_by` (when the 24 hours to pay run out, while the Buyer is asked to pay)
and `payment_overdue_at` (ticket 43), `switched_to_pickup_at`, and `problem_kind`, `problem_settled_at`,
`farmer_shortfall` and `delivery_fee_shortfall` (null until settled; ticket
44). `total` is what the Buyer pays: the settled amount once Staff settled a
problem.
The Buyer's adds `payment` (the live Payment: `payments.service.live_payment`,
or `live_payments(order_ids)` once for a list, performance ticket 05),
`withdraw_free_until` (ticket 42),
`unchosen_choice_open` (the Pickup Date choice of ticket 23 is open) and
`unchosen_choice_until` (when it closes: 2 days after the offer, then the
Order is cancelled for the Buyer). The Farmer's (`farmer_order_data` in
`farmers/orders_v3.py`) adds `buyer_record`, the **Buyer's record** (ticket 48).

```mermaid
stateDiagram-v2
    [*] --> proposed: Buyer proposes (no stock held)
    proposed --> accepted: Farmer accepts, sets Pickup Date (stock held, fee fixed)
    proposed --> declined: Farmer declines (reason)
    proposed --> withdrawn: Buyer withdraws
    proposed --> cancelled: Staff
    accepted --> withdrawn: Buyer withdraws (stock and any chosen Delivery released; a Strike if late)
    accepted --> picked_up: Mover or Farmer collects at the Farm, or the Buyer collects a Buyer Pickup (Payment requested)
    picked_up --> arrived: delivered, with a photo (Payment requested)
    picked_up --> completed: a Buyer Pickup's Payment clears (Farmer Payout sent), or Staff settle a reported problem at nothing
    arrived --> completed: the Payment clears (both Payouts sent), or Staff settle a reported problem at nothing
    accepted --> cancelled: Staff, or the Buyer when no Mover chose it (free, no Strike)
    accepted --> lapsed: a Buyer Pickup not collected within 3 days after its Pickup Date (Buyer Strike)
    picked_up --> cancelled: Staff
    arrived --> cancelled: Staff (e.g. a reported problem)
    arrived --> unpaid: Staff, once the Payment is overdue
    picked_up --> unpaid: Staff, once a Buyer Pickup's Payment is overdue
```

Declined, Withdrawn, Lapsed, Completed, Cancelled and Unpaid are final.
There is no Paid status (ticket 41; migration `businesses/0021` moved any
Paid Order back to Accepted, keeping its history and Payment), and nothing
lapses unpaid. Lapsed means a Buyer Pickup never collected (ticket 45; older
Orders may carry ticket 10's unpaid lapse). Unpaid means Staff closed an
Order the Buyer never paid for (ticket 43). `ORDER_TERMS.status` has a check
constraint on these values.

**One Order lifecycle** (architecture ticket 03; spec decisions Q13–Q17):
[businesses/order_flow.py](../businesses/order_flow.py) makes every Order
Status change, and only its `_record()` writes `ORDER_STATUS_CHANGES` (with
`changed_at` and `ORDERS.updated_at` at the action's `now`;
`order_core.record` is gone, and `test_order_lifecycle.py` fails if any
other module writes the history). Its operations: `propose`, `accept`,
`decline`, `withdraw`, `mark_picked_up`, `mark_arrived`,
`collect_buyer_pickup`, `mark_paid` and `complete` (paying, or Staff
settling a Problem at nothing, `problems.settle_problem`), `cancel`,
`close_unpaid`, `lapse_uncollected`, `cancel_unanswered_offer` and
`choose_after_unchosen` (the Buyer's cancel or switch to Buyer Pickup).
Callers only say who, which Order and what: the views
(`businesses/orders_v3.py`, `farmers/orders_v3.py`,
`movers/open_deliveries.py`, `movers/trips_v3.py`, `payments/views.py`), the
SMS Commands, the Staff pages (`dashboard/marketplace_orders.py`) and the
`process_order_deadlines` sweeps (`lapses.lapse_uncollected_pickups`,
`movers.releases.cancel_unanswered`, which find, lock and re-check each due
Order and hand it over with their `now`). Each operation runs in a
transaction that locks the `ORDER_TERMS` row (`locked_terms`, `SELECT … FOR
UPDATE`) and asks the Order policy (`require`); `propose` locks the Buyer's
`USERS` row first. Views turn `OrderFlowError` into a response (409 by
default; 400 for bad input; 404 for not found; `{"field": [msg]}` when the
error names a field).

- **`now` once** (Q17): each operation takes `now=None` and reads the clock
  once if none is given, then hands that `now` to the Order policy, the New
  Commitment gate, the Strike module (`strike_buyer`/`strike_mover(...,
  now)`: `BUYER_STRIKES`/`STRIKES.created_at` default to the clock instead of
  `auto_now_add`, `businesses.0035`, `logistics.0019`, no schema change),
  Trip progress (`released_at`, a removed Trip's `deleted_at`), the audit
  (`log_staff_audit_change(..., now)`) and every timestamp it sets. Tests
  state the time (`test_order_lifecycle.py`). Notifications keep their own
  `created_at` (when they were sent; ticket 06 reworks notices).
- **One ending checklist** (Q13): `_end(terms, Ending, now)` runs, in this
  order, (1) give back stock (`release_stock`, when the Order ends from
  Proposed or Accepted: the produce never left the Farm), (2) free the
  Delivery (`movers.deliveries.release_delivery`, whose Trip moves on without
  it; every ending but Unpaid, whose carrier stays on record and is told),
  (3) record the status and its cause, (4) the Buyer's Strike if due
  (`strikes.strike_buyer`), (5) the audit (`order_audit.audit_order_ended`),
  (6) the notices. Each of the six endings only states an `Ending`: the
  status, who (`by`, `role`, `caused_by`, `staff_user`), the cause (`note`),
  the Strike due (`strike`, or none), the audit's `details` (`STRIKE_GIVEN`
  where the audit says whether one was given) and its notices (`tell`):

  | Ending | Status, cause | Strike | Stock, Delivery |
  |---|---|---|---|
  | `withdraw` (Buyer) | Withdrawn | `late_withdrawal` from 24 h before the Pickup Date | back, freed |
  | `cancel` (Staff) | Cancelled, Staff's note | `staff_cancellation` if Staff choose | back before pickup; freed |
  | `lapse_uncollected` (system) | Lapsed, not collected | `uncollected_pickup` | back |
  | `close_unpaid` (Staff) | Unpaid, Staff's note | none (the late-payment one was given) | kept; carrier kept |
  | `cancel_unanswered_offer` (system) | Cancelled, Buyer didn't answer | none | back |
  | `choose_after_unchosen` cancel (Buyer) | Cancelled, no Mover chose it | none | back |

  `test_order_lifecycle.py` reads each ending's writes and checks every step
  happened, in that order.
- **The switch to Buyer Pickup** (Q14, `_switch_to_buyer_pickup`) changes
  fulfilment and fee and writes a `switched_to_buyer_pickup` history entry
  (by the Buyer, note "No Mover chose the Delivery"), beside its audit entry.
  The Buyer's and Farmer's `history` items carry it with `type`; the portals'
  timeline shows "Switched to Buyer Pickup" and their steps and tracker skip
  it; the Staff Order page shows it in History. `with_open_since` counts
  status entries only.
- **Trips advance inside the lifecycle** (Q15): `mark_picked_up` and
  `mark_arrived` call `movers.trips.advance_trip_of(order_id, now)`
  in the same transaction, so a Delivery on a Trip moves its Trip In transit
  or Completed wherever it is marked from; the Mover views no longer call
  `advance_trip`.

**One rule says what each party may do** (architecture ticket 01):
[businesses/order_policy.py](../businesses/order_policy.py). Given an Order's
terms, the viewer (`Viewer(role, mover_id, ratings_due, can_lift_block)`:
Buyer, Farmer, Mover or Staff), a few `Facts` read outside the terms (a
pending Payment's start, a succeeded Payment, who holds the Delivery and on
which Trip; `facts_by_order` loads them for a page in three queries) and
`now`, `available_actions()` returns the viewer's **Available Actions**:
Buyer `withdraw`, `unchosen_choice`, `collect`, `pay`, `report_problem`,
`photo`; Farmer `accept`, `decline`, `picked_up`, `collected`, `arrived`,
`photo`; Mover `choose`, `add_to_trip`, `picked_up`, `arrived`, `give_back`,
`photo`; Staff `settle_problem`, `lift_block`, `close_unpaid`,
`record_no_show`, `cancel`. Each carries `available` and, when it is only
briefly out of reach, a `reason` (`payment_in_progress`, or the New
Commitment gate's `ratings_due`, `payment_overdue`, `unpaid_block`), a
`deadline` (`pay_by`,
`free_until`, `collect_by`, `choice_until`) and a `consequence` (`strike`,
`late_strike`, `lapses`, `cancelled`, with English text in Manila time). An
action that can't be taken at all is left out. Each rule is a plain function
of `(terms, viewer, facts, now)` that returns `Allowed`, `Held(reason)` or
`Refused(message, status, field)`, with the transitions' own messages, so
`require(terms, viewer, action, now, facts)` is how **every transition
refuses**: it raises the `OrderFlowError` the endpoint always gave, and a held
action raises its reason's text with 409 (a Problem can't be reported while a
Payment is in progress, Q3). The rules hold the timing constants
(`PAYMENT_WINDOW`, `PAYMENT_IN_PROGRESS`, `ANSWER_WITHIN`, `COLLECT_WITHIN`)
and the shared helpers (`awaiting_status`, `pay_by`, `problem_open`,
`collect_by`, `choice_until`) that `order_flow.py`, `payment_window.py`,
`problems.py` and `movers/releases.py` read. A Mover's `choose` and
`add_to_trip` are held with `Viewer.waits`, the New Commitment gate's reason,
which `mover_viewer` asks (see "New Commitments" below); the operations
themselves ask the gate before the policy. Table tests with explicit times
and no clock patching: `businesses/test_order_policy.py`. The SMS `ORDERS`
reply names each Order's next SMS Commands from the Farmer's Available
Actions (architecture ticket 10, §12).

**One check for New Commitments** (architecture ticket 02; GLOSSARY: New
Commitment): [businesses/new_commitments.py](../businesses/new_commitments.py).
`gate(user, commitment, now=None)` raises `NewCommitmentRefused(code,
message, orders)` unless the person may make that commitment now;
`refusal()` returns it instead. `COMMITMENTS` is the list, and each name is
asked by its own operation inside its own transaction, before anything else
it checks (after the request's field validation and, for a proposal, after an
idempotent replay, which commits to nothing new):

| Commitment | Operation |
|---|---|
| `PROPOSE_ORDER` | `order_flow.propose` (v3 `orders/`, `orders/batch/`), `commerce.OrdersView.post` (`orders/`, `v2/orders/`) |
| `POST_LISTING` | `farmers.listings.post` and `check_post` (API, `LIST`) |
| `CHANGE_LISTING` | `farmers.listings.change` and `check_change` (API, `STOCK`, `PRICE`) unless `ListingChange.takes_down_only()`; `ListingPricingView.patch`, `ListingCalendarView.patch` |
| `CHOOSE_DELIVERY` | `movers.open_deliveries.choose` |
| `CHOOSE_GROUP` | `movers.consolidation_groups.choose_group` |
| `PLAN_TRIP` | the Trip module: `movers.trips.plan_trip` (`v3/trips/`), `plan_v1_trip` (`trips/`) |

It refuses, in this order: `ratings_due` (`ratings_due.due(user)`, the
refusal carrying those Orders); then, for `PROPOSE_ORDER` only,
`payment_overdue` (`has_overdue_payment`: an Order awaiting Payment with
`payment_overdue_at`) and `unpaid_block` (`has_unpaid_block`:
`order_core.unpaid_blocks()`). It imports only `order_core` and
`ratings_due` (a layer in `test_import_order.py`), so `order_flow` and
`order_policy` import it at the top. Taking a Listing down (in the app or
with SMS `OFF`), accepting or declining, the steps of an Order or Trip under way, paying, Problems, giving
back and everything else never ask it. **Adapters only translate:**
[businesses/new_commitment_api.py](../businesses/new_commitment_api.py) is
DRF's `EXCEPTION_HANDLER`, so a refusal raised from any view answers 403
`{"code": "ratings_pending", "detail", "count", "orders"}` (Ratings Due, as
since ticket 40) or 409 `{"detail", "code"}` (the Buyer's blocks, same
messages as before), and rolls the request back; the batch catches the
Buyer's blocks per item (`flow_error_body`, with `code`) and lets Ratings Due
refuse the whole batch. By text, `farmers.sms_ratings.command_refused`
turns it into the rate prompt (`rating.first`/`rating.first_many`); `LIST`,
`STOCK` and `PRICE` also call `refuse_if_waiting` before sending a code, and
their `YES` actions catch the operation's refusal. Tests:
`businesses/test_new_commitments.py` (the gate, each operation, every
endpoint's answer), `businesses/test_ratings_due.py` (per screen, kept as a
safety net), `farmers/test_sms_ratings.py` (by text),
`tools/demo/test_seed.py` (the demo world never trips it).

Every Order projection carries the list as `actions` (`AvailableAction.data()`:
`{action, available, reason, deadline, consequence}`): the Buyer's
`buyer_order_data`, the Farmer's `farmer_order_data`, the Mover's
`open_deliveries_data`, `chosen_delivery_data` and each Delivery of a
Consolidation Group, and the Staff Order page, whose template draws its
buttons from it (Cancel and Close as Unpaid stay on the page, disabled with
the reason, while a Payment is in progress). The Buyer's
`withdraw_free_until`, `unchosen_choice_open`/`_until` and `pay_by` hints are
now read from the same actions and stay for the mobile app (Q6). HTTP tests:
`businesses/test_available_actions_api.py`.

**Imports point one way** (ticket 51): `order_core.py` (`OrderFlowError`,
`money`, `produce_total`, `full_total`, `payment_total`, `crop_label`,
`locked_terms`, and the queries `in_awaiting_status`,
`awaiting_payment`, `unpaid_blocks`, still importable from `order_flow.py`)
imports no flow module; `order_notices.py` (architecture ticket 06, on
`order_core.py` and `strikes.py`; the Ratings raise Order events too, and
the gate asks them, so it sits below the gate); `new_commitments.py` (on `order_core.py` and
`ratings_due.py`), `order_policy.py` (on `order_core.py`,
`new_commitments.py` and `strikes.py`), the Trip module `movers/trips.py`
(planning, and `advance_trip`, `advance_trip_of`, `leave_trip`,
`mark_released`; on `new_commitments.py` and `order_policy.py`),
`movers/deliveries.py` (`active_delivery`, `release_delivery`, on
`trips`), `payments/payouts.py` and `completion.py` (`who_carried`,
`farmer_and_carrier`) build on it; the lifecycle, `order_flow.py`, on those;
`cancellation.py` (`Requester`), `problems.py`, `payment_window.py`,
`lapses.py` and `movers/releases.py` on `order_flow.py`. Every import is at the top of
its module; `businesses/test_import_order.py` imports each one first in a
fresh interpreter and fails on a cycle or an import inside a function.

**Fulfilment rules live on the choice** (ticket 49):
`OrderTerms.Fulfilment.delivered` (the Farmer or a Mover carries it, so it
has a Delivery Fee; a Buyer Pickup is collected) and `.paid_at` (the Order
Status in which the Buyer is asked to pay: Arrived, or Picked Up for a
Buyer Pickup). `terms.fulfilment_rules` gives them for a stored Order.
`propose`, `accept`, `check_payable`, `awaiting_status`,
`in_awaiting_status`, `full_total`, the quote, the Farmer's Picked Up and
the dashboard's settle form ask these rather than compare with Buyer Pickup.

- **Propose:** answers a known idempotency key first, then checks stock (or
  Preorder room), quotes the Delivery Fee, writes the rows and notifies the
  Farmer (`order.proposed`). `idempotency_key` (per Buyer, in
  `businesses_orderrequest`, shared with v2) makes retries safe: the same key
  and payload fingerprint returns the first Order, even after the Listing
  closed; a different payload gives 409.
- **Propose several at once** (`OrdersV3BatchView`, capstone ticket 07):
  `POST v3/orders/batch/` runs `propose` for each item (1 to 20, each with
  its own idempotency key) inside one outer transaction. Each `propose` is
  its own savepoint, so every item is checked and its error kept in place;
  if any failed, `transaction.set_rollback(True)` drops every Order, key and
  `on_commit` notification. The answer's status is the failed items' common
  status (409 for the Overdue and Unpaid blocks, 503 for no road distance),
  else 400. The Orders are independent once made; the Order model is
  unchanged.
- **Accept:** Pickup Date not in the past; Proposed only; holds the stock
  (409 if it is gone), or for a Preorder checks the 80% cap and the harvesting
  window under a lock on the Crop; re-prices the Delivery Fee from the current
  Rate Card with the stored distance and fixes it; notifies the Buyer
  (`order.accepted`) of what they will pay once they have the produce.
- **Decline / withdraw:** Decline is Proposed only. Withdraw is Proposed or
  Accepted and releases held stock and any Delivery a Mover chose (leaving its
  Trip). Each notifies the other party, and the Mover if there was one.
  Withdrawing an Accepted Order less than 24 hours before the start of its
  Pickup Date gives the Buyer a Strike (ticket 42, below). A withdrawal is
  audited `ORDER_WITHDRAWN_BY_BUYER` (ticket 37, §16).
- **Buyer Pickup, paid at pickup** (ticket 39, the first slice of ADR 0005):
  nothing is owed on acceptance. `order_flow.collect_buyer_pickup()` (the
  Farmer's `picked-up/`) moves an Accepted Buyer Pickup to Picked Up, sets
  `picked_up_at` and `payment_requested_at`, and notifies the Buyer
  (`order.payment_requested`, produce only: `payment_total()` never adds a
  Delivery Fee to a Buyer Pickup). `check_payable()` lets the Buyer pay a
  Buyer Pickup only while it is Picked Up. When the Payment clears,
  `mark_paid()` completes it through `order_flow.complete()` (recorded by
  `system`, `order.completed`), and the Farmer's Payout is scheduled in the
  same transaction.
- **Delivered Orders, paid on arrival** (ticket 40, ADR 0005): nothing is owed
  on acceptance, and a Mover's Order is an Open Delivery at once.
  `mark_picked_up()` takes an Accepted Order (the Mover on a Trip, or the
  Farmer who delivers). `mark_arrived()` (with the photo) sets `arrived_at`
  and `payment_requested_at` and notifies the Buyer (`order.payment_requested`,
  produce plus Delivery Fee). `check_payable()`
  lets the Buyer pay a delivered Order only while it is Arrived with no
  reported problem. When the Payment clears, `mark_paid()` completes it
  (recorded by `system`) and both Payouts are scheduled in that transaction:
  the Farmer's, and the Delivery Fee to whoever carried it. Paying is the
  Buyer's only confirmation of receipt: there is no `confirm/` endpoint and
  no `confirm_by`, and nothing completes by itself (ticket 41). A Payment
  that clears when the Order can't be paid any more (withdrawn, cancelled, or
  already completed by another Payment) makes `mark_paid()` raise, and the
  Payment is flagged `needs_attention` for Staff (ticket 47). A reported
  Problem pauses the Payment until Staff settle it (ticket 44, below). A
  Payment that clears while a Problem is open, or for an amount Staff have
  since settled away from, completes nothing and makes no Payouts:
  `apply_charge_event` marks it `failed` with `needs_attention` and a reason,
  and changes nothing else, so the Buyer can still pay what Staff settle at
  (`mark_paid()` also refuses an open Problem).
- **The payment window** (ticket 43,
  [businesses/payment_window.py](../businesses/payment_window.py)): the Buyer
  has 24 hours (`PAYMENT_WINDOW`) from `payment_requested_at` to pay.
  `awaiting_payment()` is every Order asked to pay and not yet paid (Arrived,
  or a Picked Up Buyer Pickup, with no Problem waiting for Staff: a reported
  Problem pauses the window, and settling it starts a fresh one). It builds
  on `in_awaiting_status()`, the query form of `awaiting_status()`, which
  leaves out soft-deleted Orders; the dashboard's `open_problems()` uses it
  too. `process_order_deadlines` runs two sweeps, each locking one
  Order at a time with `SKIP LOCKED` and stamping it, so a second run does
  nothing: `remind_due_payments()` sends `order.payment_reminder` once, 4
  hours before the end (`payment_reminded_at`); `flag_overdue_payments()`,
  once they run out, sets `payment_overdue_at`, records a `late_payment`
  Buyer Strike, sends the Buyer `order.payment_overdue` and emails Staff
  (`STAFF_ALERT_EMAILS`) one line per newly overdue Order. The Order stays
  Arrived (or Picked Up) and a late Payment completes it as usual. While a
  Buyer has such an Order (`new_commitments.has_overdue_payment()`), the New
  Commitment gate makes every proposal answer 409 `payment_overdue`.
  Staff may then close it as Unpaid (`order_flow.close_unpaid()`, an ending
  of the Order lifecycle; dashboard, audited
  `ORDER_CLOSED_UNPAID_BY_STAFF`): it becomes **Unpaid**, `check_payable()`
  refuses it, money that clears later is flagged `needs_attention`, and nobody
  is paid. Closing is refused while a Payment is in progress
  (`payment_in_progress()`: a `pending` Payment started in the last hour,
  `PAYMENT_IN_PROGRESS`; the one rule Staff cancelling and reporting a
  Problem use too). **A closed Order keeps blocking** (decision of
  2026-12-17): `has_unpaid_block()` makes the gate answer 409 `unpaid_block`
  ("closed as Unpaid") until Staff lift it on the Order's page
  (`lift_unpaid_block()`, a note required, audited
  `BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF`, permission
  `businesses.lift_unpaid_block`). The Order stays Unpaid and the Strike
  stays for Staff to judge the Account.
- **No unpaid lapse, no automatic completion** (ticket 41): ticket 10's lapse
  of Orders unpaid 24 hours after acceptance and ticket 22's completion 24
  hours after arrival are gone. `python manage.py process_order_deadlines`
  runs the remaining deadlines (§16) and must be scheduled **every 15
  minutes**.
- **Uncollected Buyer Pickups lapse** (ticket 45,
  [businesses/lapses.py](../businesses/lapses.py)): the Buyer has the Pickup
  Date and the 3 days after it (`COLLECT_WITHIN`, local dates). From the
  following day, `lapse_uncollected_pickups()` (run by
  `process_order_deadlines`) hands each Accepted Buyer Pickup to the Order
  lifecycle's `lapse_uncollected()`, which makes it **Lapsed**
  (role `system`, note "Not collected within 3 days after the Pickup Date"),
  returns its stock, records an `uncollected_pickup` Buyer Strike and sends
  the Buyer and Farmer `order.lapsed`. Each Order is locked and re-checked in
  its own transaction, so it lapses, and gives its Strike, once. A Delivery
  the Buyer switched to Buyer Pickup (§11) has the day of the switch and 3
  more instead (`switched_to_pickup_at`), if that ends later, so a late
  switch never lapses at once; its note says "after switching to Buyer
  Pickup". Nothing was
  paid, so no money moves. Each lapse is audited `ORDER_LAPSED`, caused by
  `system` (ticket 37, §16).

**Preorders.** `is_preorder_listing()` is true when the Crop has no stock but
the calendar has `expected_quantity_kg` > 0 and both harvesting dates.
`orderable_listings()` (the v3 feed) includes these; the v1 feed does not.
Accepted Preorders on one Crop may take at most 80% (`PREORDER_CAP`) of the
expected quantity, checked at proposal and again at acceptance. The Pickup
Date must fall within the harvesting window. Until the harvest is entered
no stock is taken for a Preorder.

**Browse filters** ([businesses/listing_filters.py](../businesses/listing_filters.py),
capstone ticket 06). `ListingsV3View` passes the query parameters to
`clean()`, whose `ListingFilters` serializer checks them (`category`,
`crop_type_id`, `province`, `municipality_city`, `kind`, `min_kg`,
`max_price`, `harvest_from`, `harvest_to`, `freshness`, `sort`; empty
means not sent; a 400 names each refused one), and `arranged()` narrows
`orderable_listings()` with AND, then sorts. Province and town names are
checked against the Region III catalogue (`dashboard.region3.geography()`,
case ignored, the catalogue's spelling kept) and matched, case ignored, on
the address `farm_area` shows: the calendar's pickup address, else the
Farm's. `kind=available` is stock above 0; `preorder` the rest of the feed.
Harvest dates keep Preorder Listings whose window overlaps the range and
leave out Listings with stock. Two filters run in Python on what the
database has narrowed: `min_kg` (a Preorder Listing's room is
`preorder_room()`, 80% of the expected quantity minus committed Preorders)
and `freshness=fresh` (`crop_freshness()`, Manila days). `sort=harvest`
annotates stock-first, then the latest stock harvest, then
`harvesting_start`. Each v3 Listing item names its `crop_type_id` and
`category` for the filters, and `category_name` (ticket 25). `category` is
checked against the active Produce Categories (`produce_categories.is_active`;
a retired or unknown key is refused with the same words a fixed choice gave,
`"<key>" is not a valid choice.`), and `GET v3/produce-categories/`
(`ProduceCategoriesV3View`) lists them for the app's filter. The Buyer web
Marketplace asks it once, before its first `v3/listings/` request, and fills
the Category select from it (the page itself is rendered without the
database).

**Preorders take their stock at harvest** (ticket 26). Every stock entry or
edit from the Farmer (`PATCH /api/farmers/listings/{id}/` with
`available_stock_kg`, or SMS `STOCK`) goes through `enter_stock()`, which
the Listing module's `change` calls (`farmers/listings.py`, imported at
the top since architecture ticket 05). It locks the Crop's
accepted Preorders not yet fully taken (`waiting_preorders()`, oldest
acceptance first), then the Crop, sets the entered stock and, if it is above
zero, takes each Preorder's remaining quantity from it. What was taken is kept
in `ORDER_TERMS.preorder_taken_kg` (a check keeps it between 0 and
`quantity_kg`), so editing the stock again, or two edits at once, never takes
a Preorder twice; the next edit simply sets what is left for ordinary Orders.
If the harvest is smaller than the Preorders, stock goes to zero, the short
Preorders keep their partial take, the Farmer gets `preorder.short` and Staff
are emailed (`STAFF_ALERT_EMAILS`) to settle the shortfall by hand; a later
stock entry finishes a short Preorder first. A Preorder proposed before the
harvest but accepted after it holds its stock at acceptance like an ordinary
Order (409 if there is not enough). Withdrawing, lapsing or cancelling it
before pickup returns exactly `preorder_taken_kg` through `release_stock()`.

**Who carries the Order** (`fulfilment`, fixed at proposal): `buyer_pickup`
when the Buyer chooses Buyer Pickup; `farmer_delivers` when the Listing's
`farmer_delivers` is set and the Buyer chooses delivery; otherwise `mover`.

**Delivery Fee** ([businesses/delivery_fees.py](../businesses/delivery_fees.py),
ADR 0004):

- Fee = `base_fee + per_km_rate × distance_km`, rounded half-up to 0.01, using
  the smallest `RATE_CARD_BANDS` row whose `max_weight_kg` fits the quantity.
  An Order heavier than the largest band gets 400 ("… cannot be delivered;
  choose Buyer Pickup instead.").
- Distance runs from the Farm's map pin (the calendar's pickup address, else
  the Farm's address) to the map pin of the Buyer's first non-deleted Business
  with an address (`business_address(buyer)`, lowest `business_id` first).
  A list loads the Businesses of every row's Buyer in one query with
  `with_business_addresses(queryset, buyer="order__buyer")` (a prefetch that
  `business_address` reads; performance ticket 03). Open Deliveries
  (`movers.open_deliveries.open_deliveries()`, so also the Consolidation
  Groups, their filters and the Buyer's `consolidated_with` counts) and a
  Mover's Deliveries (`deliveries_of`) use it; any other caller still makes
  one query, with the same answer.
- Buyer Pickup has no fee and makes no distance lookup.
- The quote at proposal is stored on `ORDER_TERMS`; acceptance re-prices from
  the current Rate Card with the stored distance and then the fee never
  changes. `ORDERS.total_payment` = produce at the Agreed Price + fee.
- `GET v3/listings/<id>/quote/` returns the same numbers before proposing.
- **ETA** (capstone ticket 02, [businesses/eta.py](../businesses/eta.py)):
  the travel time is stored as `ORDER_TERMS.travel_minutes` beside
  `distance_km` at proposal and kept with it at acceptance (cleared with it
  when an unchosen Delivery switches to Buyer Pickup). `order_eta(terms)`
  gives `eta` on the Buyer's and Farmer's Order and the Mover's Deliveries:
  Accepted → the Pickup Date with no clock time ("the same day as pickup");
  Picked Up → `picked_up_at + travel_minutes`; otherwise, a Buyer Pickup, or
  no travel time → `None`. Always `estimate: true` (Delimitation 6).

**Road distance** ([shared/routing.py](../shared/routing.py), ADR 0003,
ADR 0006): `road_route(origin, destination)` asks the sources in
`ROUTING_PROVIDERS` in turn and returns a `RoadRoute`: km to 2 decimals and
the travel time in whole minutes, rounded up (OpenRouteService
`summary.duration`, OSRM `routes[0].duration`; `None` when the source sent no
usable time, which never blocks the fee). `road_distance_km` gives the km
alone.
`openrouteservice` posts the two `"lat, lng"` pins to OpenRouteService
(driving-car) when `OPENROUTESERVICE_API_KEY` is set. `osrm` asks
`OSRM_URL`'s `/route/v1/driving/` with a 350 m snapping radius per pin, the
same limit OpenRouteService uses, so a pin far from any road is refused rather
than snapped to a distant road. Each call has a 10 s timeout and sends a
User-Agent. A source that is not configured is skipped. One that is down or
refusing is logged as a warning and the next is asked. An answer of "no road
route" (OSRM `NoRoute` or `NoSegment`) ends the search. The result is cached
for **7 days** per pair of pins in the shared cache (key `road_route:`, km
and minutes together), whichever source gave it.
It never guesses: no configured source, every source down, a bad or missing
pin or no route raises `RoutingError`. No configured source or every source
down raises its subclass `RoutingUnavailable`, which the fee code turns into
503; the rest are 400. Each carries a `code` the fee refusals answer beside
the words (`map_pin_missing`, `map_pin_invalid`, `no_road_route`,
`road_distance_unavailable`; §6 "Codes beside the words the app matches"). Wherever a distance is shown,
`route_attribution` carries "© OpenStreetMap contributors", as the licence
requires: on the Buyer's quote, the Buyer's and Farmer's Order, the Mover's
Open and chosen Deliveries and v3 Trips. The portals show it beside the
distance (`ordersV3.roadDistance()` in `shared/orders_v3.js`).

**Rate Card** (`RATE_CARD_BANDS`, `RateCardBand`): maximum weight (unique),
base fee and per-km rate. Migration `businesses.0013` seeds the ADR 0004
starting rates only when the table is empty (≤20 kg ₱49 + ₱6/km; ≤300 kg
₱115 + ₱20/km; ≤600 kg ₱200 + ₱20/km; ≤1000 kg ₱280 + ₱20/km; ≤5000 kg
₱1600 + ₱36/km). Staff edit it on the dashboard (§13). Values round half-up
to 0.01 (`49.125` is saved as `49.13`). A save reads the bands with
`select_for_update()` inside its transaction (`dashboard/rate_card.save_rate_card`),
so two Staff saving at once take turns and each audit entry's "before" values
are the ones the save actually replaced.

### Payments (ADR 0002)

Farm to Home collects one **Payment** per Order (produce at the Agreed Price
plus the Delivery Fee) and splits it into **Payouts**. The
[payments/](../payments/) app is the payment layer:

- **Only [payments/xendit.py](../payments/xendit.py) knows Xendit** (URLs,
  field names, webhook formats). Everything else calls
  `payments.gateway.get_gateway()` and the payments services. Changing gateway
  means replacing that one module.
- **Fake GCash for development** (`PAYMENTS_GATEWAY=fake`,
  [payments/fake_gcash.py](../payments/fake_gcash.py),
  [payments/fake_gcash_views.py](../payments/fake_gcash_views.py)): a second
  gateway with the same two methods. `get_gateway()` returns it only when
  `DEBUG` is on, because its pages let anyone with the link mark a Payment
  paid. `pay/` returns a `checkout_url` to
  `GET /api/payments/fake-gcash/<reference_id>/` on the server the Buyer came
  from. That page shows the amount and a QR code (drawn with `segno`, a
  development requirement) of the same page with `?from=qr`; scanning it
  opens a phone version with Pay and Decline. Paying or declining builds a
  `ChargeEvent` (event id `fake:<reference>:<status>`, so pressing twice
  changes nothing) and calls the same `apply_charge_event` as a Xendit
  webhook, so the Order completes and Payouts go out exactly as they would
  for real. The page that started the payment refreshes every 3 seconds and
  sends the Buyer back to `PAYMENT_RETURN_URL`/the dashboard with
  `?payment=success|failed`. Fake Payouts are accepted at once and stay
  `sent` until marked Received or Failed on
  `GET /api/payments/fake-gcash/payouts/`, which applies a `PayoutEvent`
  through `apply_payout_event`. Both pages answer 404 unless the fake gateway
  is the configured one. To scan from a phone, run the server on
  `0.0.0.0:8000`, add the computer's network address to `ALLOWED_HOSTS` and
  open the dashboard at that address (the page says so when opened on
  `localhost`).
- **Live-mode gate:** `get_gateway()` raises `PaymentsUnavailable` (503 on
  `pay/`; Payouts just stay pending) when `XENDIT_SECRET_KEY` is
  unset, or when it is not a test key (`xnd_development_…`) and
  `PAYMENTS_LIVE_MODE` is off. Real money waits for the legal opinion
  (ticket 16).
- **Charges:** `POST /ewallets/charges` (`channel_code: PH_GCASH`,
  `ONE_TIME_PAYMENT`, Basic auth with the secret key, our reference as the
  `Idempotency-key`). Payouts use the **Payouts API v2** (`POST /v2/payouts`).
  v3 makes no refunds (ticket 47). Amounts go out exactly
  as stored: `exact_amount()` refuses a float, and `json_body()` writes the
  Decimal as a JSON number (`629.00`) without converting it to float. ⚠ None of these has been
  called against Xendit: check the field names and the webhook events in the
  sandbox before go-live.

**Starting a Payment** (`payments/service.start_payment`, `pay/`): in one
transaction, lock the Order, refuse it unless it is an Arrived delivered Order
or a Picked Up Buyer Pickup with no problem waiting for Staff
(`check_payable`), return a still-pending Payment for the amount owed as is
(no second charge), retire a pending one that never reached the gateway or
is for an amount the Buyer no longer owes (Staff settled a problem since,
ticket 44), and create a
`PAYMENTS` row with reference `fth-order-<id>-<random>`. The gateway is called
**after** the transaction, so no row stays locked on the network. A gateway
error marks the Payment failed (502); the Buyer can try again. The database
allows at most one pending-or-succeeded Payment per Order
(`uq_one_live_payment_per_order`).

**The webhook** (`POST /api/payments/xendit/webhook/`, `payments/views.py`)
believes only requests whose `x-callback-token` equals
`XENDIT_CALLBACK_TOKEN` (constant-time compare), and is throttled per IP
(`payment_webhook_ip`, §18). It is dispatched as a charge or Payout event; a
refund webhook (`ewallet.refund…` or an `ewr_` id, from a refund Staff made by
hand in Xendit) is never read as a charge and is answered `ignored`. Each
handler first finds what the event is about; an event about something unknown
is answered `409` and **not remembered**, so Xendit's retry is applied (a
confirmation can beat our own save of the gateway's id). Otherwise the event is stored in `PAYMENT_GATEWAY_EVENTS` (unique
per gateway and `webhook-id`, `payments/events.py`) **in the same transaction
that applies it**: a repeat is a no-op, and if applying it fails nothing is
remembered and the retry is processed.

- **Charge succeeded:** lock the Order, then the Payment; check the Xendit
  charge id, amount and currency; `order_flow.mark_paid` makes an Arrived
  delivered Order, or a Picked Up Buyer Pickup, **Completed exactly once**
  (recorded by `system`, `order.completed`). The Delivery Fee Payout
  (`complete()`) and the Farmer's Payout are scheduled in the same
  transaction. Money for an Order that can't be paid any more (withdrawn or
  cancelled meanwhile, or already Completed) leaves the Order alone, schedules
  no Payout, and flags the Payment `needs_attention` (outcome `flagged`).
  Nothing is refunded: Staff sort it out by hand and mark it sorted out on
  Marketplace Orders (ADR 0005, ticket 47).
- **Charge failed:** the Payment fails and the Order stays as it was
  (Arrived or Picked Up), so the Buyer can pay again.

### Payouts

Payouts follow one pattern: a row is written inside the business
transaction, and the gateway is called only **after commit**
(`transaction.on_commit`). Each attempt gets its own reference, which is also
the gateway's idempotency key, so resending an interrupted attempt can never
pay twice. `process_order_deadlines` sends anything left pending and resends
attempts stuck in `sending` for 10 minutes or more with the same reference.

**Payouts** ([payments/payouts.py](../payments/payouts.py), `PAYOUTS`, one
per Order and kind, enforced by the database):

```
no_number (recipient has no Payout number; notified once, by email too)
pending -> sending -> sent -> succeeded ("Paid out")
                   \-> failed (Staff retry: a new attempt, a new reference)
cancelled (old rows only: ticket 24 cancelled Payouts; nothing sets it now)
```

- **`farmer`** (quantity × Agreed Price) is created when the Buyer's Payment
  clears and completes the Order. A Preorder's goes out at once too, since the
  Buyer already has the produce (ticket 41 removed the wait for Ready for
  Delivery and the `waiting` status; migration `payments/0004` made any
  waiting Payout pending).
- **`delivery_fee`** is created when the Buyer's Payment completes the Order
  and goes to whoever carried it: the Mover Manager's Account, or the Farmer
  for Farmer-delivered Orders. A zero fee (Buyer Pickup) pays nothing. An
  Order Staff settle at nothing (a reported problem) pays no one.
- **A settled problem** (ticket 44): the Farmer's Payout is the produce less
  `farmer_shortfall`, and the Delivery Fee Payout the fee less
  `delivery_fee_shortfall`; a Payout that comes to nothing is not created.
  A Payment that clears for another amount than the Buyer now owes (one
  started before the settlement) is flagged `needs_attention`, left failed so
  it isn't live, and completes nothing; the Buyer can still pay.
- References are `fth-payout-<id>-<attempt>`. The recipient's current Payout
  number is copied onto each attempt. A `payout.*` webhook moves `sending` or
  `sent` to `succeeded` (`payout.sent` to the recipient) or `failed`.
- **Own Payout lists** ([payments/my_payouts.py](../payments/my_payouts.py),
  kept by ticket 35 though no ticket asked for them): `GET
  /api/farmers/payouts/` and `GET /api/movers/payouts/` show the caller their
  own newest 200 Payouts and the paid-out and upcoming totals. Read-only.
- **Never reduced:** a Payout sends the whole share earned. Ticket 47 deleted
  refunds (`REFUNDS`), amounts owed (`OWED_AMOUNTS`) and the deductions they
  made from later Payouts (`PAYOUTS.deducted`), in migration
  `payments/0005_remove_refunds_and_owed`.

**Payments for Staff to sort out** (`PAYMENTS.needs_attention`, ticket 47):
the one flag that a Payment needs Staff to look at by hand. It is set when a
Payment clears on an Order that can't be paid any more, and when Staff cancel
an Order that has a cleared Payment (only an Order paid before ticket 41's
migration can). Nothing else happens: no refund, no Payout. Staff sort it out
outside the app, then clear the flag with a note on Marketplace Orders or the
Order's page (`payments.service.mark_sorted`, locked, audited
`PAYMENT_SORTED_BY_STAFF`).

### Delivery, completion and cancellation

- **Who carries it:** `farmer_delivers` Orders are marked Picked Up and Arrived
  by the Farmer; `mover` Orders become Open Deliveries once Accepted and are
  marked by the Mover that chose them (§11); a Buyer Pickup is marked Picked
  Up by the Farmer's `picked-up/` call. Arrived (or a Buyer Pickup's Picked
  Up) requests the Buyer's Payment. **Arrived needs a photo**
  ([businesses/arrival_photos.py](../businesses/arrival_photos.py), §8),
  viewable by the Buyer, the Farmer and whoever carried the Order through
  short-lived links. Both Arrived views go through `arrive_with_photo_or_error()`
  (checks the token and that the Order is Picked Up, maps photo errors to
  400/503), which calls
  `arrive_with_photo()`. It copies the photo to its Delivery key, then runs the Arrived
  step of whoever carried it (Mover: `mark_arrived` and the Trip update in one
  transaction; Farmer: `mark_arrived`). If that step fails, the copy is
  deleted and the pending upload kept, so the token can be sent again; on
  success the pending upload is deleted.
- **Completion** (`order_flow.complete`; who carried it in
  [businesses/completion.py](../businesses/completion.py)):
  the Buyer's cleared Payment completes an Arrived Order (ticket 40).
  Completion notifies the Buyer, the Farmer and whoever
  carried the Order (`who_carried`) and, when the Buyer paid, schedules the
  Delivery Fee Payout to them (`complete(..., paid=...)`). Paying is the only
  way a Buyer completes an Order: ticket 41 removed the `confirm/` endpoint
  and the completion 24 hours after arrival.
- **A problem at arrival** ([businesses/problems.py](../businesses/problems.py),
  ticket 44, reworking ticket 22's report): instead of paying, the Buyer of
  an Order asked to pay (Arrived, or a Picked Up Buyer Pickup) reports
  a **Problem**, short, damaged or wrong produce (`problem_kind`), with a
  note, while the Payment is requested and unpaid, even once the 24 hours
  have run out (a `late_payment` Strike already given stays), once per
  Order, and not while a Payment is in progress (`payment_in_progress()`). The Order keeps its status, the payment window
  stops (`pay/` answers 409, no reminder, no overdue Strike) and the Farmer
  and whoever carried it get `order.problem`. Staff settle it on Marketplace
  Orders or the Order page (`settle_problem()`, audited
  `ORDER_PROBLEM_SETTLED_BY_STAFF` with the amounts and
  `caused_by: "staff"`, as ticket 37's entries): what the Buyer owes,
  from the full amount to nothing, and how much of the shortfall the
  Farmer's Payout bears; the Delivery Fee Payout bears the rest (at most the
  fee; all of it falls on the Farmer for a Buyer Pickup). Settling a Problem
  never pays or "settles" a Payout; it only sets how much less each is. Amounts round
  half-up to centavos and must add up exactly. Settling sets
  `settled_amount` (which `payment_total()` then returns, and which is
  written to `ORDERS.total_payment`), requests the Payment again with a fresh
  24 hours (`payment_requested_at` reset, reminder and overdue cleared) and
  sends `order.problem_settled` to the Buyer, the Farmer and whoever carried
  it. Settling at nothing completes the Order at once (role `staff`, no
  Payment, no Payouts). A settled problem can't be reported or settled
  again; Staff can still cancel an Order with a problem waiting.
- **Cancellation** (`order_flow.cancel`, an ending of the Order lifecycle;
  who asked: [businesses/cancellation.py](../businesses/cancellation.py)'s
  `Requester`, ticket 46): any Order before it is Completed (Proposed,
  Accepted, Picked Up or Arrived), by Staff on Marketplace Orders at the
  Buyer's or the Farmer's request. (The Buyer cancelling an unchosen
  Delivery is another ending, `order_flow.choose_after_unchosen`, §11,
  ticket 45.) **It moves no money:** paying completes an Order, so nothing has been paid. No refund,
  no amount owed against the Farmer's future Payouts, and whoever already
  carried the Order earns nothing (no Payouts are scheduled).
  - It is refused while a Payment is in progress ("in progress at the
    gateway"; `payment_in_progress()`, a `pending` Payment started in the
    last hour): it may still clear, which completes the Order. Once it fails,
    or once it is an hour old (an abandoned checkout), Staff can cancel. The check runs under the Order's lock, the same
    lock `start_payment` takes, so a Payment can't start mid-cancel. An Order
    with a cleared Payment (only one paid before ticket 41's migration) is
    cancelled without a refund: the Payment is flagged `needs_attention` for
    Staff to sort out by hand.
  - **Staff decide whether the Buyer gets a Strike** (a checkbox):
    `strike_buyer(terms, "staff_cancellation", note, staff_user)`.
  - Stock held is returned if cancelled before pickup; a Mover's Delivery is
    released and leaves its Trip; Buyer, Farmer and Mover get
    `order.cancelled` (the Buyer's says "Nothing was paid, so nothing is
    owed", and whether Staff recorded a Strike; a Mover who already picked it
    up is told no Delivery Fee is paid). Staff cancellations are audited as
    `ORDER_CANCELLED_BY_STAFF` (the Staff member, who asked, `strike`,
    reason), every time, whoever calls `cancel()` (ticket 37).

### Ratings (capstone ticket 37)

See GLOSSARY.md: Rating. Code: [businesses/ratings.py](../businesses/ratings.py)
(the rules), [businesses/ratings_api.py](../businesses/ratings_api.py)
(`rating_patterns(authentication)`, mounted at the end of each role's API
router like `notification_patterns`), table `RATINGS` (`businesses.0032`).

**Why `businesses`:** a Rating belongs to one v3 Order and is read beside
Orders: `complete()` asks for Ratings, `terms_data`'s `mover` carries the
Mover's average, and the rules read `ORDER_TERMS`, the Delivery and its
Trip. The `businesses` app already owns the Order flow, Buyer Strikes and
Strike Reviews (the pattern Rating Reviews will follow in ticket 39), and
the Farmer and Mover APIs already import from it. A Rating is about any of
the three roles, so it does not belong to `farmers` or `movers`, and `shared`
holds no Order rules.

- **Who rates whom:** `parties(terms)` is the Buyer, the Farmer and, when a
  Mover carried the Order (`fulfilment` mover with an active Delivery), the
  Mover's Manager. Each rates every other party. A Buyer Pickup or a
  Farmer-delivered Order has no Mover Ratings.
- **One row per rater and person rated per Order**, made when the rater
  answers (unique `order, rater_role, rated_role`). `stars` 1-5, or empty for
  "No opinion", which has no comment (check constraints). `rater` is
  `SET_NULL` (a former user's stars stay), `rated` and `order` `PROTECT`.
- **The window, in Manila days:** `rate_by(completed_at)` is the Manila day
  of completion plus 7; `window_closes_at` is 00:00 Manila the day after,
  copied onto each row. `answer()` refuses after it (409).
- **Hidden until both answer:** `answer()` locks the Order (`locked_terms`),
  saves the answer, and if the opposite Rating exists sets `revealed_at` on
  both. A Rating is revealed when `revealed_at` is set **or** its
  `window_closes_at` has passed (`Rating.objects.revealed()`), so no job is
  needed for day 7. Until revealed it can be changed; then 409.
- **Comments:** `comment_state` is `pending` for every new or changed
  comment, `approved` or `rejected` once Staff decide (ticket 39, below),
  `removed` after a Rating Review. Anyone but the writer sees only approved
  comments (`shown_comment`).
- **What it was about:** `about` (JSON) is copied when the Rating is first
  given: for a Mover the Trip's Driver and Vehicle, for a Farmer the Farm,
  crop, Freshness at pickup (`freshness()` as of `picked_up_at`) and Pickup
  Date, for a Buyer the drop-off label (Business and town), Pickup Date and
  whether they paid within the window (`payment_overdue_at` empty). Only
  `received/` (the person rated) and the Staff account pages show it.
- **Averages:** `summaries(user_ids)` works out averages and counts of
  revealed Ratings with stars, and the latest 5 approved comments per person
  (a `RowNumber` window), in two queries for a page. Below
  `MIN_FOR_AVERAGE` (3) others get `null`; the person's own `summary/`
  always has the count. Shown as `farmer_rating` on Buyer v3 Listings,
  `buyer_rating` on the Farmer's v3 Orders, `buyer_rating` and
  `farmer_rating` on Open Deliveries, `mover.rating` in `terms_data`.
  Commenters are named by role ("a Buyer") or "a former user", never by
  name, since others than the Order's parties read them.
- **Asking:** `complete()` calls `ask_to_rate(terms)`: `order.rate_requested`
  to each party, data `rate_by`. It is an SMS kind for Farmers, on by
  default, so SMS-only Farmers are texted; Buyers and Movers are asked in
  the app.
- **Never more than an opinion:** nothing in `ratings.py` writes to Orders,
  Strikes, Payouts or Accounts.
- **Room for tickets 39-41:** `owed(user)` lists Orders with people not yet
  answered (Ratings Due, ticket 40); `answer()` takes `no_opinion` for the
  skips and for `RATE`/`SKIP` by text (ticket 41); `comment_state` and
  `comment_changed_at` are for moderation (ticket 39, below).
- **Web portals:** the shared Ratings panel
  ([shared/templates/shared/ratings.html](../shared/templates/shared/ratings.html),
  `shared/ratings.js`, `ratings.css`) on each portal's Profile: Orders to
  rate with stars, "No opinion" and a comment, then the person's own
  Ratings with what each was about. `order.rate_requested` opens Profile.
- **Staff:** the Buyer, Farmer and Mover account pages include
  `dashboard/_ratings.html` (`staff_ratings(user)`): the summary and every
  Rating received, hidden ones marked, with comment state and `about`, and
  from ticket 39 the reject reason, removed stars (struck through) and the
  Rating Review.

### Comment approval and Rating Reviews (capstone ticket 39)

See GLOSSARY.md: Rating, Rating Review. Code:
[businesses/rating_moderation.py](../businesses/rating_moderation.py) (the
rules; it imports nothing from `ratings.py`, which calls into it),
[businesses/rating_moderation_api.py](../businesses/rating_moderation_api.py)
(`moderation_patterns`, mounted by `rating_patterns`),
[dashboard/rating_moderation.py](../dashboard/rating_moderation.py) (the
Staff page). Migration `businesses.0033_rating_moderation`: new `RATINGS`
columns `comment_reject_reason`, `comment_reject_note`,
`comment_decided_at`, `comment_decided_by`, `stars_removed_at`; comment
state `removed`; table `RATING_REVIEWS`; permission
`businesses.moderate_ratings` (declared on `Rating`, in no group).

- **Approval:** `decide_comment(rating_id, staff, action, seen, reason,
  note)` approves or rejects a `pending` comment. `seen` is the
  `comment_changed_at` the Staff member read; a comment changed since is
  refused (409), so Staff never approve text they did not see. A rejection
  needs a `Rating.RejectReason` (abusive, personal details, not about this
  Order, other) and, for other, a note; a check constraint keeps a reason on
  every rejected comment and on no other. The writer is told
  (`rating.comment_not_shown`).
- **Rewriting:** `answer()` calls `reset_comment_decision()` whenever the
  comment changes, so a changed comment waits again with no stale reason.
  After reveal `answer()` still refuses changes; a rejected comment is
  rewritten through `rewrite_comment()` (`PUT given/<id>/comment/`) until
  `window_closes_at`, which changes only the comment. `writer_extra()` adds
  the reason and `can_rewrite_comment` to every My Rating object.
- **Rating Reviews:** `RatingReview` (one-to-one with `Rating`, `PROTECT`),
  like `StrikeReview`. `ask_for_review()` lets the person rated ask once per
  revealed Rating with stars, with a reason; no time limit.
  `decide_review()` sets `stars_removed_at` (stars kept for Staff), sets the
  comment `removed`, both, or keeps it with a note (needed), audits it and
  tells the person who asked (`rating.reviewed`).
- **Averages:** `Rating.objects.scored()` leaves out removed stars, so every
  average and count (`summaries`, `own_summary`) follows a removal;
  `received_extra()` shows removed stars as `null` with `stars_removed`.
- **Audit:** `RATING_COMMENT_APPROVED`, `RATING_COMMENT_REJECTED`,
  `RATING_REMOVED_AFTER_REVIEW`, `RATING_KEPT_AFTER_REVIEW`, target table
  `RATINGS`, target the Rating.
- **Low averages:** `low_averages()` lists people whose shown average (one
  decimal, half up) is below `LOW_AVERAGE` (2.5) across at least
  `LOW_AVERAGE_FROM` (5) revealed Ratings with stars, that is a true average
  below 2.45. Information only: nothing reads it but the Staff page.
- **Staff page** (`/dashboard/ratings/`, `dashboard_rating_moderation`, menu
  Accounts → Ratings): comments waiting (with the decision form
  `_rating_comment_decision.html`), open Rating Reviews (the Strike Review
  card and `_rating_review_decision.html`), low averages and the last 30
  decisions of each kind. Needs attention queues `rating_comments`
  (`#comments`), `rating_reviews` (`#reviews`) and `low_averages`
  (`#low-averages`), all under `businesses.moderate_ratings`.
- **Portals:** the shared Ratings panel shows each comment's state, a
  "Comments not shown" list from `given/` with a Rewrite box, and on each
  received Rating its review state or "Ask for a review". `rating.*`
  notifications open Profile.

### Ratings Due (capstone ticket 40)

See GLOSSARY.md: Ratings Due. Code:
[businesses/ratings_due.py](../businesses/ratings_due.py) (the rules),
[businesses/new_commitments.py](../businesses/new_commitments.py) (the gate
that asks them, §10 "One check for New Commitments"),
[businesses/ratings_due_api.py](../businesses/ratings_due_api.py)
(the endpoints, mounted by `rating_patterns`). No table of its own: it is
worked out from `ORDER_TERMS` and `RATINGS` on each request. Research:
`.scratch/capstone-scope/rating-gate-research.md`, a soft gate, never a
full lock.

- **When:** `due(user)` lists the Orders, newest completed first, that are
  Completed, whose Manila day of completion plus 3 (`DUE_FROM_DAY`) has
  come, whose window is still open (`is_open`, the same `window_closes_at`
  as the Ratings), and on which the person has not answered everyone they
  rate. Each item is an Order to rate (`order_ratings_data`) with
  `due_since`. Only Accounts (`shared.models.User`, not deleted) are ever
  due: Staff are Django users and never Accounts.
- **Clearing:** any answer (stars or "No opinion"). `skip(user, order_id)`
  answers everyone not yet answered on an Order with `answer(...,
  no_opinion=True)`, in one transaction, so it is final and reveals like any
  answer; it works on any Order in its window. `skip_all(user)` skips every
  Order in `due(user)`.
- **The backstop:** the New Commitment gate (architecture ticket 02, §10
  "One check for New Commitments"). Every New Commitment's operation asks
  it, so the Farmer's `listings/` writes (but taking a Listing down),
  `pricing/` and `calendar/`, the Buyer's `orders/`, `v2/orders/`,
  `v3/orders/` and `v3/orders/batch/`, and the Mover's `choose/`,
  `groups/choose/`, `v3/trips/` and `trips/` answer 403 `{"code":
  "ratings_pending", "detail", "count", "orders"}` while due, the Orders kept
  as they are (not turned into strings). Reading never reaches an operation.
  The steps of Orders under way, payments, Payouts, Problems, reviews,
  messages, notifications, the Profile and the Rating endpoints never ask
  it, so they can never be held up.
- **Cost:** one query for the person's Completed Orders on day 3 to 7 on
  each New Commitment, plus a few per such Order (a group choice asks once
  for the group and once per Delivery); Mover listings ask once a page.
- **Reminder:** `remind_due()` in `process_order_deadlines` (§16), from
  `REMIND_FROM_HOUR` (08:00) Manila: for each Completed Order on day 3 to 7
  it locks the Order (`locked_terms`) and sends `rating.due` to each party
  still owing a Rating who has no `rating.due` for that Order yet (looked up
  by `data.order_id`), so each person is reminded once per Order, on day 3,
  or at the next run after an outage. `rating.due` is a Farmer SMS kind, on
  by default. There is no day-5 reminder.
- **By text (capstone ticket 41):** SMS-only Farmers rate and skip with the
  SMS Commands `RATE` and `SKIP` (§12 "SMS"), and `LIST`, `STOCK` and
  `PRICE` get the rate prompt while due, the SMS form of `ratings_pending`
  ([farmers/sms_ratings.py](../farmers/sms_ratings.py) `command_refused`,
  from the gate's refusal). Each SMS-only
  Farmer with Ratings Due is texted once a day (`text_ratings_due`, the
  "Ratings Due texts" sweep, run just before `remind_due`), and no Account
  gets more than one Ratings Due text a Manila day:
  `shared.sms_notifications.claim_rating_text` marks
  `SmsSetting.rating_texted_on` in one conditional `UPDATE`, which the daily
  text and `SmsChannel` (for `rating.due`) must both win before texting.
  Because the daily text runs first, an SMS-only Farmer's one text on the
  day an Order reaches day 3 is the list that names it; the `rating.due`
  notification is still in the inbox. `due_on(day)` and `reminder_day(now)`
  are shared by both sweeps.
- **Web portals:** the rating screen
  ([shared/templates/shared/ratings_due.html](../shared/templates/shared/ratings_due.html),
  `shared/ratings_due.js`), included beside the Ratings panel on each
  portal's dashboard: on load, after sign-in, it calls `ratings/due/` and,
  when anything is due, moves its `<dialog>` to `<body>` and opens it as a
  modal. Each Order offers stars or "No opinion" per person (one Save per
  Order), "Skip this Order" and "Skip all N Orders"; both skips ask "Skip
  "Skip Order #12?" in their own dialog: "A skip is final. You can't rate
  Order #12 later." and nothing more, with **Skip** and **Rate now** as two
  plain buttons of the same look (capstone ticket 47: no pushed choice, no
  guilt wording). Rate now has the focus, and Escape keeps the Order. "Later" closes it and remembers the due Order
  ids in `sessionStorage`, so it opens again only for a newly due Order in
  that browser session. It refreshes the Ratings panel after each change.

### Lock order

To avoid deadlocks, code that changes an Order locks rows in one order:
**the `ORDER_TERMS` row first**, then the `PAYMENTS` row, the `CROPS` row
(stock), the `DELIVERIES` row, and the `DELIVERY_TRIPS` row (`advance_trip`).
Starting a Payment and the charge webhook both lock the Order, then the
Payment. The Order lifecycle keeps it by construction: every operation locks
the Order first (`locked_terms`), and the ending checklist's steps come in
lock order (stock, then the Delivery, then the Trip it leaves; the Strike,
audit and notices only insert rows). Cancelling (`order_flow.cancel`)
follows the whole order: the Order, its cleared Payments (flagged), its
Crop, its Delivery, then the Trip it leaves;
`businesses/test_order_endings_audited.py` checks it (ticket 37). The other
endings take the same order without Payments, and an ending with no stock
held or no Delivery skips those locks. Marking a Delivery Picked Up or
Arrived locks the Order, then the Delivery's Trip (`advance_trip_of`; the
Delivery row is only read, under the Order's lock). Creating a Trip locks
the Driver, then the Vehicle, then the Deliveries, and does not lock Orders.
The scheduled Pickup Date offer (`offer_unchosen_choice`), the cancelling of
unanswered offers (`cancel_unanswered`) and the lapse of uncollected Buyer
Pickups (`lapse_uncollected_pickups`) lock one Order per transaction and
re-check it.

## 11. Mover domain

Code: [movers/operations.py](../movers/operations.py) (vehicles, Drivers,
v1/v2 deliveries and Trips), [movers/open_deliveries.py](../movers/open_deliveries.py),
[movers/trips_v3.py](../movers/trips_v3.py),
[movers/trips.py](../movers/trips.py) (the Trip module, v1 and v3) and
[movers/releases.py](../movers/releases.py) (v3). Every query is scoped to
the Mover Manager's `Mover` (table `MOVERS`).

**Names follow [GLOSSARY.md](../GLOSSARY.md)** (ticket 32). In code,
"Carrier" only ever means a Driver with a Vehicle (`lock_carrier`,
`CARRIER_BUSY`, `CARRIER_NOT_YOURS`). The party paid the Delivery Fee (the Mover, or the Farmer) is
"whoever carried the Order": `who_carried(terms)` in
[businesses/completion.py](../businesses/completion.py) (the Mover of the
Order's active Delivery, `Delivery.objects.active()`), and the `carried_by`
argument of `schedule_delivery_fee_payout`. A Mover **chooses** an Open
Delivery: `choose()`, `Delivery.chosen_by` / `chosen_at`, `delivery.chosen`;
one no Mover has chosen is **unchosen** (`unchosen_alerted_at`,
`unchosen_offered_at`, `delivery.unchosen`, `unchosen-choice/`). Only the old
migrations keep the words `claim` and `unclaimed`.

- **Vehicles:** CRUD with soft delete. A vehicle cannot be edited or deleted
  while it has a planned or in-transit trip. Each has a weight cap
  (`max_weight_capacity_kg`) and a volume cap (`max_volume_capacity_m3`).
  **Only the weight cap is enforced** (ticket 33): Trips refuse Orders that
  pass it. The volume cap is information only, because produce and Orders
  carry no volume. The Mover Manager sets the cap, never a Driver. It also
  shows the Mover which Orders fit (capstone ticket 34):
  [movers/vehicle_fit.py](../movers/vehicle_fit.py) has `mover_vehicles`
  (not deleted, cap > 0, smallest cap first), `fits(load_kg, vehicle)`, the
  **one weight rule** (at or under the cap; a removed or capless Vehicle
  fits nothing; architecture ticket 04: every Trip, v1 and v3, is held to
  it by the Trip module), the pure `fits_vehicles(load_kg, vehicles)` (the
  Vehicles `fits` admits) and `largest_cap`. Each Open Delivery in
  `GET open-deliveries/`, each Consolidation Group (on its `total_kg`) and
  each Delivery inside a group carry `fits_vehicles` (`vehicle_id`, `name`
  = `truck_model` or the plate, `plate_number`, `max_weight_capacity_kg`,
  `load_kg`). Busy Vehicles still count. This is separate from Staff's
  Weight Threshold (ticket 11); there is no per-company load percentage.
- **Drivers** (`DRIVERS`, ticket 08): records the Mover Manager keeps (name,
  phone, licence number stored upper-case and unique among the Mover's current
  Drivers, optional expiry). They are not Accounts. Soft delete, refused while
  the Driver is on a Trip in progress.
- **Carrier and no double-booking:** every Trip (v1 and v3) has a Driver and a
  Vehicle. `lock_carrier` (in the Trip module) locks the Driver, then the
  Vehicle, refuses either if it is not the Mover's own or removed
  (`carrier_not_yours`, 404) and if it is already on a Planned or In-transit
  Trip that is not removed (`DeliveryTrip.objects.in_progress()`,
  `carrier_busy`, 409). The partial unique index
  `uq_driver_one_trip_in_progress` backs this up for Drivers.
  `DELIVERY_TRIPS.planned_by` is the Mover Manager (this column was the old
  `driver_id`); `driver_id` now points to `DRIVERS` and is NULL on older
  Trips.

**v1/v2 (unchanged apart from the Driver):**

- **Deliveries:** the Mover's `DeliveryAssignment`s (v1/v2 orders) whose
  reservation is `reserved` or `delivered`.
- **Trips:** `POST trips/` takes a Driver, a vehicle and 1–100 order IDs and
  hands them to the Trip module's `plan_v1_trip` (below). It locks the
  Carrier and the assignments, then checks that every order is reserved,
  assigned to this Mover (`not_your_delivery`) and not already on a trip
  (`already_on_trip`), and that the total kg fits the vehicle (`vehicle_fit.fits`,
  `over_weight`; volume is not checked). It creates a `DELIVERY_TRIPS` row
  with the weight utilisation % and `TRIP_MANIFESTS` rows with drop-off
  sequence numbers, and tells each Order's Buyer and Farmer (`notify_trip`).
  The route stays until the mobile apps move off it (ticket 09).
- **Trip status:** `1 planned → 2 in_transit → 3 completed` by hand
  (`PATCH trips/<id>/`, which finds only Trips with v1 assignments). On
  completion every reservation on the trip becomes `delivered`.

**v3: Open Deliveries and Trips:**

- **Open Delivery** (`open_deliveries()`): an Accepted v3 Order (ticket 40)
  with
  `fulfilment = mover`, not deleted, with no active `DELIVERIES` row. Movers
  see the Pickup Date, crop, weight, road distance (with
  `route_attribution`) and Delivery Fee, but only the **area** (barangay,
  city, province) of each end until they choose it.
- **Filters and sort** ([movers/open_delivery_filters.py](../movers/open_delivery_filters.py),
  capstone ticket 09): `OpenDeliveryFilters` checks the query parameters
  (`max_km`, `max_km_to_pickup`, `max_km_from_dropoff`, `pickup_from`,
  `pickup_to`, `min_kg`, `max_kg`, `min_lead_days`, `max_lead_days`,
  `fits_my_vehicles`, `sort`); `arranged()` applies them.
  `fits_my_vehicles` (capstone ticket 34) is `quantity_kg <= largest_cap`
  of the Mover's Vehicles; `false` is dropped as no filter (so never
  saved), and with no Vehicle it is a 400 (`NO_VEHICLES`), as the
  distance-from filters are without a pin. Everything but the two distance-from
  filters is a database filter. Those two measure **straight-line** km
  (`straight_line_km`, great-circle) from the map pin of the Mover's
  registered address (`Mover.address`) to the pickup and drop-off pins, in
  Python after the other filters, since pins are strings. No route is
  fetched for a filter and no fee uses a straight line (ADR 0003, ADR 0006).
  Lead days count from `timezone.localdate()` (Manila). `fee_per_km` is
  annotated as `delivery_fee / distance_km`. The Mover's saved defaults are
  `Mover.open_delivery_filters` (JSON, `{}` for none), read and replaced at
  `open-deliveries/filters/` through the same checks; the list never
  applies them by itself.
- **Choosing** (`choose`): lock the Order, check it is still open, then insert
  a `DELIVERIES` row (`movers.Delivery`: order, mover, `chosen_by`,
  `chosen_at`, `released_at`, `trip`). The partial unique constraint
  `uq_one_active_delivery_per_order` (one row with `released_at IS NULL` per
  Order) makes sure only one Mover wins; the loser gets 409. Buyer and Farmer
  get `delivery.chosen`. `Delivery.objects.active()` is the not-released
  filter everywhere; `movers.deliveries.active_delivery(order_id)` locks
  the Order's active Delivery and `release_delivery(terms)` frees it.
- **Consolidation Groups** (capstone ticket 10, ADR 0009):
  [movers/consolidation.py](../movers/consolidation.py) is the pure rule
  (`Candidate`, `consolidation_groups`, `one_group`, `window_days`):
  partition by (pickup province, or the pickup place without one;
  drop-off town and province, or the Business without one), names compared
  case- and space-blind; within each, in Pickup Date order, a Delivery joins
  the open group while max − min Pickup Date stays under the window
  (3 days, or the shortest `CropType.base_shelf_life_days` if shorter),
  else starts the next. Groups have two or more members, soonest first.
  [movers/consolidation_groups.py](../movers/consolidation_groups.py)
  builds the Candidates from `open_deliveries()` on every request (never
  stored): `GET open-deliveries/groups/`. `POST open-deliveries/groups/choose/`
  (`choose_group`) locks the named Orders' terms in `order_id` order, checks
  they are all still open (else 409 `unavailable_order_ids`, nothing
  chosen) and `one_group` (else 400), then calls `choose()` for each in the
  same transaction with one `DELIVERIES.chosen_group` UUID. The Buyer's v3
  Order adds `consolidated_with` (`consolidated_with(terms)`: the group's
  other members while open, else the other active Deliveries sharing its
  `chosen_group`). A list passes `Consolidated(carriers)` (performance
  ticket 05): the page's active Deliveries from its `order_flow.Carriers`,
  one query for the sizes of their chosen groups, and
  `consolidated_counts()` only when an Order on the page is still an Open
  Delivery (worked out once, on first need). `businesses/orders_v3.py`
  imports it inside the function (movers imports businesses).
- **Weight thresholds and Ready Loads** (capstone ticket 11):
  `WEIGHT_THRESHOLDS` (`WeightThreshold`: unique `province`, `""` the
  default, seeded at 1,000 kg by logistics.0017; `threshold_kg` > 0;
  `updated_by`). `weight_thresholds()` and `load_status()` in
  `consolidation_groups.py` (pure `threshold_for` and `readiness` in
  `consolidation.py`, province names compared as for groups) add
  `threshold_kg`, `ready` and `kg_to_threshold` to each group.
  [movers/ready_loads.py](../movers/ready_loads.py):
  `announce_ready_loads()` works out the groups, and for each Ready Load
  and each Mover (not deleted, Account Verified and not deleted) whose saved
  filters every Delivery passes (`matches(mover, group)`: `clean` +
  `arranged`; filters that no longer check out match nothing; none saved
  matches everything; a saved `fits_my_vehicles` also needs the whole
  group's `total_kg` to fit one of the Mover's Vehicles, capstone ticket
  34), inserts
  a `READY_LOAD_NOTICES` row (unique Mover + ascending `order_ids`) and
  sends `load.ready`. `announce_after_commit()` runs it on commit, logging
  rather than raising on failure, on the `delivery_opened` signal
  ([businesses/order_signals.py](../businesses/order_signals.py)) that
  `order_flow.accept` sends for a Mover-carried Order (the movers app
  connects it in `MoversConfig.ready`, so the flow imports nothing above
  it), from `releases._release` (given back or no-show) and from the Staff
  Weight thresholds page.
- **A Block stops new business with a Mover** (business blocks ticket 02,
  [shared/blocks.py](../shared/blocks.py); GLOSSARY: Block). A live
  `MESSAGE_BLOCKS` row either way between the Mover's Manager
  (`Mover.user`) and an Order's Farmer (`terms.farmer_id`) or Buyer
  (`order.buyer_id`) hides that Open Delivery from that Mover only:
  `open_deliveries_for(mover)` is `open_deliveries()` with one
  `NOT EXISTS` per party (`PARTY_FIELDS`), in the same query.
  `open_deliveries()` itself keeps its meaning (every Open Delivery) for
  releases, unchosen offers, shared pickup, the Staff pages and the Buyer's
  `consolidated_with`. The per-Mover form feeds `GET open-deliveries/`
  (before the filters), `GET open-deliveries/groups/` (through
  `current_groups(terms)`, so the groups re-form from only what the Mover
  may choose), `choose_group` (a hidden Order is named in the 409 as no
  longer open) and `ready_loads.matches`. `choose()`, the single path of
  every choice, checks the block after `require` (one query,
  `blocks.block_pairs`) and refuses with the same 404 "This is not an Open
  Delivery." (`order_policy.NOT_AN_OPEN_DELIVERY`). `announce_ready_loads()`
  loads the Open Deliveries once, reads every live block of their Farmers
  and Buyers in one query (`blocks.blocks_involving`), and forms groups once
  for the Movers no block touches and once per distinct set of hidden
  Orders (`groups_of`, pure, no query) for the rest (`audiences`), so a
  Mover hears of the Ready Loads their own groups list shows; Movers are
  loaded only when a group is ready or a block exists. `READY_LOAD_NOTICES`
  keys stay the group's Orders per Mover, so a Mover's smaller group is its
  own notice and nothing is told twice. In v1/v2,
  `commerce.available_companies(role_id, buyer, farmer_id)` leaves out
  Movers blocked with the Buyer (`delivery-companies/`) and, when a Buyer
  names one, with the Listing's Farmer too (400 "Company is not
  available."). Deliveries already chosen, Trips, releases and v1
  assignments already made carry on; a released Delivery is filtered again
  when listed, grouped, announced or chosen. HTTP tests:
  `movers/test_business_blocks.py` (each direction with the Farmer and the
  Buyer, the other Mover, unblock, both-blocked, groups re-formed, group
  choice, Ready Loads sent for the rest and not for a load that needs a
  hidden Order, v1/v2 naming, a Delivery chosen before the block through
  pickup and arrival, a released one hidden again, queries flat in rows).
  Cost: the groups list is unchanged at 7 queries (6 or 30 Open
  Deliveries, with or without a block); an announcement costs one query
  more than before (16 against 15, flat in rows).
- **Group pooling** (capstone ticket 12): `ORDER_TERMS.open_to_shared_pickup`
  (businesses.0031), set by the Farmer with `PUT v3/orders/<id>/shared-pickup/`
  (`FarmerOrderV3SharedPickupView`; Accepted, Mover-carried only, else
  409). `Candidate.open_to_share` puts groups holding such an Order first
  (`consolidation_groups` sorts by it, then soonest), and each group says
  `open_to_shared_pickup`. `pooling_for(terms)` in
  `consolidation_groups.py` gives the Farmer's Order `pooling`: from
  `shipping_terms()` (Accepted, Mover-carried, chosen or not, not offered
  the unchosen choice) within ±2 days of its Pickup Date and from other
  Farms, the pure `pooling_partners()` keeps those with a pickup in the same
  town and province, the same drop-off key and `fits([own, other])`; it
  returns counts only (`nearby_farms` distinct Farms, `total_kg`, the date
  span, this Order's drop-off town), or `None`. The work is done by
  `ShippingOrders(terms)` (performance ticket 04): one `shipping_terms()`
  query (its Buyers' Business addresses loaded with it through
  `with_business_addresses`, ticket 03) for the Pickup Dates within reach of all the given Orders, each
  Candidate built at most once (an Order's own shipping row is its
  Candidate), then `matches(terms)` filters that list in memory (the same
  ±2 days, the Order itself and its own Farm left out) and hands it to
  `pooling_partners()`. `farmer_orders_data` makes one per list
  (`v3/orders/` and the notifications' `order`), so the cost no longer
  grows with own Orders × shipping Orders; `pooling_for(terms)` and
  `pooling_matches(terms)` make one for a single Order. The Farmer portal's open
  Order shows a "Shared pickup" panel (`orders_web.js`, `extra`) with the
  line, the owner's wording "Orders open to shared pickup are shown to
  Movers first, so yours may be picked up sooner." (ticket 28; never a
  promise) and an "I'm open to a shared pickup" toggle.
- **Shared pickup nudge and SMS** (capstone ticket 28,
  [farmers/shared_pickup.py](../farmers/shared_pickup.py)):
  `set_shared_pickup(terms, value)` is the one rule (Accepted and
  Mover-carried, else `NotShareable`), used by the PUT and by the SMS
  Commands `SHARE` / `NOSHARE`. `pooling_matches(terms)` in
  `consolidation_groups.py` is now what `pooling_for` counts, and
  `pooling_partner_terms(terms)` gives the partner Orders to the server
  only. The farmers app connects `delivery_opened` (`FarmersConfig.ready`);
  after the acceptance commits, `suggest_shared_pickup(order_id)` sends
  `order.shared_pickup_suggested` to the Farmer of the accepted Order and of
  each partner, each only while it is an Open Delivery, its Farmer has not
  said yes and its `pooling_for` is not `None`, and only once per Order: the
  row is locked and an existing notification for that Order stops a second
  one. A failure is logged, never raised. No table or migration: the
  notification itself is the record.
- **The Trip module** ([movers/trips.py](../movers/trips.py), architecture
  ticket 04, decisions Q24–Q27): one module plans a Trip and follows its
  Deliveries; `TripsV3View` (`POST v3/trips/`) and the v1 `TripsView`
  (`POST trips/`) only read the request (`TripInputSerializer` into a
  `TripPlan`: `driver_id`, `vehicle_id`, `order_ids`, `eta`, `optimize`),
  take `now` once and render the answer. `plan_trip(planner, mover, plan,
  now)` (v3, returns `Planned(trip, suggestion)`) and `plan_v1_trip(planner,
  mover, plan, now)` each run one transaction: the New Commitment gate
  (`PLAN_TRIP`, at `now`), `lock_carrier`, the Deliveries locked and
  checked, the load against `vehicle_fit.fits`, then `_save_trip` (the Trip
  with `weight_utilization_pct`, each Delivery or assignment linked, a
  manifest per Order in the Mover's order). Refusals are `TripRefused(code,
  message, status_code, field)`; `refusal_body` is today's body with the
  `code` added (`{"order_ids": [message], "code"}`, or `{"detail", "code"}`
  without a field). Codes, in the order checked: `carrier_not_yours` (404,
  Django's old "No Driver/Vehicle matches the given query."), `carrier_busy`
  (409), `not_your_delivery` and `already_on_trip` (400, each route's one
  old message for both), `over_weight` (400, each route's old message). The
  messages stay per route: v3's Delivery message is the Order policy's
  `NOT_FOR_A_TRIP`, and a v3 Delivery also asks the policy's `add_to_trip`
  at `now`. The Mover portal's `portal.flatten` leaves a string `code` out of
  the words it shows. Tests: `movers/test_trips.py` (the module without
  HTTP, and one test per route that it answers as before).
- **v3 Trips** (`POST v3/trips/`, `TripsV3View`): the Mover's own chosen,
  unreleased, Accepted Deliveries that are on no Trip yet, from any Farms to any
  Buyers, on one Carrier, within the Vehicle's **weight cap only** (Orders
  carry no volume). Links each Delivery to the Trip and writes manifests.
  `trip_data` shows `flow: "v3"` and `route_attribution` (`null` on v1
  Trips), and `stops`: each drop-off in sequence with its Order's ETA
  (ticket 02). The Trip's `eta` is the one the Mover typed, else the last
  stop's clock-time ETA once there is one (`eta_is_estimate: true`).
  `flow` is `"v3"` when any Delivery row points at the Trip, released ones
  included. `GET trips/` loads its Trips through `with_trip_data`
  (performance ticket 11): an `Exists` annotation (`has_deliveries`) and
  one prefetch of every listed Trip's manifests with their Orders' terms
  (`listed_stops`, in `stop_manifests` order: `dropoff_sequence`, then
  `manifest_id`), so the list costs the same handful of queries however
  many Trips it holds. `trip_data` falls back to its own two queries for a
  Trip loaded without them (the planning, reordering and status answers).
  Tests: `movers/test_trip_list_answers.py` (each listed Trip answers as it
  does alone, an optional before/after snapshot, the query count).
- **Suggested Stop Order** (capstone ticket 13, ADR 0007):
  `POST v3/trips/` with `optimize: true`, or `POST v3/trips/<id>/optimize/`
  on a Planned Trip ([movers/route_suggestion.py](../movers/route_suggestion.py)).
  The Trip's Farm and Business pins (deduplicated) go to
  `shared.routing.travel_matrix` outside any transaction (OpenRouteService
  `matrix`, else OSRM `table`, in `ROUTING_PROVIDERS` order; at most 100
  places; cached 7 days). [movers/stop_order.py](../movers/stop_order.py) is
  pure: every pickup before any drop-off; nearest-neighbour chains from a
  (last pickup, first drop-off) pair, improved by 2-opt and single-stop moves
  within each half, from as many of the closest pairs as `100³ / size³`
  allows; ties keep the Mover's order. Then, under the Trip's lock and only
  if it is still Planned with the same Deliveries (else 409), the manifests
  get `pickup_sequence`, `dropoff_sequence`, `pickup_minutes` and
  `dropoff_minutes` (from the first pickup), and the Trip `route_km`,
  `route_minutes`, `route_suggested_at`. No answer, a missing pin or no road
  between two stops keeps the Mover's order (`optimized: false` with
  `optimize_detail`). `trip_data` adds `pickup_order_ids` and `route`; after
  the first pickup each stop's ETA is that pickup time plus its minutes
  along the route. `leave_trip` clears the suggestion
  (`route_suggestion.clear_suggestion`).
- **The Mover's own stop order** (capstone ticket 31):
  `PUT v3/trips/<id>/stops/` (`TripStopsView`) on a Planned Trip of the
  Mover's takes `pickup_order_ids` and optional `order_ids` (drop-off
  order). `route_suggestion.save_stop_order` locks the Trip and its
  manifests, checks each list holds every Order on the Trip once
  (`StopOrderInvalid`, 400) and that the Trip is Planned (409), and writes
  `pickup_sequence` (and `dropoff_sequence`). A changed order drops any
  suggestion (`route_km`, `route_minutes`, `route_suggested_at`, both
  minutes columns); the order already stored is a no-op, so a kept
  suggestion stays one. No new column: `trip_data`'s `stop_order_source` is
  `"suggested"` while `route_suggested_at` is set, else `"mover"`, and
  `pickup_order_ids` is set whenever any manifest has a `pickup_sequence`.
  `clear_suggestion` now touches only a suggested Trip, so a Delivery
  leaving keeps the Mover's own pickup order for the rest.
- **Road matrix for the Mover app** (capstone ticket 32):
  `POST v3/road-matrix/` ([movers/road_matrix.py](../movers/road_matrix.py),
  `RoadMatrixView`) takes 2 to 25 `{"latitude", "longitude"}` stops
  (validated by the serializer, so a bad pin never reaches a router) and
  answers `shared.routing.travel_matrix` as `km` (2 dp) and `minutes`
  (rounded up) between every pair, `null` where no road joins two stops,
  with `estimate: true` and `route_attribution`. `RoutingUnavailable` is
  503 and any other `RoutingError` 400: never a straight line. Same sources,
  order and 7-day cache as the Suggested Stop Order. Throttled per Mover
  Manager by `RoadMatrixThrottle` (`road_matrix`, 60/h).
- **Progress** (the Trip module, [movers/trips.py](../movers/trips.py)): each
  Delivery is marked Picked Up (it must be on a Trip) and Arrived (with a
  photo) on its own, through the Order lifecycle (`order_flow`). In the same
  step (architecture ticket 03: `mark_picked_up`/`mark_arrived` call
  `advance_trip_of`, wherever the Delivery is marked from) `advance_trip`
  locks the Trip and sets it **In transit** at the first
  pickup and **Completed** once every Delivery still on it is Arrived or
  Completed, which frees the Carrier. `leave_trip` takes a Delivery off its
  Trip, and `mark_released` (leave the Trip, set `released_at`) is the one
  way a Delivery is released, by a Mover, a no-show or a cancellation.
  Leaving keeps its place (soft deletes ticket 02): the `TRIP_MANIFESTS` row
  (`TripManifest`, now with `added_at`, set when the Trip is planned; empty
  for older rows) is copied to `TRIP_MANIFEST_HISTORY`
  (`TripManifestHistory`: the live row's id, Trip, Order, its drop-off and
  pickup places and minutes, `added_at`, `left_at` = the release time, and
  `why`: `given_back` by the Mover, `no_show` recorded by Staff, or
  `order_ended` when its Order ended) in the same transaction, and only then
  removed, so `TRIP_MANIFESTS` is still what is on the Trip now and no
  query that reads it changed. A Delivery that left can go on a new Trip;
  each departure is its own history row. Nothing shows the history yet
  (there is no Staff Trip page; the Order's Staff page shows the Delivery's
  "Given back" time as before). Trip
  status numbers (`TRIP_PLANNED`, `TRIP_IN_TRANSIT`, `TRIP_COMPLETED`) live
  in `movers/models.py`. A Planned Trip left empty is **removed**:
  soft-deleted with `DELIVERY_TRIPS.deleted_at` (ticket 31), so its Carrier
  and planner stay on record. A removed Trip is left out of `GET trips/` and
  no longer holds its Driver or Vehicle.
- **Releases and Strikes** ([movers/releases.py](../movers/releases.py)): a
  Mover may release a Delivery while it is still Accepted. It becomes an Open
  Delivery again, leaves its Trip, and Buyer and Farmer get
  `delivery.released`. Releasing less than 24 hours before the start of the
  Pickup Date (midnight in `TIME_ZONE`, Asia/Manila) records a **Strike**
  (`STRIKES`, reason `late_release`). Staff record `no_show` Strikes from the
  dashboard, which also reopens the Delivery (audited
  `MOVER_NO_SHOW_STRIKE`) and tells the Mover (`strike.recorded`: the next
  step and the offer of a review; architecture ticket 07). Both come from
  `strike_mover()` in the Strike module, only when the Mover's own Delivery
  is released, so a repeat no-show is already refused (Q39).
- **The Strike module** ([businesses/strikes.py](../businesses/strikes.py),
  architecture ticket 07, decisions Q38–Q40): the one place that gives,
  counts, reads, removes and reviews Strikes for both parties. `Party`
  (`BUYER`, `MOVER`) names each table, its owner field (a Buyer's Account,
  or a Mover company), its audit table and its `StrikeReview` field.
  `strike_buyer` / `strike_mover` give; `counting(party)`, `count_for`,
  `struck_people` count (removed Strikes never count); `history`,
  `on_order`, `recent`, `order_ids` read for the portals and Staff pages;
  `standing()` and `strike_data()` are the `GET strikes/` body of both
  portals; `ask_for_review`, `decide_review`, `remove`, `open_reviews`,
  `decided_reviews` are the Strike Review. The two tables stay; Staff pages
  (Marketplace Orders, the Order page, the Buyer's and Mover's pages, the
  audit log, Strike Reviews, Needs attention) and both portals read only
  through it. `businesses/strike_review.py` only re-exports the words the
  Order endings import (`strike_notice`, `next_step`).
- **Buyer Strikes** ([businesses/strikes.py](../businesses/strikes.py),
  ticket 42): `BUYER_STRIKES` (`businesses.BuyerStrike`) holds Strikes
  against a Buyer, separate from Mover `STRIKES`. Every rule that gives one
  adds a `BuyerStrike.Reason` and calls `strike_buyer(terms, reason, note,
  staff_user)` inside the Order's locked transaction. A unique constraint on
  (Order, reason) and `get_or_create` make each rule record at most one
  Strike per Order, so a scheduled command that runs twice is safe. The first
  rule is `late_withdrawal`: `withdraw()` on an Accepted Order once
  `is_late()` (the same 24-hours-before-the-Pickup-Date cut-off as a Mover's
  late release, shared from `businesses/strikes.py`);
  `staff_cancellation`: Staff cancelling an Order and choosing to give one
  (ticket 46); `uncollected_pickup` (ticket 45), recorded when a Buyer
  Pickup lapses (§10); and `late_payment`: not paying within 24 hours of the
  Payment request (ticket 43, §10). The Buyer's
  order object carries the cut-off as `withdraw_free_until`, and the Buyer
  portal warns before a withdrawal that records a Strike.
- **Next steps and Strike Reviews**
  ([businesses/strikes.py](../businesses/strikes.py), UI refresh ticket 20,
  Movers since architecture ticket 07; GLOSSARY: Strike Review).
  Everything below holds for a Mover's Strikes too: `GET /api/movers/strikes/`
  has the same items, `POST /api/movers/strikes/<id>/review/` asks, and the
  Mover portal's Profile shows the same Strike card as the Buyer's.
  `next_step(reason)` is what
  the Buyer or Mover should do now, one plain sentence or two per reason (the
  Staff-cancellation one and an Unpaid block's `unpaid_block_step()` add
  `CONTACT_PHONE` / `CONTACT_EMAIL` when set). `GET strikes/` returns it on
  each Strike and Unpaid block, and the notifications that give a Strike
  (late payment, lapsed Buyer Pickup, Staff cancellation; a Mover's
  no-show) end with `strike_notice(reason)`: the next step and the offer of
  a review. A late withdrawal or late release has no notification; the
  Buyer or Mover did it and was warned.
  - **Asking** (`POST strikes/<id>/review/` `{reason}`, `ask_for_review()`):
    one `STRIKE_REVIEWS` row (`businesses.StrikeReview`, one-to-one with the
    Strike: `strike` for a Buyer's, `mover_strike` for a Mover's, exactly
    one by the check constraint `ck_strike_review_one_strike`; `struck` and
    `party_label` read it) per Strike, with a required reason of at most `REASON_MAX`
    (500) characters, within `REVIEW_WINDOW` (30 days) of the Strike. Both
    numbers live only in `strikes.py`. Someone else's Strike is 404;
    a second request or one after 30 days is 409 with a plain message; an
    empty or long reason is 400 on `reason`. Each Strike in `GET strikes/`
    carries `next_step`, `removed`, `review` (null, or `state` `asked` /
    `removed` / `kept`, `reason`, `asked_at`, `reply`, `decided_at`),
    `can_ask_review` and `review_until`; `count` leaves out removed
    Strikes.
  - **Deciding** (`decide_review()`, Staff page in §13): Staff with
    `businesses.review_strikes` **remove** the Strike (`removed_at`,
    `removed_by` on `BUYER_STRIKES` or `STRIKES`; reply optional) or
    **keep** it (reply required). Audited on `BUYER_STRIKES` as
    `BUYER_STRIKE_REMOVED_AFTER_REVIEW` / `BUYER_STRIKE_KEPT_AFTER_REVIEW`
    with the reply and the Buyer's reason (`buyer_reason`), or on `STRIKES`
    as `MOVER_STRIKE_REMOVED_AFTER_REVIEW` / `MOVER_STRIKE_KEPT_AFTER_REVIEW`
    (`mover_reason`). The Buyer or Mover Manager is notified
    (`strike.reviewed`, in the app and by email; both portals open
    Profile).
  - **A removed Strike stops counting everywhere:** every count uses
    `counting()` (`BuyerStrike.objects.counting()` /
    `Strike.objects.counting()`: the Buyer's or Mover's `count`, the Buyer's
    record Farmers and Movers see, the Staff Buyer and Mover pages and the
    Orders page per-Buyer and per-Mover counts). Staff still see it in the
    history, marked "Removed after review" with who and when.
- **Buyer's record** ([businesses/buyer_record.py](../businesses/buyer_record.py),
  ticket 48): the Buyer's Strike count (`BUYER_STRIKES`, any reason, not
  removed after a Strike Review) and
  number of Completed v3 Orders (not deleted). The Farmer and the Mover are
  paid only if the Buyer pays on receipt, so they see it before committing:
  `buyer_record` on every Farmer v3 Order and on each Open Delivery
  (`GET open-deliveries/`; not on chosen Deliveries). `with_buyer_record`
  annotates an `OrderTerms` queryset with both counts as subqueries, so a
  list costs no extra query per row. Nothing else about the Buyer is shown.
  The Farmer's Orders (look D) and the Mover portal's Open Deliveries show
  it as "Buyer's record: 3 Completed Orders · 2 Strikes"
  (`ordersV3.buyerRecord`).
- **Unchosen Deliveries:** an Open Delivery counts as open from its
  acceptance or its last release (`with_open_since`). After **48 hours** it is listed on
  Marketplace Orders and `alert_unchosen` emails `STAFF_ALERT_EMAILS` once
  (again only after a later release). On the **Pickup Date**,
  `offer_unchosen_choice` sends the Buyer `delivery.unchosen` once. From
  then on it is no longer an Open Delivery: `open_deliveries()` leaves out
  Orders with `unchosen_offered_at`, and `choose()` answers 404. The
  Buyer answers `unchosen-choice/` (`choose_after_unchosen`, ticket 45):
  `buyer_pickup` turns the Order into a Buyer Pickup with the Delivery Fee
  set to 0 (paid at pickup, ticket 39) and stamps `switched_to_pickup_at`,
  from which the Buyer has the day and 3 more to collect (§10); `cancel` makes it Cancelled (role `buyer`) and returns its
  stock, free and with no Strike since it isn't the Buyer's fault. Both are
  the Order lifecycle's (`order_flow`, architecture ticket 03): the cancel
  is an ending of its own, not Staff's `cancel()`, and the switch is an entry
  in the Order's history (`switched_to_buyer_pickup`). Nothing was paid, so neither moves
  any money. Both are audited as the Buyer's doing (ticket 37):
  `ORDER_CANCELLED_BY_BUYER` and `ORDER_SWITCHED_TO_BUYER_PICKUP` (old and
  new fulfilment and Delivery Fee). Either is refused once a Mover has
  chosen it. **If the Buyer doesn't answer within 2 days** (`ANSWER_WITHIN`,
  decision of 2026-12-17), `cancel_unanswered()` (run by
  `process_order_deadlines`) hands it to the lifecycle's
  `cancel_unanswered_offer()`, which cancels it: role `system`, stock returned, no
  Strike, no money, `order.cancelled` to the Buyer and the Farmer, audited
  `ORDER_CANCELLED_UNANSWERED` (`caused_by: "system"`). Each Order is locked
  and re-checked, so it is cancelled once.
- `VEHICLE_STATUS_HISTORY` exists in the schema but nothing writes to it.
  Routing and partial delivery are not implemented.

## 12. Messaging and notifications

Code: [shared/conversations.py](../shared/conversations.py) and [shared/conversation_urls.py](../shared/conversation_urls.py).
The same routes are mounted under each role's API prefix with that role's
authentication.

| Route | Purpose |
|---|---|
| `conversations/` | GET: list. POST: open a conversation with a user. |
| `conversations/<id>/messages/` | GET: `?after=` cursor, at most 100 per call. POST: body (up to 4000 characters) and/or up to 5 image upload tokens. |
| `conversations/<id>/messages/<message_id>/` | DELETE: the sender unsends the message (capstone ticket 36) |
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
- **A block also stops new business** between the two (business blocks
  tickets 01-02, `shared/blocks.py`): a Buyer's feeds, the Farmer's profile
  and proposals (§10). Chat's own `block_pairs` asks the same module
  (`blocks.block_pairs`) with the same query, so chat answers are unchanged.
- **Unblocking keeps the block** (soft deletes ticket 02):
  `DELETE conversations/<id>/block/` copies the person's own
  `MESSAGE_BLOCKS` row to `MESSAGE_BLOCK_HISTORY` (`MessageBlockHistory`:
  blocker, blocked, `blocked_at`, `unblocked_at`) in the same transaction,
  then removes it, so `MESSAGE_BLOCKS` still means "blocked now" and the
  answers are as before. Blocking again makes a new live row; each ended
  block is its own history row. Nothing shows the history yet.
- The conversation list gives each conversation's `last_message` (`body`, cut
  to 140 characters, `created_at`, `from_me`, `image_count`; `null` before the
  first message) so screens can show a preview and a time (UI refresh ticket
  07). A page's latest messages come in one query (`last_messages`, code
  review S10). It finds each conversation's latest message id with one
  grouped `MAX(id)` subquery over the page (performance ticket 02), not a
  subquery per message, which took seconds on long threads. An unsent
  message still counts as the latest. A conversation is per pair of users,
  not per Order, so the API names no Order.
- **A page of the list costs the same few statements however many rows it
  has** (performance ticket 12). `page_data` fetches, once for the page:
  the latest messages (`last_messages`), the other people who are Mock
  Buyers (`mock_buyer_ids`, by `buyer_id IN`), the live blocks between the
  user and the page's other people in either direction (`block_pairs`, from
  `MESSAGE_BLOCKS` only, so an ended block never counts), and the unread
  counts (`unread_counts`: one grouped query, each conversation's own range
  `id > read pointer`, messages the user did not send; unsent messages and
  those whose sender has gone count, as before). The availability and role
  checks are unchanged and need no query. `conversation_data` (the answer
  of POST `conversations/`, block and unblock, and a new Mock Buyer) is
  `page_data` for one conversation. **Sending still re-checks blocks**:
  `block_state(user, other)` with no page facts runs its own query, inside
  the message POST's transaction, as do the upload slot and the Mock
  Buyer's reply. About 6 statements for the unpaged list and 7 with
  `?limit=` (the account, the page and its count, then the four above).
- **Unsending** (capstone ticket 36, [shared/unsend.py](../shared/unsend.py)):
  only the sender, until `created_at` + `MESSAGE_UNSEND_MINUTES` (15; each
  message carries it as `unsend_until`); 403 for the other person, 409 after
  the limit, 200 again for one already unsent. It sets
  `CONVERSATION_MESSAGES.unsent_at` and deletes nothing: both people get
  `unsent: true` with an empty `body`, no `images` (the image route answers
  404) and a `last_message` preview with no text, and see "Message unsent".
  Staff's message report page reads the stored text and images, marked
  "Unsent by the sender …", so a report made before the unsend keeps its
  copy (reports are per conversation and read the live messages, so there is
  no separate copy to keep). Allowed while blocked; no notification.
- The web UI ([shared/static/shared/messages.js](../shared/static/shared/messages.js))
  polls every 30 seconds. There is no websocket or push. See "Messages,
  Notifications and Payout number" in §14.

**Mock buyers** ([farmers/mock_buyers.py](../farmers/mock_buyers.py), needs
`ENABLE_MOCK_BUYERS=true`) let a farmer create real, private test buyer accounts
that send canned replies 10–20 seconds after a message, while the dashboard is
open. Deleting one removes its conversations, images and user row.

The older one-way `FARMER_MESSAGES` table remains, but its endpoints have been
removed.

### Notifications

Code: [shared/notifications.py](../shared/notifications.py) (service and
channels) and [shared/notification_api.py](../shared/notification_api.py)
(inbox). Table `NOTIFICATIONS` (`api.0021`); a page of the inbox reads
`notification_newest_idx` (`api.0033`, §17).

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
  `shared.notifications.EmailChannel,shared.sms_notifications.SmsChannel,shared.push.PushChannel`).
- **Email** is sent only for events marked `email=True` (review decisions,
  farmer document requests, Payout number requests and decisions, a Payout
  waiting for a number), to the user's active `EMAIL_ADDRESSES`
  rows, or for Mover Managers without one, the Mover's `contact_email`.
- **SMS** (`shared.sms_notifications.SmsChannel`, capstone ticket 15): see
  "SMS" below. **Push** (`shared.push.PushChannel`, capstone ticket 35):
  see "Push notifications" below. Another channel is a class with
  `send(notification, email)` (copy `LogChannel`) added to
  `NOTIFICATION_CHANNELS`. Nothing else changes.
- **Names, not roles (UI refresh ticket 19).** Texts name the other parties
  of the Order through
  [businesses/party_names.py](../businesses/party_names.py): a Farmer is
  "Ana Dela Cruz of Dela Cruz Farm" (`OrderNames.farmer`), or "Ana Dela Cruz"
  where the sentence names the Farm (`farmer_person`); a Buyer is their
  Business name (`buyer`); a Mover is its `mover_name` (`mover`, the active
  Delivery's Mover). A missing name falls back to the next most specific one
  (the Farm for a Farmer with no first or last name), then to the role word
  ("the Farmer"); never a username. Texts are written per reader, who is
  "you"; `OrderNames(terms, viewer)` gives "you" for the viewer's own party.
  `cap()` starts a sentence, `possessive()` gives "Reyes Grocery's". A
  message's sender is named by `account_name(user)`: Business, else Mover,
  else first and last name, else their first Farm, else "Someone". Email
  carries the same title and body, so emails follow. Examples: the Buyer
  reads "Ana Dela Cruz of Dela Cruz Farm accepted your order of 20.00 kg of
  Tomato" and "Bautista Hauling picked up your 20.00 kg of Tomato"; the
  Farmer "Reyes Grocery proposed an order of 20.00 kg of Tomato"; the Mover
  "Reyes Grocery's order of 20.00 kg of Tomato from Ana Dela Cruz of Dela
  Cruz Farm is complete." The v1/v2 texts (`order.placed`,
  `delivery.assigned`, `trip.*`) are unchanged.

| Kind | Sent to | When | Email |
|---|---|---|---|
| `account.approved` / `account.rejected` | Applicant | Staff review of a Farmer, Buyer or Mover Manager code request | yes |
| `account.verified` | The user | Code verified, or staff manual verification | no |
| `documents.requested` | Farmer | Staff request more documents | yes |
| `order.placed` | Farmer | Buyer reserves stock (V1 and V2) | no |
| `delivery.assigned` | Mover Manager | A v1/v2 order names their Mover | no |
| `order.cancelled` | Farmer and the assigned Mover's Manager (v1/v2); Buyer, Farmer and any Mover holding the Delivery (v3) | Buyer cancels a v1/v2 order; Staff cancel a v3 Order (moves no money), the Buyer cancels an unchosen Delivery, or the system cancels one whose Buyer didn't answer within 2 days | no |
| `order.proposed` | Farmer | Buyer proposes a v3 Order | no |
| `order.accepted` | Buyer | Farmer accepts (says what they pay once they have the produce) | no |
| `order.declined` | Buyer | Farmer declines, with the reason | no |
| `order.withdrawn` | Farmer, and any Mover who chose it | Buyer withdraws | no |
| `order.lapsed` | Buyer and Farmer | A Buyer Pickup was not collected within 3 days after its Pickup Date, or after the Buyer switched to it (ticket 45) | no |
| `preorder.short` | Farmer (Staff are emailed), and each short Preorder's Buyer (architecture ticket 06) | Stock entered for a Crop does not cover its accepted Preorders | no |
| `order.payment_requested` | Buyer | A delivered Order Arrived, or a Buyer Pickup was collected: pay now (tickets 39-40) | no |
| `order.payment_reminder` | Buyer | 4 hours before the 24 hours to pay run out (ticket 43) | no |
| `order.payment_overdue` | Buyer (Staff are emailed) | The 24 hours to pay ran out: a Strike, and no new Orders until they pay (ticket 43) | no |
| `order.unpaid` | Buyer, Farmer and whoever carried it | Staff closed an overdue Order as Unpaid; nobody is paid (ticket 43) | no |
| `order.picked_up` | Buyer; the Farmer when a Mover picked it up (capstone ticket 27) | A delivered Order was Picked Up | no |
| `order.problem` | Farmer and the Mover who carried it | Buyer reports a problem | no |
| `order.problem_settled` | Buyer, Farmer and whoever carried it | Staff settled a reported problem: what the Buyer pays, and each Payout (ticket 44) | no |
| `order.completed` | Buyer, Farmer and the Mover who carried it | Order Completed | no |
| `order.rate_requested` | Buyer, Farmer and the Mover who carried it | Order Completed: rate the others by `rate_by` (capstone ticket 37) | no |
| `rating.comment_not_shown` | The Rating's writer | Staff rejected their comment, with the reason and the last day to rewrite it (capstone ticket 39) | no |
| `rating.reviewed` | The person rated who asked | Staff decided their Rating Review (capstone ticket 39) | no |
| `crop_type.approved` / `.rejected` / `.matched` | The Farmer who proposed it | Staff decided a Proposed Crop Type (`data.crop_type_id`; `matched_to` too; capstone ticket 43) | no |
| `map_pin.missing` | Farmer, Buyer or Mover Manager | Verified while a Farm, the Business or the company address has no map pin; once per Account (`data.needed`; capstone ticket 48, §7) | no |
| `strike.reviewed` | The Buyer, or the Mover Manager, whose Strike it is | Staff decided their Strike Review (UI refresh ticket 20; Movers since architecture ticket 07) | yes |
| `strike.recorded` | Mover Manager | Staff recorded the Mover's no-show: what to do now and the review offer (architecture ticket 07) | no |
| `delivery.chosen` / `delivery.released` | Buyer and Farmer | A Mover chooses / releases an Open Delivery (or Staff record a no-show) | no |
| `delivery.unchosen` | Buyer and Farmer | No Mover by the Pickup Date; and when the Buyer switches to Buyer Pickup | no |
| `load.ready` | Mover Managers whose saved filters match | A Consolidation Group became a Ready Load (once per Mover per group; capstone ticket 11) | no |
| `payout.needs_number` | Payout recipient | A Payout waits for a Payout number | yes |
| `payout.sent` | Payout recipient | A Payout succeeded | no |
| `payout_number.requested` / `.approved` / `.rejected` | Farmer or Mover Manager | Payout number change requested or reviewed | yes |
| `trip.planned` / `trip.in_transit` / `trip.completed` | Buyer and farmer of each order on the trip | Trip created or its status changes | no |
| `message.received` | Recipient | New message; at most one unread per conversation | no |

Inbox routes, mounted under each role's prefix with that role's
authentication and Order loader (`notification_patterns(auth, orders)`):

| Route | Purpose |
|---|---|
| `notifications/` | GET, newest first. `?unread=1`; supports `?limit=`/`?offset=`. Items: `notification_id, kind, title, body, data, created_at, read_at, order`. |
| `notifications/unread-count/` | GET `{"unread": n}` |
| `notifications/<id>/read/` | POST: mark one read (404 for another user's) |
| `notifications/read-all/` | POST `{"marked_read": n}` |

`order` (UI refresh ticket 19, read-only) is the Order a notification's
`data.order_id` names, **as it is now** and as the reader's own Orders API
shows it, or `null`: the Buyer's `buyer_order_data`, the Farmer's
`farmer_order_data`, the Mover's `chosen_delivery_data`. Each role's loader
(`buyer_orders_by_id`, `farmer_orders_by_id`, `mover_orders_by_id`) reads
only that reader's own Orders, one query set per page, so a reader no longer
a party (a Mover who gave the Delivery back, or whose Order was withdrawn)
and a v1/v2 order get `null`. `notifications/<id>/read/` returns the same
shape.

The three web dashboards include the shared widget
([shared/templates/shared/notifications.html](../shared/templates/shared/notifications.html),
[shared/static/shared/notifications.js](../shared/static/shared/notifications.js)):
a Notifications view, an unread badge that refreshes every minute, and
click-through to the related view (`data-routes`; a full kind such as
`delivery.assigned` wins over its prefix `delivery`). A route may name a field
of `data`, as in `orders/{order_id}`; a notification without that field opens
the part before the `/` (ticket 07). The v3 `order.*`,
`delivery.chosen/released/unchosen` kinds carry
`{"order_id": n, "version": 3}` in `data` (`order_notices.tell`).

Under an Order notification's text the page shows what the Order is about
now (ticket 19), from `item.order` through `ordersV3.noteDetails(order,
role)` in [orders_v3.js](../shared/static/shared/orders_v3.js): the Order's
stage as a small label (the Orders headline, so an old notification never
misleads: "Ready to pay"), then two lines, each a list of parts, most
needed first: the amount as the reader sees it ("Total ₱1,209.00", the
Farmer's "Payout", the Mover's "Delivery Fee"), the Pickup Date and the
price ("₱49.00/kg"); and the Farm, its place and how it travels ("Dela Cruz
Farm · Arayat, Pampanga · Bautista Hauling delivers"; no travel once the
Order is over). The block is a row of its own across the item, lined up with
the text. Each line is one row high: parts that don't fit wrap into a
hidden second row, so a 390 px phone drops a line's last parts whole
(usually the price and the travel) instead of wrapping to more lines; the
whole text is the block's `title`, and a tap opens the Order. The portal
comes from `data-portal`. Older notifications show it too, since it comes
from the Order, not the text.

On a phone (below 480 px) an Order notification (`li.has-order`) shows at
most two lines of its own text and no chevron, so the title wraps less: its
details and the Order a tap opens say the rest (ticket 18). The whole text
stays in the page for screen readers and shows on a computer. A notification
without an Order keeps its whole text. Each kind's prefix has an icon
(`ICONS` in `notifications.js`); `strike.*` (a Strike recorded, or a
Strike Review's outcome) shows a flag and opens Profile in the Buyer and
Mover portals.

- **Buyer:** Order and Delivery notifications open `#orders/<order_id>`, the
  Order itself (ticket 06 selects it in the Orders view).
- **Farmer:** they open Orders.
- **Mover:** they open My deliveries, `order.completed` too
  (`#orders/<order_id>`, code review P12); v1 `delivery.assigned` and
  `order.placed` open Deliveries. My deliveries lists only Orders still to
  carry, so a link to one no longer listed says above the list that it was
  completed or ended and that a completed Order's Delivery Fee shows among
  the Payouts on Profile.
- Tickets 09 and 11 switch the Farmer and Mover to `orders/{order_id}` once
  their Orders views can select one Order.
- In every portal `order.rate_requested` and `rating.*` (`rating.due`,
  ticket 40) open Profile, where the Ratings panel lists the Orders to rate
  (capstone ticket 37). The rating screen opens by itself on the next load.
- `payout_number.*` notifications open Profile; `payout.*` open Home (Farmer)
  or Profile (Mover).

### Order notices (architecture ticket 06)

Code: [businesses/order_notices.py](../businesses/order_notices.py). One
table, `EVENTS`, says for each Order event (`OrderEvent`: proposed,
accepted, declined, collected, picked up, arrived, completed, withdrawn,
the three cancels, closed Unpaid, lapsed, switched to Buyer Pickup,
Preorder short, payment reminder and overdue, Problem reported and settled
(at an amount or at nothing), Delivery chosen and given back, no Mover
chose it, a Mover's no-show Strike, shared pickup suggested, rate requested,
Rating due) who is told (`buyer`, `farmer`, `mover`: whoever carries it for
a Mover), under which kind, and which Text each party is sent (`Notice.text`,
an SMS catalogue id, or none; `Notice.name` is the value its `{name}` stands
for). Whether a Text is on by default is `SMS_KINDS` (§12 "SMS").

- **Callers only name the event** and hand over who is told and the facts
  of the moment, inside the event's transaction:
  `tell(OrderEvent.CLOSED_UNPAID, terms, buyer=…, farmer=…, mover=…)`, with
  e.g. `strike=`, `was_picked_up=`, `old_fee=`, `released_mover=`,
  `mover_company=`, `pool=`, `rate_by=`, `short=`, `farmer_carried=`,
  `pay_by=`. The
  Order lifecycle's endings call it from their `Ending.tell`; the payment
  window, Problems, releases, choosing a Delivery, the shared pickup nudge
  and the Ratings call it too. None of those modules calls `notify()`
  (`businesses/test_order_notices.py` checks), and `order_core.notify_order`
  is gone.
- **Wording** is the message catalogue's: in-app titles and bodies are
  `IN_APP["en"]["notice.<event>.<party>.title"/".body"]` in
  [shared/sms_catalogue.py](../shared/sms_catalogue.py), with shared pieces
  `notice.part.*` (the to-pay sentence, a reason, the Strike sentence, …),
  rendered by `render_in_app()` (never cut, keeps "₱"; English only for
  now). The Strike module's own sentences (`strikes.strike_notice`) end a
  Strike notice as before. Each value is worked out once from the Order at
  the moment of the event, and only if some wording names it (`APP_VALUES`,
  `SMS_VALUES`, plus each event's `extras`); the Text's values travel with
  the notification (`notify(text=…)`), so nothing re-reads the Order after
  commit (Q36). Push shows the in-app title and body (ADR 0010).
- **Tests:** `businesses/test_order_notices.py`: every party an event names
  has its in-app wording; every Text fits one 160-character Text with the
  longest values and ends as written; the kinds texted to each role are
  what `SMS_KINDS` offers it; every `OrderEvent` the Order code names is in
  the table and the other way round; and end to end, an event reaches the
  inbox, the fake SMS port and the fake push port with the values of the
  moment.
- **`order_values(order_id)`** (moved here from `shared/sms_notifications`)
  gives an Order's Text values as it is now, for SMS Command replies.

### SMS (ADR 0008)

Two-way SMS for Farmers on keypad phones (the paper's Objective 2). Built in
capstone tickets 15-19; the real provider is chosen in ticket 20 and wired in
ticket 21.

```mermaid
flowchart LR
    N[notify] -->|after commit| C[SmsChannel]
    C --> P[shared/sms.py send_message]
    P --> K[shared/sms_catalogue.py render]
    P --> V[provider: fake / real]
    P --> L[(SMS_MESSAGES)]
```

- **The port** ([shared/sms.py](../shared/sms.py)): `send_message(phone,
  message_id, language, user=…, secret=…, **values)` renders a catalogue
  message, sends it through the provider `SMS_PROVIDER` names and logs it in
  `SMS_MESSAGES` (`api.0025`; values named in `secret`, such as confirmation
  codes, are masked there). It returns the logged row, or `None` when SMS is
  off or the provider failed; it never raises. A provider has `name` and
  `send(phone, text) -> provider message id`. `fake`
  ([shared/fake_sms.py](../shared/fake_sms.py)) sends nothing; it keeps
  texts in `OUTBOX` (one process) for tests and, in full, in
  `FAKE_SMS_TEXTS` (`FakeSmsText`, `api.0029`, ticket 29) for the Staff SMS
  tester. The **Fake SMS page** (`/api/sms/fake/`, DEBUG and `fake` only,
  otherwise 404) lists the logged texts. Empty `SMS_PROVIDER` (production until ticket 20): nothing is sent,
  an INFO line is logged. Log lines name the message id and Account id, never
  the phone or the text.
- **The message catalogue** ([shared/sms_catalogue.py](../shared/sms_catalogue.py)):
  every SMS text, keyed by message id, one dict per language in `CATALOGUE`.
  English (`en`) has every message; a language that lacks one falls back to
  English, and `languages()` (what an Account may choose) is the catalogue's
  keys, so **adding a language is adding a dict, no code change**. Command
  words stay English in every language. `render()` makes values plain ASCII
  (GSM 7-bit: "ñ" → "n", money as "P49.00"), cuts free text (`TEXT_WIDTHS`:
  crop 20, name 24, reason 40, …) and, if the text is still over 160
  characters, cuts the longest free text further; numbers are never cut.
  `shared/test_sms_catalogue.py` renders every English message with the
  longest realistic values.
- **SMS setting** (`SMS_SETTINGS`, one row per Account, `shared.models.SmsSetting`):
  `enabled` (default off; no row means off), `language` (default `en`),
  `kinds` (null means the role's defaults). API: `GET/PUT/PATCH
  {role}/sms-settings/` ([shared/sms_settings_api.py](../shared/sms_settings_api.py),
  mounted by `sms_setting_patterns(auth)` under each role), and a "Text
  messages" panel on each portal's Profile
  ([shared/templates/shared/sms_setting.html](../shared/templates/shared/sms_setting.html),
  [shared/static/shared/sms_setting.js](../shared/static/shared/sms_setting.js)).
- **SMS notifications** ([shared/sms_notifications.py](../shared/sms_notifications.py)):
  `SmsChannel` texts a notification when the Account turned SMS on, chose
  that kind, and the Account and its phone are Verified
  (`PHONE_NUMBERS.is_verified = 1`). `SMS_KINDS` lists the kinds each role
  may have texted, with an English label, and per role the defaults
  (`SmsKind.defaults`; Farmer: `order.proposed`, `order.rate_requested`
  (capstone ticket 37), `rating.due` (ticket 40), `payout.sent`; Buyer:
  `order.accepted`, `delivery.unchosen` (architecture ticket 06),
  `order.picked_up`, `order.payment_requested`; Mover Manager:
  `payout.sent`). An SMS-only Account's defaults are every kind of its role
  (`default_kinds(user, sms_only)`, capstone ticket 27): a Farmer with no
  app hears of each Order it is in by text. Defaults are not stored
  (`kinds` null means the role's defaults), so a new kind reaches every
  Account that never chose its own; its `kinds` stay editable like anyone's.
  **An Order notice hands its Text over** (architecture ticket 06):
  `notify(..., text=(message_id, values))` keeps the Text on the
  notification for the channels, worked out at the moment of the event by
  the Order notices' table ([businesses/order_notices.py](../businesses/order_notices.py),
  §12 "Order notices"), so the channel never reads the Order after commit
  and `shared` imports nothing from `businesses` for it. A notification
  with no Text (an event that texts nobody of that party) is not texted.
  `payout.sent` reads the Payout named by the notification's `payout_id`;
  the three `crop_type.*` kinds (ticket 43) read the proposal
  (`crop_type_values()`: `crop` the proposed name, `name` the approved or
  matched one, `reason` without its last full stop); `map_pin.missing`
  (ticket 48) is texted only when a Farm needs the pin (`farm`: the Farm
  names). Those are texted as the catalogue message named after the kind.
  There is no separate "arrived" kind: an Arrived Order texts the Buyer
  `order.payment_requested`. Like every channel it runs after commit and a
  failure is logged by `deliver()`, never raised.
- **Texts of Order events** (the catalogue ids each party gets; ticket 06
  added the last seven kinds):

  | Event | Kind | Texted to: catalogue id |
  |---|---|---|
  | Proposed | `order.proposed` | Farmer: `order.proposed` |
  | Accepted / Declined | `order.accepted` / `order.declined` | Buyer: same id |
  | Collected, Arrived (pay now) | `order.payment_requested` | Buyer: same id |
  | Picked Up | `order.picked_up` | Buyer; Farmer when a Mover picked it up: same id |
  | Completed | `order.completed` | everyone: same id |
  | Withdrawn | `order.withdrawn` | Farmer, Mover: same id |
  | Cancelled (by Staff, by the Buyer after no Mover chose it, unanswered) | `order.cancelled` | everyone told: same id |
  | Delivery chosen | `delivery.chosen` | Buyer, Farmer: same id |
  | Shared pickup suggested | `order.shared_pickup_suggested` | Farmer: same id |
  | Rate requested / Rating due | `order.rate_requested` / `rating.due` | Farmer: same id |
  | Lapsed | `order.lapsed` | Buyer: `order.lapsed`; Farmer: `order.lapsed_farmer` |
  | Problem reported | `order.problem` | Farmer, Mover: `order.problem` |
  | Problem settled | `order.problem_settled` | Buyer: `order.problem_settled` (at nothing: `order.problem_settled_free`); Farmer: `order.problem_settled_farmer`; Mover: `order.problem_settled_mover` (at nothing, both: `order.problem_settled_no_payout`) |
  | Closed as Unpaid | `order.unpaid` | Buyer: `order.unpaid`; Farmer, Mover: `order.unpaid_no_payout` |
  | Delivery given back | `delivery.released` | Buyer, Farmer: `delivery.released` |
  | No Mover chose the Delivery | `delivery.unchosen` | Buyer: `delivery.unchosen`; Farmer: `delivery.unchosen_farmer` |
  | Switched to Buyer Pickup | `delivery.unchosen` | Farmer: `delivery.unchosen_pickup` (the Buyer chose it in the app: not texted) |
  | Preorder short | `preorder.short` | Farmer: `preorder.short` (the Order numbers); Buyer: `preorder.short_buyer` |

  Payment reminders and overdue notices, and the Mover's no-show Strike,
  are in-app (and push) only.
- **Inbound texts** ([shared/sms_inbound.py](../shared/sms_inbound.py),
  capstone ticket 16): `POST /api/sms/inbound/` takes the provider's body
  (`provider.parse_inbound(data)`; the fake provider reads `{"message_id",
  "from", "text"}`) with `X-SMS-Token` = `SMS_INBOUND_TOKEN` (constant-time;
  none set: 401), throttled per IP (`sms_inbound_ip`, 600/minute). Every
  valid request gets `200 {"received": true}`, whoever sent it and even for
  a repeat, so the answer never tells whether a number has an Account.
  `receive()` then: logs the Text in `SMS_MESSAGES` (unique per provider and
  provider message id for inbound rows, so a repeat is dropped; `YES` and
  `VERIFY` codes are stored as `****`); ignores a phone past
  `SMS_TEXTS_PER_HOUR`; finds the sender, the one Account that is Verified
  with a Verified phone matching any spelling of the number (none, or more
  than one: unknown); gives an unknown number `reply.unknown_sender` at most
  once a day; parses the SMS Command
  ([shared/sms_parser.py](../shared/sms_parser.py)); runs its handler; and
  texts the reply to the same phone after commit, in the sender's SMS
  language. A handler that raises unexpectedly is logged and answered
  `reply.error`. Commands are for Farmers; a Buyer or Mover Manager gets
  `reply.help_other` / `reply.farmers_only`.
- **The parser** (`parse(text) -> Command(word, args)` or `ParseError(message_id,
  **values)`): case-insensitive, extra spaces ignored, an optional
  `SMS_KEYWORD` first; an empty text or the keyword alone is `HELP`. Each
  command word has a grammar in `GRAMMARS`. Words are the same in every
  language. Ticket 16: `HELP [command]`, `ORDERS`, `YES <4 digits>`.
- **Confirmation Codes** ([shared/sms_confirmations.py](../shared/sms_confirmations.py),
  `SMS_CONFIRMATIONS`): a handler for a command that changes something calls
  `ask(user, phone, action, params)` and texts the code; `YES <code>` from
  the same phone within 10 minutes runs `farmers.sms_commands.ACTIONS[action]`
  once (`take()` locks the row and marks it used). Only an HMAC of the code
  (keyed by `SECRET_KEY` and the Account) is stored. A wrong code counts
  against every open confirmation of that phone; the third cancels them all.
  Replies: `reply.code_none_open`, `_wrong`, `_expired`, `_cancelled`.
- **Farmers' commands** ([farmers/sms_commands.py](../farmers/sms_commands.py)):
  `COMMANDS[word](sender, args) -> Reply` and `ACTIONS`. `ORDERS` lists
  proposed and accepted Orders, newest first, each `<order> <crop> <kg>kg
  P<price> new` or `… pickup MM/DD`; when they don't fit one Text it shows
  as many as fit and how many there are (`orders.list_more`). Each Order
  the Farmer can act on by text names its next steps (architecture ticket
  10): `next_steps` asks the Order policy for the Farmer's Available Actions
  (`facts_by_order` once for the list) and maps each through `NEXT_STEPS` to
  its SMS Command, `accept` → `ACCEPT 12 MM/DD`, `decline` → `DECLINE 12`,
  `picked_up` and `collected` → `PICKED 12` (`arrived` and `photo` are done
  in the app, so none); the item is then `orders.item_<status>_next`, e.g.
  `12 Okra 5.5kg P38.00: ACCEPT 12 MM/DD or DECLINE 12` (a proposed one drops
  "new") or `… pickup 12/24: PICKED 12`. A Mover's Order names none. The
  steps are never cut and are never dropped to fit more Orders: more than
  fit one Text means fewer shown, with the count, still one reply.
  `ORDERS <page>` (architecture ticket 12; the parser's `orders_args`, page
  1 by default) shows the rest: `page_reply` walks the same items, newest
  first, filling each page as page 1 is filled (every item left if they
  fit `orders.list` / `orders.page_last`, else as many as fit
  `orders.list_more` / `orders.page_more`, at least one), and every page
  but the last ends `More: ORDERS <n+1>` (it said "More in the app."
  before). A page past the last is `orders.page_none`; no Orders is
  `orders.none` on any page. Nothing is stored between pages: each is
  worked out when it is asked.
  `farmers/test_sms_orders.py` checks every step word is a command and every
  Farmer action has one or is app-only.
  Ticket 17 adds `LIST <crop> <kg> <price> [F<farm>]`, `STOCK <listing>
  <kg>`, `PRICE <listing> <price>`, `EXP <listing> <amount> <note>` (each
  asks for a Confirmation Code; the actions `list`, `stock`, `price`, `exp`)
  and read-only `SUGGEST <listing>` (`listing_pricing_data`, an estimate).
  `LIST`, `STOCK` and `PRICE` ask the Listing module (§9,
  `farmers/listings.py`, architecture ticket 05) before asking for a code
  (`check_post`, `check_change`; `LIST` asks `refuse_unlistable` as soon as
  the crop is known, before the Farm) and the action runs it (`post`,
  `change`), which checks again at `YES`; `listing_refused()` texts its
  refusal (`reply.farm_no_pin`, `reply.listing_unknown`, `reply.no_farm`,
  else `reply.not_done` with its message). The adapter keeps no copy of a
  rule: no serializer, no pin check. `EXP` validates with
  `ListingOperatingExpenseSerializer` before asking and `add_expense` checks
  again; its refusal is `reply.not_done` with the serializer's first error. A crop is found by
  `CROP_TYPES.crop_name` (any case), then by a **Crop Alias**
  (`CROP_ALIASES`, `farmers.0020`) that Staff keep on the Crop names page
  (the Region III local names are seeded by `farmers.0026`, §9). A
  Farmer with several Farms is asked to end LIST with `F<farm id>`.
  Ticket 18 adds `ACCEPT <order> <date>`, `DECLINE <order> [reason]` and
  `PICKED <order>` (actions `accept`, `decline`, `picked`), carried out by
  `order_flow.accept` / `decline` and `farmers/orders_v3.farmer_picked_up`
  (shared with `picked-up/`). Before asking for a code the handler checks
  the Order is the sender's and in the right status (a courtesy; order_flow
  checks again at `YES` and its `OrderFlowError` message is the reply). The
  date is `pickup_date(word, today)` in the parser: `MM/DD` takes the year
  nearest today, so a day just gone stays in the past and is refused by
  `order_flow.check_pickup_date`. `ARRIVED` is refused by the parser
  (`reply.arrived_in_app`), and a Mover's Order by `PICKED`.
  Ticket 28 adds `SHARE <order>` / `NOSHARE <order>` (actions `share`,
  `noshare`; `reply.not_shareable` for any Order but an Accepted one a Mover
  carries, `reply.share_already` / `reply.noshare_already` with no code when
  nothing would change), through `farmers/shared_pickup.set_shared_pickup`,
  which checks again at `YES` with the row locked.
  Ticket 41 adds `RATE <order> [MOVER|BUYER] <stars>` (1 to 5, no comment;
  the Buyer unless `MOVER` is named), `SKIP <order>` and `SKIP ALL`
  (actions `rate`, `skip`, `skip_all`), through `businesses.ratings.answer`
  and `businesses.ratings_due.skip`, as the Ratings API. Before the code,
  `rating_order` refuses an Order that isn't the sender's
  (`reply.order_unknown`), not Completed (`reply.rate_not_completed`) or
  past its 7 days (`reply.rate_closed`); `RATE` also refuses a Mover on an
  Order no Mover carried (`reply.rate_no_mover`) and a revealed Rating
  (`reply.rate_fixed`), and `SKIP` one with nothing left
  (`reply.skip_nothing`, `reply.skip_all_nothing`), all with no code. The
  skip codes' texts are the "Are you sure?" step (`confirm.skip`,
  `confirm.skip_all`). `SKIP ALL` stores the ids of the Orders due when it
  was asked and skips those still in their window at `YES`.
  `done.rate_then_mover` / `_then_buyer` name who is left to rate on the
  Order. While the Farmer has Ratings Due, `LIST`, `STOCK`, `PRICE` and
  their `YES` actions are refused by the New Commitment gate (architecture
  ticket 02: `refuse_if_waiting` before a code, `command_refused` at `YES`,
  in `farmers/sms_ratings.py`): they reply `rating.first` (one Order: "reply RATE 12 5 (1-5
  stars) or SKIP 12") or `rating.first_many` (the Order numbers that fit,
  and SKIP ALL) instead. Everything else, `EXP`, `SUGGEST`, the Order
  commands and `YES` for them included, runs as usual. `reply.help` was
  reworded shorter ("Send HELP and one, e.g. HELP RATE") to fit RATE and
  SKIP in one Text; `HELP RATE` / `HELP SKIP` explain them.
  Architecture ticket 08 adds `OFF <listing>` (action `off`): an SMS-only
  Farmer takes a Listing off sale through `listings.take_down`, as the
  app's `PATCH listings/<id>/` `{"is_active": false}`. `owned_listing`
  refuses a Listing that isn't the sender's (`reply.listing_unknown`); one
  already off sale gets `reply.off_already` with no code; otherwise
  `check_change` with `TAKE_DOWN` runs before the code (`confirm.off`) and
  `take_down` again at `YES` (`done.off`). It never calls
  `refuse_if_waiting` and `TAKE_DOWN` never asks the New Commitment gate,
  so it works while Ratings are Due (Q20). `OFF` is in `reply.help` and
  `HELP OFF` is `usage.off`; it is not an Order action, so `NEXT_STEPS`
  never names it.
  Architecture ticket 12 adds `ON <listing>` (action `on`): puts a Listing
  back on sale with `listings.change` and `PUT_ON_SALE`
  (`ListingChange(is_active=True)`), the very change the app's `PATCH
  listings/<id>/` `{"is_active": true}` makes (a test checks they are
  equal), so the rules are the app's: it isn't `takes_down_only`, so it is
  a New Commitment (`refuse_if_waiting(CHANGE_LISTING)` before the code,
  the gate again at `YES`, `rating.first` either way while Ratings Due);
  the Farm needs its map pin (`reply.farm_no_pin`); a deleted Listing isn't
  in `owned_listings`, so it gets `reply.listing_unknown` and never comes
  back. One already on sale gets `reply.on_already` with no code; otherwise
  `confirm.on`, then `done.on` (stock and price). `done.off` and
  `reply.off_already` now say "send ON <listing> or put it on sale in the
  app". `STOCK` on a hidden Listing saves the stock and replies
  `done.stock_hidden` ("still off sale; to sell it, send ON 12") instead of
  `done.stock`'s "for sale"; `done.price` never said "for sale" and is
  unchanged. `ON` follows `OFF` in `reply.help` (156 characters); `HELP ON`
  is `usage.on`. Not an Order action either, so not in `NEXT_STEPS`.
- **Audit**: every inbound Text is in `AUDIT_LOGS`, target `SMS_MESSAGES`
  and the Text's id: `SMS_COMMAND` (user the sender; `{"command",
  "reply"}`), `SMS_FROM_UNKNOWN_NUMBER` (no user) or `SMS_THROTTLED`. No
  phone number or text in the entry.
- **VERIFY** (ticket 19): `receive()` hands `VERIFY <code>` to
  `farmers.sms_commands.verify_by_text` before looking up the sender, since
  the phone is not Verified yet. It runs
  [farmers/verification.py](../farmers/verification.py)
  `verify_farmer_code` (shared with `POST /api/farmers/verify-code/`) after
  `FarmerCodeRecoverySerializer`'s normalizing, under `CodeAccountThrottle`
  keyed on the phone (`code_account`, the same budget as the API for the
  same spelling). Replies: `verify.done`, `verify.wrong` (any number, so it
  never tells whether a number is registered), `verify.documents`,
  `verify.too_many`, `verify.already` (the sender is already Verified),
  `usage.verify`. Audited `SMS_VERIFY`; the code is logged as `****`.
- **SMS-only Accounts** (ticket 19): `SMS_SETTINGS.sms_only` (`api.0027`)
  marks a Farmer Staff registered on the **Register a Farmer** page; SMS is
  on for them from the start, with every Farmer kind on by default (ticket
  27; `kinds` stays null, so a kind added for Farmers later is on for them
  too).
- **Fake SMS page** (DEBUG and `fake` only, kept for local use): a form texts
  the server as any phone, through the same `receive()`. Texts the fake
  provider sent show in full, Confirmation Codes included, from
  `FAKE_SMS_TEXTS`; the log keeps them masked. No permission and no audit,
  so it never answers on a server with DEBUG off.
- **Staff SMS tester** (capstone ticket 29; ADR 0008 amended): the same on a
  test server with DEBUG off, for Staff with `api.test_sms` (no group). See
  the page in §13. **The fake provider's copy** (`FakeSmsText`: provider
  message id (unique), phone, full text, `created_at`): written by
  `FakeSmsProvider.send` in a savepoint (a failure is logged and the text
  still counts as sent), rows older than `KEEP_FOR` (one day) deleted on each
  write. Only `fake_sms.full_texts(logged rows)` reads it, and only for
  texts the log shows as sent by the fake provider, so an inbound message id
  can never show a sent text. `fake_sms.fake_provider_on()` (the configured
  provider is `FakeSmsProvider`) gates the tester, its menu item and the
  Fake SMS page. `SMS_MESSAGES` still never stores a code.

### Push notifications (ADR 0010)

Phones show notifications while the app is closed (capstone ticket 35,
frontend team request C1). Built like SMS (ADR 0008): one port, a `fake`
provider, one adapter that knows the provider.

```mermaid
flowchart LR
    N[notify] -->|after commit| C[PushChannel]
    C --> P[shared/push.py push_notification]
    P --> D[(PUSH_DEVICES)]
    P --> V[provider: fake / fcm]
    V -->|token no longer valid| P
```

- **The port** ([shared/push.py](../shared/push.py)): `PushChannel` pushes
  every notification to every phone the Account registered, unless the
  Account turned push off. The push is the notification's `title` and
  `body` (body cut at 1,000 characters, left out when empty) with `data`:
  `notification_id`, `kind` and the notification's own `data`, every value a
  string (numbers and lists as JSON); keys FCM keeps for itself (`from`,
  `notification`, `message_type`, `google…`, `gcm…`) are left out. A
  provider has `name` and `send(token, title, body, data)`; it raises
  `InvalidToken` when the token will never work again, and the port deletes
  that device, or `PushFailed` (or anything else) for a failure, which is
  logged and the device kept. One phone failing never stops the others. Log
  lines name notification, device and Account ids, never tokens.
- **Providers.** `PUSH_PROVIDER=fake`
  ([shared/fake_push.py](../shared/fake_push.py)) keeps pushes in `OUTBOX`
  (one process); `forget(token)` makes it answer as FCM does for an
  uninstalled app. `fcm` ([shared/fcm.py](../shared/fcm.py)) calls the FCM
  HTTP v1 API with `urllib`: it signs a JWT (RS256) with the service
  account's private key, trades it at the account's `token_uri` for an
  access token (kept per process until 60 s before it expires; forgotten on
  a 401), and POSTs `{"message": {token, notification, data, android:
  {priority: high, sound default}, apns: {sound default}}}` to
  `projects/<project_id>/messages:send`, 5 s timeout. `UNREGISTERED`,
  `SENDER_ID_MISMATCH` and `INVALID_ARGUMENT` naming `message.token` are
  `InvalidToken`; every other refusal is `PushFailed`. Signing needs the
  `cryptography` library, in requirements.txt since 2026-12-20 (ADR 0010):
  without it the adapter refuses to start and push stays off, logged at
  WARNING. Without a service account (`FCM_SERVICE_ACCOUNT_JSON` or
  `FCM_SERVICE_ACCOUNT_FILE`) push is off, logged at INFO per notification
  for an Account with phones.
- **Devices** (`PUSH_DEVICES`, `api.0029`): one row per FCM registration
  token (unique), with the Account, `platform` (`android`, `ios` or empty),
  `created_at` and `last_seen_at`. `POST {role}/devices/` registers (201
  new, 200 again; a token another Account registered moves to this one, the
  last to sign in on the phone); an Account keeps its 10 most recently seen
  (`MAX_DEVICES`). `DELETE {role}/devices/` (`{"token"}` or `?token=`) is
  for sign-out: it only removes the caller's own row and answers 204 either
  way. Code: [shared/push_api.py](../shared/push_api.py), mounted by
  `push_patterns(authentication)` in the three role APIs.
- **The push switch** (`PUSH_SETTINGS`, `api.0029`): `{role}/push-settings/`
  GET, PUT or PATCH `{"enabled"}`. No row means on: an Account gets pushes
  only on phones it registered, after the phone's own permission prompt.
  GET also gives `devices` (how many) and `push_available` (whether the
  server has a provider). Off, nothing is pushed; inbox, email and SMS are
  unchanged.
- Not in the web portals: the portals get no push (web push would need a
  service worker and its own keys), so they show no switch.

## 13. Staff dashboard

Code: [dashboard/](../dashboard/). Server-rendered templates with session login
and CSRF on POSTs.

### Permissions

[dashboard/permissions.py](../dashboard/permissions.py) defines the policy. The
permission codenames are declared on `FarmerCodeRequest`, except five that
no group includes, declared on the models they guard:

| Permission | Declared on (migration) | Page |
|---|---|---|
| `businesses.manage_rate_card` | `RateCardBand` (`businesses.0012`) | Rate Card |
| `api.review_payout_number_changes` | `PayoutNumberChange` (`api.0023`) | Payout Numbers |
| `payments.manage_payouts` | `Payout` (`payments.0002`) | Payouts |
| `businesses.manage_orders` | `OrderTerms` (`businesses.0015`) | Marketplace Orders |
| `businesses.lift_unpaid_block` | `OrderTerms` (`businesses.0026`) | Lift the block an Unpaid Order puts on its Buyer (on the Order page; needs `manage_orders` too) |
| `businesses.review_strikes` | `BuyerStrike` (`businesses.0028`) | Strike Reviews; the decision form on a Buyer's page |
| `businesses.moderate_ratings` | `Rating` (`businesses.0033`) | Ratings: comment approval, Rating Reviews, low averages (capstone ticket 39) |
| `farmers.manage_crop_types` | `CropType` (`farmers.0016`) | Crop types |
| `farmers.manage_reference_prices` | `ReferencePrice` (`farmers.0018`) | Reference Prices |
| `farmers.manage_crop_aliases` | `CropAlias` (`farmers.0020`) | Crop names |
| `farmers.register_farmers` | `FarmerCodeRequest` (`farmers.0021`) | Register a Farmer |
| `api.test_sms` | `SmsMessage` (`api.0029`) | SMS tester (only while `SMS_PROVIDER=fake`) |
| `logistics.manage_weight_thresholds` | `WeightThreshold` (`logistics.0017`) | Weight thresholds |
| `farmers.view_marketplace_monitoring` | `MarketplaceListing` (`farmers.0022`; granted to Auditor and Support editor by `farmers.0023`) | Listings, Consolidation |

| Group (migration 0005/0007) | Permissions |
|---|---|
| Reviewer | view_farmer_applications, view_farmer_code_requests, review_farmer_code_requests, manually_verify_farmer, request_farmer_documents |
| Code-mail clerk | view_farmer_code_requests, issue_farmer_codes, request_farmer_documents |
| Auditor | view_dashboard_reports, view_dashboard_audit_logs, request_farmer_documents, view_marketplace_monitoring (0021) |
| Support editor | manage_dashboard_records, request_farmer_documents, view_marketplace_monitoring (0021) |

**Deny by default** (owner's decision, 2026-12-18; ops-safety ticket 02):
`has_dashboard_permission(user, permission)` is true for an active superuser,
and for other active Staff only when `user.has_perm()` gives the permission
(through a group or granted directly). An active Staff account with no group
and no direct permission opens no page: it can sign in, its home
(`dashboard/attention.py` `needs_attention`, `no_permissions` when the menu
has only Needs attention) says "You have no Staff permissions yet" and to ask
an administrator, and every other Staff page answers 403. The menu
(`staff_frame()`), the Needs attention queues (`queues(user)`) and the DRF
permission classes in [farmers/permissions.py](../farmers/permissions.py) all
go through the same function.

`python manage.py list_ungrouped_staff`
([dashboard/management/commands/list_ungrouped_staff.py](../dashboard/management/commands/list_ungrouped_staff.py))
prints active, non-superuser Staff with no group and no direct permission.
Run it before a deploy that changes Staff access.

### The Staff frame (UI refresh ticket 13)

Every Staff page sits in the shared frame (§14 "The shared look") in the
Staff navy.

- **Menu** ([dashboard/frame.py](../dashboard/frame.py) `STAFF_MENU`: each
  page's permission and its `MenuItem`, built with keywords, `href` the URL
  name until `staff_frame()` reverses it):
  - Needs attention;
  - Accounts: Code Requests, Farmers, Buyers, Movers, Strike Reviews,
    Ratings (capstone ticket 39);
  - Orders;
  - Money: Payouts, Payout numbers, Rate Card;
  - Produce: Crop types (capstone ticket 05), Reference Prices (ticket 03);
  - Reports: Reports, Message reports, Audit log.

  It lists only the pages the user's permissions open. On a phone the
  bottom tabs are Needs attention, Code Requests, Orders and Payouts, with
  More for the rest; Sign out is in the top bar.
- **Badges and the home** read the same queues
  ([dashboard/attention.py](../dashboard/attention.py) `queues(user)`). Each
  queue counts what the page it links to lists, and is counted only for
  Staff whose permissions open that page. `QUEUES` builds each `Queue` with
  keywords (its `permission`, `counter`, URL name and `anchor`); `queues()`
  gives counted copies with the path:

  | Queue | Count | Link | Badge on |
  |---|---|---|---|
  | Open problems | Problems reported and not settled (`open_problems()`) | Orders `#problems` | Orders |
  | Flagged Payments | Payments with `needs_attention` | Orders `#flagged-payments` | Orders |
  | Failed Payouts | Payouts Failed or with no Payout number | Payouts `#needs-attention` | Payouts |
  | Waiting Code Requests | Farmer and account requests in Pending review | Code Requests `?status=pending_review` | Code Requests |
  | Payout number changes | Changes waiting for review | Payout numbers | Payout numbers |
  | Strike Reviews | Strike Reviews not yet decided (`open_reviews()`) | Strike Reviews | Strike Reviews |
  | Rating comments | Comments waiting for approval (`waiting_comments()`) | Ratings `#comments` | Ratings |
  | Rating Reviews | Rating Reviews not yet decided | Ratings `#reviews` | Ratings |
  | Low averages | People with an average below 2.5 across 5 or more revealed Ratings; information only | Ratings `#low-averages` | Ratings |

  Needs attention's badge is the sum. Staff land on the home
  (`/dashboard/`, `dashboard_home`) after signing in.
- **A Staff page**:
  1. Its view passes `"frame": staff_frame(request.user, "<menu key>")`.
  2. Its template extends `dashboard/base.html` and fills `title`,
     `page_title`, `header_actions`, `extra_head`, `page` and
     `page_scripts`. Flash messages are printed once by `base.html`, with a
     close button.
- **Base styles** ([dashboard/static/dashboard/staff.css](../dashboard/static/dashboard/staff.css)):
  - Plain HTML gets the shared look, so a page needs no `<style>` of its
    own: tables, inputs, selects, textareas (16 px, 44 px tall), buttons,
    headings, pagination and page-drawn dialogs.
  - A submit button is filled in the accent. Add `class="is-danger"` for a
    destructive one (red outline); `fth-` components work as everywhere.
  - A link in a table cell or a fact (`td`, `th`, `dd`), a `.staff-name`
    and a `.staff-link` (a link on a line of its own) are 44 px targets:
    vertical padding taken back by a negative margin, so rows keep their
    height (ticket 17).
  - Fields side by side go in `div.staff-fields`: their label words, inputs
    and hints line up across the row (CSS subgrid), whatever a field's label
    or hint holds.
  - Below 720 px every table shows each row as a card.
    [dashboard/static/dashboard/staff.js](../dashboard/static/dashboard/staff.js)
    sets each cell's `data-label` to its column heading (a page may set its
    own, or `data-label=""` for none) and wraps tables in a scroller for
    widths in between.
- **Confirm:** a submit button with `data-confirm="Cancel Order #12?"`, and
  optionally `data-confirm-message`, `data-confirm-label` and
  `data-confirm-tone="primary"`, asks in `fthLook.confirm` before its form
  is sent. Never `window.confirm()`. Use it only where it is needed
  (capstone ticket 47):
  - **No dialog** on an edit Staff can undo by editing again: saving or
    adding a crop type, crop name, Reference Price, calendar season or
    weight threshold; renaming, retiring or bringing back a Produce
    Category; removing a crop name.
  - **One dialog** on what can't be undone, or moves money, or blocks
    someone: delete, reject, retire a Reference Price, cancel, Close as
    Unpaid, Payouts, the Rate Card, verify by hand, a new code.
  - **Type the name** to delete an Account (the Farmer page, below): the
    form has a field instead of a dialog, and the server checks it again.
- **Sign-in** (`dashboard/login.html`) is a standalone page on `look.css`
  and `staff.css`.
- Ticket 15 (Accounts and Reports) rewrites those pages' content; their own
  old `<style>` blocks still apply until then. Ticket 14 rewrote the Orders
  and Money pages (below).

### Orders and Money pages (UI refresh ticket 14)

Orders, All Orders, one Order, Payouts, Payout numbers and the Rate Card
share these pieces:

- **Help:** one line under the title (`p.fth-lead.staff-lead`) and under
  each section (`p.staff-section-lead`), the rules in a closed
  `details.fth-how`. An empty section is one line (`p.staff-none`), not an
  empty table.
- **People** ([dashboard/people.py](../dashboard/people.py)):
  `people(request.user, accounts)` gives `{user_id: Person(name, username,
  url, phone)}` in five queries. Templates draw one with
  `{% load staff_look %}{% person people user %}` (`label=` to show a
  Mover's name for its Mover Manager's link). The link is the Account's
  page: `farmers:detail` for a Farmer, `businesses:detail` for a Buyer's
  Business and `movers:detail` for a Mover Manager's Mover (ticket 17).
  Without one (no Business or Mover, or a Staff member who may open only
  Code Requests) it is the latest Code Request, or failing that the Buyers
  or Movers list searched for their last name; none when the viewer's
  permissions don't open it.
- **Formats** ([dashboard/templatetags/staff_look.py](../dashboard/templatetags/staff_look.py)):
  `|peso` ("₱16,000.00"), `|kg` ("20 kg"), `|phone` ("0917 123 4567" from
  "+639171234567", as `fthFormat.phone`; every Staff page shows phone and
  Payout numbers through it and keeps the stored form in `tel:` links),
  `|when` (a `<time>` reading "Dec 18, 2026, 8:43 PM" in Philippine time,
  or "Dec 18, 2026" for a date). `when.js` rewrites each with `fthFormat` ("Today, 8:43 PM"), so the
  relative words still come from the one format helper. These filters (and
  `staff_dates.py`) mirror `fthFormat` on purpose; both sides are tested
  against the same samples, [shared/format_samples.json](../shared/format_samples.json)
  (`shared/test_format.js`, `dashboard/test_format_parity.py`), so drift on
  one side fails a test (code review S8).
- **Actions** sit on the Order's page, each in a card that says what it does
  before its button. The destructive ones (Close as Unpaid, Record Mover
  no-show, Cancel Order) are grouped under "Close or cancel this Order",
  red, and confirmed. The Orders page links each queue row to its Order;
  only **Mark sorted out** stays in its row, and the Orders page's handler
  accepts only that (code review P8).
- **Confirmations:** Retry names the amount and the Payout number it goes
  to; Approve on a Payout number change names the Account and the phone to
  call; each Rate Card change (Edit, Delete, Add) is its own form, sending
  the other bands unchanged, and Edit and Add show what a 10 km Order would
  cost (`rate_card.js`).
- Page styles: [dashboard/static/dashboard/orders_money.css](../dashboard/static/dashboard/orders_money.css).

### Accounts and Reports pages (UI refresh ticket 15)

Code Requests, Farmers, Buyers, Movers, Reports, Message reports and the
Audit log are on the Staff look with no `<style>` of their own; their
page styles are in
[dashboard/static/dashboard/accounts.css](../dashboard/static/dashboard/accounts.css),
loaded in `extra_head`.

- **Lists** share one toolbar ([dashboard/lists.py](../dashboard/lists.py)
  `list_toolbar`, template `_list_toolbar.html`): a search box with one
  Search button, one Sort, status chips (All, Pending, Verified, Rejected;
  `status_filter`), and the other filters folded under Filters. Shared
  pager: `_pagination.html`. Dates read "Today", "Sat, Dec 19" or "Dec 19,
  2026" (template filters `day`, `clock`, `when` in
  [dashboard/templatetags/staff_dates.py](../dashboard/templatetags/staff_dates.py),
  Asia/Manila).
- **Words:** Verified / Pending / Rejected for an Account
  (`lists.verified_label`); Vehicle condition Pending / Healthy /
  Maintenance / Disabled (`lists.VEHICLE_CONDITIONS`); Buyer, not Bulk
  buyer.
- **Deleted Accounts** (soft deletes ticket 02) leave every Staff list and
  count of Farmers, Buyers and Movers alike: `dashboard/services.py`
  `farmer_users()`, `buyer_businesses()` (a Business not removed,
  `date_time_deleted`, whose Buyer's Account is not deleted) and
  `mover_companies()` (the same for a Mover and its Mover Manager) feed the
  three lists, their searches and status chips, and the Reports cards; the
  Vehicles card counts the Vehicles of the Movers listed. A Business or
  Mover with no Account on record stays, as before. Before this, the Buyers
  list and card counted removed Businesses and deleted Accounts, and the
  Movers list and cards counted Movers whose Manager's Account was deleted.
  The Buyer and Mover pages still open for one (no list links there); the
  Code Requests queue keeps a deleted Account's requests (soft deletes
  ticket 01).
- **Farmers** (`/dashboard/farmers/`): name (links to the Farmer page),
  phone, Farm area, Verified, Created (the Account's creation in the audit
  log, else its first Code Request). Farm size is an optional column.
- **Buyers** (`/dashboard/businesses/`): one row per Business with its
  Buyer; Created is the Business's own date, else the audit log, else its
  first Code Request. Each opens the **Buyer page**
  (`/dashboard/businesses/<id>/`, `businesses:detail`,
  [dashboard/account_pages.py](../dashboard/account_pages.py)): Business
  and Buyer facts, the latest Code Request, Strikes and an Unpaid block.
  The Strikes count leaves out removed ones; each Strike shows its Strike
  Review (what the Buyer says, Staff's reply, who decided and when), a
  removed one is marked with who removed it and when, and an open review
  has the decision form for Staff with `businesses.review_strikes`.
- **Movers** (`/dashboard/movers/`): one row per Mover (not per Vehicle)
  with its Mover Manager, Vehicles (plate and condition), Driver count,
  Verified and Created. Filter by Vehicle condition (`condition`), body
  type, refrigeration and capacity: a Mover is listed when one of its
  Vehicles matches. Each opens the **Mover page**
  (`/dashboard/movers/<id>/`, `movers:detail`): Mover and Mover Manager
  facts, Vehicles with a Vehicle condition form each, Drivers, Strikes
  (shown as on the Buyer page, with each Strike Review and the decision form;
  architecture ticket 07). A
  condition change returns to the page it came from (a `next` inside
  `/dashboard/` only) with "Vehicle condition saved."
- **Code Requests** (`/dashboard/verification-requests/`): one queue for
  Farmer, Buyer and Mover Manager requests that opens on **Waiting for
  review**; chips for each status, a type filter and a name or phone search.
  A waiting request is reviewed on its own page (Approve; Reject with a
  reason, confirmed); the list offers only Review, Issue code and Mark
  mailed. The old per-kind lists (`/dashboard/farmer-code-requests/`,
  `/dashboard/account-code-requests/<kind>/`) redirect to the queue and
  still take the POSTs; `?back=detail` returns to the request's page.
  Right after issuing, the code is shown with **Download letter (PDF)**.
  Later, for Staff with `farmers.issue_farmer_codes` only, a working code
  shows as ••••-•••• with **Show code** and **Download letter (PDF)**, on the
  queue and on the request's page (capstone ticket 45, ADR 0011):
  `POST /dashboard/code-requests/<kind>/<id>/show-code/` and `…/letter/`
  ([dashboard/code_views.py](../dashboard/code_views.py)), CSRF-protected,
  `no-store`, each audited (`CODE_REVEALED`, `CODE_LETTER_DOWNLOADED`, target
  `FARMER_CODE_REQUESTS` or `ACCOUNT_CODE_REQUESTS`, never the code). A code
  that no longer works is refused with a message and no audit entry. A code
  issued before this (no copy) says "Issued before codes could be shown
  again; reissue to see it". Without `CODE_ENCRYPTION_KEY` the code is shown
  once and its letter is put in that page as a `data:` link.
- **Farmer page:** Information and Farms tabs; Delete is set apart at the
  bottom in red; documents are asked for and revoked in fold-out forms (no
  page dialogs). The Farms tab scrolls with the page.
- **Delete by typing the name** (capstone ticket 47, the Carbon
  "type to delete" pattern). The Delete box says "To delete Ana Dela Cruz,
  type the username **ana_farms**" (the full name when the Account has no
  username) above a text field `confirm_name`, then a red "Delete Farmer"
  button with no dialog. `dashboard_user_delete` refuses the delete unless
  the typed text matches (case and runs of spaces ignored;
  `dashboard/farmer_views.py` `delete_confirmation()` and
  `typed_matches()`), and shows "Type the username, ana_farms, to delete
  this Account." on the Farmer's page. Buyers and Movers have no Staff
  delete. The delete is a soft delete (soft deletes ticket 01): it sets
  `USERS.deleted_at` and keeps every row; the Staff audit entry (`DELETE`,
  `USERS`, a copy of the Account) is as before. The box says "Marks the
  Account deleted … Nothing is erased". The deleted Farmer leaves the
  Farmers list and count (`farmer_users()` leaves deleted Accounts out),
  their page and the delete route answer 404, no code is issued for their
  Code Requests (`refuses_deleted_accounts` now holds for every kind), and
  their Listings leave both Buyer feeds (`available_listings`,
  `orderable_listings`: `crop__farm__user__deleted_at__isnull`).
- **Account history** (capstone ticket 47, the MoJ Timeline pattern): the
  Farmer, Buyer and Mover pages and both Code Request pages end with the
  Account's audit entries (`AuditLog.user` is the Account), newest first:
  what happened, who did it (Staff username or the Account, linked) and
  when, what it was about (left out when it is the Account itself) and any
  reason. The 50 latest; with more, a link to the Audit log. Only Staff
  with `view_dashboard_audit_logs` see it. It is one line in each
  template, `{% load staff_timeline %}{% account_timeline user %}`
  ([dashboard/timeline.py](../dashboard/timeline.py), the template
  `dashboard/_account_timeline.html`), so no view passes anything for it;
  an Account with none reads "Nothing recorded yet."
- **Audit log** ([dashboard/audit_entries.py](../dashboard/audit_entries.py)
  `describe`): each entry reads When, Who (Staff username, or the Account
  linked to its page), What ("Order cancelled by Staff", "Vehicle
  condition changed") and About, linked to its Order, Account, Vehicle's
  Mover, Code Request, Message report, Rate Card or Payout numbers. Filters
  "What happened" and "About" are lists of the actions and tables.
- **Reports:** Farmers, Buyers and Movers by Verified, Vehicles by
  condition (the Vehicles the Movers list shows: not removed, of a Mover not
  removed; code review P3) and waiting Code Requests; each total and part links to its
  list (`?status_filter=`, `?condition=`). A part of none is left out.
  Below, the 8 latest audit entries in the same words.
- **Message reports:** a table of who reported whom and why; a report's
  page shows the conversation (context `conversation_messages`, so
  `base.html`'s flash `messages` still show). An unsent message still shows
  its text and images there, marked "Unsent by the sender" with when
  (capstone ticket 36).

### Pages

- Lists for Farmers, Buyers and Movers (`/dashboard/movers/`, was
  `/dashboard/logistics/`), with filters for location, crop, size, body
  type, capacity and dates; paged. A Crop's stage is the one the Farmer
  reported ("Not reported" / "No calendar" otherwise). See "Accounts and
  Reports pages" above.
- Farmer page: information and farms tabs, document requests, manual
  verify, delete.
- Code Requests queue: Farmer and account requests together, paged at 50.
- Farmer and account Code Request pages: review, issue or reissue codes,
  mark mailed, view documents.
- Reports, Audit log and Message reports (viewing a report or image is
  audited). Reports counts a Farmer with no `is_verified` flag, and a Vehicle
  with no `current_health_status`, as Pending, so each breakdown adds up to
  its total.
- Flash messages are printed once, by `base.html`; pages must not print them
  again.
- Status edits ([dashboard/workflows.py](../dashboard/workflows.py)):
  `Vehicle.current_health_status` (0–3) only. A Business's status is its
  owner Account's Verified / Pending / Rejected state, shown read-only;
  posting a status for a Business returns 403.
- **Register a Farmer** (`/dashboard/register-farmer/`,
  [dashboard/assisted_registration.py](../dashboard/assisted_registration.py),
  permission `farmers.register_farmers`, capstone ticket 19): V2
  registration's fields (`StaffFarmerRegistrationSerializer`, which drops the
  password and upload tokens and makes the username optional) and five file
  inputs, one per document type, checked like V2 uploads (type, size, first
  bytes; `r2.check_document`, `r2.content_matches`) and stored by the server
  (`r2.put_object`) under `farmers/<user>/<type>/`.
  [farmers/assisted_registration.py](../farmers/assisted_registration.py)
  `register_sms_only_farmer` creates the Account through
  `create_farmer_registration(..., staff_user=…, audit_values=…)` with a
  random password, then the documents and an `SmsSetting(enabled, sms_only)`;
  a failure removes the stored files. The Code Request then follows the usual
  review and mailing.
- **SMS tester** (`/dashboard/sms-tester/`,
  [dashboard/sms_tester.py](../dashboard/sms_tester.py), permission
  `api.test_sms` in no group, menu group Accounts, capstone ticket 29): only
  while the fake provider is on (DEBUG on or off); otherwise the page, its
  JSON endpoints and its menu item are gone (404 before the sign-in check).
  `text_as()` builds the fake provider's inbound body (`tester-<uuid>` as the
  message id), parses it with `provider.parse_inbound` and hands it to
  `shared.sms_inbound.receive`, exactly as the webhook does (same per-phone
  limit, sender lookup, confirmation and audit). `latest_texts()` lists
  `SMS_MESSAGES` newest first (optionally one phone, any spelling), each
  with the fake provider's full text when kept. JSON:
  `POST /dashboard/sms-tester/send/` and `GET /dashboard/sms-tester/texts/`
  (session and CSRF, as every dashboard POST). Audited `SMS_TESTER_TEXTED`
  (target the Text received in `SMS_MESSAGES`, `{"phone"}`) and
  `SMS_TESTER_READ` (no target, `{"phone", "texts"}`); never a text or code.
  Anyone with the permission can act as any Farmer by text, so it is for test
  servers only (README, ADMIN_GUIDE).
- **Crop names** (`/dashboard/crop-names/`, [dashboard/crop_names.py](../dashboard/crop_names.py),
  permission `farmers.manage_crop_aliases`, capstone ticket 17): the other
  names Farmers may text in `LIST` for each crop type. Add stores the name
  lower case and refuses an empty or over-long name, one already used and a
  crop type's own name; remove is one button per name. Audited as
  `CROP_ALIAS_ADDED` / `CROP_ALIAS_REMOVED` (target `CROP_ALIASES`).
- **Rate Card** (`/dashboard/rate-card/`, [dashboard/rate_card.py](../dashboard/rate_card.py),
  permission `businesses.manage_rate_card`): each band with its weight range
  and what a 10 km Order costs (`EXAMPLE_KM`), and when the card last
  changed. Edit (`?edit=<band>`), delete and add are separate confirmed
  forms; each posts the whole card, so the server saves it in one form as
  before. It rejects negative fees, non-numbers, duplicate weights, weights of
  1,000,000 kg or more and an empty card, and can swap two bands' weights in
  one save. Each change is audited as `RATE_CARD_BAND_UPDATED`, `_CREATED` or
  `_DELETED` with old and new values. Changes apply to new quotes and to
  Orders not yet accepted.
- **Weight thresholds** (`/dashboard/weight-thresholds/`,
  [dashboard/weight_thresholds.py](../dashboard/weight_thresholds.py),
  capstone ticket 11, `logistics.manage_weight_thresholds` (no group has
  it), menu group Orders): the default ("Every other province") and each
  province's threshold, with who changed it last. Edit (`?edit=<id>`),
  Remove (a province only, confirmed, red) and "Set a province's
  threshold" (a Region III province from `PROVINCES`; one already set is
  replaced). Refuses non-numbers, 0 or less and 1,000,000 kg or more.
  Audited as `WEIGHT_THRESHOLD_CREATED`, `_UPDATED` and `_DELETED` (target
  table `WEIGHT_THRESHOLDS`); each save announces any new Ready Loads.
- **Consolidation** (`/dashboard/consolidation/`) and **Listings**
  (`/dashboard/listings/`), [dashboard/monitoring.py](../dashboard/monitoring.py),
  capstone ticket 14, `farmers.view_marketplace_monitoring` (Auditor and
  Support editor), menu groups Orders and Produce; read-only (`require_safe`,
  POST is 405, nothing audited). Consolidation lists `current_groups()` with
  `load_status()` against `weight_thresholds()`, whether a Farmer is open to
  a shared pickup and each Delivery (linked to the Order page), then
  `chosen_groups()`: active Deliveries sharing a `chosen_group` whose Orders
  are Accepted, Picked up or Arrived, with the Mover and `chosen_at`.
  Listings (`filtered_listings`: active/not, crop type, province of the Farm
  or the pickup address, search by number, title, crop, Farm or Farmer; 50 a
  page) shows Farm and Farmer, crop, stock, price per kg, Freshness
  (`farmers.freshness.freshness`, "Fresh · good until Thu, Dec 24 (3 days
  left)", ticket 23), Preorder room (`preorder_room` for a
  Preorder Listing) and active or not; a Listing its Farmer deleted
  (mobile-app asks ticket 01) stays on the page as **Deleted** and counts
  as not active in the filter.
- **Crop types** (`/dashboard/crop-types/`,
  [dashboard/crop_types.py](../dashboard/crop_types.py), capstone ticket 05,
  `farmers.manage_crop_types`, menu group Produce): every crop type with its
  Produce Category and shelf life in days (1–365, blank: no Freshness; ticket 01); a notice names those with no category (with the old text the
  migration could not map) and links to their edit form. Edit
  (`?edit=<id>`) and add are separate confirmed forms; a blank name, a name
  another crop type has (case ignored) or a category that is unknown or
  retired is refused (a crop type already in a retired category keeps it).
  Audited as `CROP_TYPE_CREATED` / `CROP_TYPE_UPDATED` with old and new
  values. No delete: Crops keep their type. A **Produce Categories** card
  (ticket 25; POSTs carry `category_action`: `add`, `rename`, `retire`,
  `restore`, `delete`) lists each category with its key, crop-type count and
  whether it takes new Listings. Add makes the key with `slugify` (at most
  40 characters; refused when empty or taken); a name is unique, case
  ignored; delete is offered and allowed only while no crop type uses it
  (the foreign key is `PROTECT` too). Audited as `PRODUCE_CATEGORY_ADDED`,
  `_RENAMED`, `_RETIRED`, `_RESTORED`, `_DELETED` on `PRODUCE_CATEGORIES`
  with `{slug, name, retired}` before and after. Each shelf life shows the
  suggested shelf life (ticket 24, `_shelf_life_suggestion.html`, a
  `<details>` with each figure and its linked source), as does the edit
  form; the field itself is never filled in. Only approved crop types are
  listed and edited (an edit POST for a Proposed one says it no longer
  exists). A **Proposed by Farmers** card (ticket 43, `waiting_proposals()`)
  lists the `waiting` ones, oldest first, with the proposer
  (`people.display_name`), category and Crop count (not deleted);
  `?decide=<id>` opens Approve (the shared crop type fields and the
  suggested shelf life), Match (a select of approved crop types) and Reject
  (a reason), each a confirmed POST with `proposal_action`
  `approve` / `match` / `reject`, handled by `decide_proposal()` with the
  rules in `farmers/crop_type_proposals.py`. Same permission.
- **Regional crop calendar** (`/dashboard/crop-types/<id>/calendar/`,
  [dashboard/regional_calendar.py](../dashboard/regional_calendar.py),
  capstone ticket 08, `farmers.manage_crop_types`, opened from each row of
  Crop types): the crop type's seasons with their sentences, Edit
  (`?edit=<id>`), Delete (confirmed, red) and Add. It refuses a missing area
  or source, missing or out-of-range harvest months, and a planting or
  availability range with only one end. Audited as
  `REGIONAL_SEASON_CREATED`, `_UPDATED` and `_DELETED` (target table
  `REGIONAL_CROP_SEASONS`, old and new values).
- **Reference Prices** (`/dashboard/reference-prices/`,
  [dashboard/reference_prices.py](../dashboard/reference_prices.py), capstone
  ticket 03, `farmers.manage_reference_prices`, menu group Produce): the
  price in use per crop type (low–high per kg, market or area, date
  observed with an Old badge, source), Edit (`?edit=<id>`), Retire
  (confirmed, red) and Add; History lists replaced and retired prices (50
  latest). Nothing is deleted. It refuses a missing crop type, market or
  source, non-numbers, negative prices, a high below the low and a date in
  the future. Audited as `REFERENCE_PRICE_CREATED`, `_UPDATED` and
  `_RETIRED` (target table `REFERENCE_PRICES`).
- **Payout numbers** (`/dashboard/payout-numbers/`,
  [dashboard/payout_numbers.py](../dashboard/payout_numbers.py)): pending
  Payout number changes, each with the phone on the Account to call first,
  and the last 50 decisions. Approve (confirmed), or reject with a reason;
  audited as `PAYOUT_NUMBER_APPROVED` / `PAYOUT_NUMBER_REJECTED` and
  the Account is notified.
- **Strike Reviews** (`/dashboard/strike-reviews/`,
  [dashboard/strike_reviews.py](../dashboard/strike_reviews.py), UI refresh
  ticket 20, `businesses.review_strikes`): open Strike Reviews oldest first,
  Buyers' and (since architecture ticket 07) Movers', each with the Buyer's
  Business or the Mover (linked to its page), whose it is, the Strike, its
  Order, Staff's note and what they say, and the last 30 decisions.
  One form (`_strike_review_decision.html`) with a reply and two confirmed
  buttons: **Remove the Strike** or **Keep the Strike** (reply needed). The
  same form shows under an open review on the Buyer's or Mover's page (§13 Accounts)
  for Staff with the permission, and comes back there (`next`, only a
  `/dashboard/` path).
- **Payouts** (`/dashboard/payouts/`, [dashboard/payouts.py](../dashboard/payouts.py)):
  failed Payouts (with **Retry**, audited `PAYOUT_RETRIED`, which goes to
  the recipient's current Payout number) and Payouts with no number, Payouts
  being sent, the 50 latest paid out. A notice counts the Payments to sort
  out and links to them on Orders.
- **Orders** (`/dashboard/marketplace-orders/`,
  [dashboard/marketplace_orders.py](../dashboard/marketplace_orders.py)):
  reported problems with the kind, the Buyer's note and arrival photo
  (settled on the Order: what the Buyer owes and what the Farmer's Payout
  bears, ticket 44); **Overdue Payments** (Orders unpaid 24 hours after the
  Payment request, with what the Buyer owes; closed as Unpaid on the Order,
  ticket 43); **Payments to sort out** (flagged `needs_attention`; **Mark
  sorted out** with a note, audited `PAYMENT_SORTED_BY_STAFF`); Open
  Deliveries no Mover has chosen for 48 hours; Mover Strikes (per-Mover
  count, the 50 latest); Buyer Strikes (per-Buyer count of the Strikes that
  count, with their Business and whether an Unpaid Order still blocks
  them; the 50 latest, a removed one marked "Removed after review").
  Staff cancel an Order (who asked, reason, whether the Buyer gets a
  Strike; moves no money) or record a Mover no-show only on the Order's
  page; the page has no form to type an Order number. Its handler takes
  only **Mark sorted out** (`LIST_ACTIONS`); any other action posted to it
  is refused with "Open the Order to do that" (code review P8).
- **All Orders** (`/dashboard/marketplace-orders/all/`) and **one
  Order** (`/dashboard/marketplace-orders/<id>/`,
  [dashboard/marketplace_order_views.py](../dashboard/marketplace_order_views.py)):
  every v3 Order with search (Order #; the Buyer's or Farmer's username,
  first or last name; the Buyer's Business; the name of a Mover that chose
  it; code review P4) and filters
  (status or status group, who carries it, problem reported), 50 a page. The
  Order page shows the terms, history (with who, by name and linked through
  `people`, as is who chose the Delivery and who recorded a Buyer Strike), the Mover that chose it, Mover and Buyer Strikes,
  Payments (a flagged one with **Mark sorted out**), Payouts and the arrival
  photo, and offers only the Staff actions open for its status (settle a
  Problem, close as Unpaid, lift an Unpaid Order's block on its Buyer,
  no-show, cancel) through the Marketplace Orders handler,
  `handle_post(request, page_order_id=...)`: it acts only on the URL's
  Order, refusing a hidden `order_id` (or a Payment to sort out) of another
  Order (code review P8). Same permission;
  lifting the block also needs `businesses.lift_unpaid_block`.
- Delete user: **hard-deletes** the `USERS` row after writing an audit snapshot.

## 14. Web portals

These are browser test clients built on the same JSON API the mobile app uses.

| Portal | Pages | Notes |
|---|---|---|
| Farmer (`/users/frontend_access/farmers/`) | `""` (V2 registration, four steps; see "Sign-in and registration" below), `login/` (sign in; an unverified Farmer is taken to the Verification Code form under "Trouble signing in?"), `dashboard/` (on the shared frame, see "The Farmer portal" below: **Home** with proposals to accept, Orders to hand over and the Farmer's Payouts; **Farms** (see "The Farms page" below): Crop cards with the Crop's stock and a **For sale** part whose Listings show price per kg, Listed/Hidden and who delivers, each edited in place (`PATCH listings/<id>/`, sending only changed fields so unchanged stock is never entered again; checked first by `listing_sale.js`), with rarely used actions under "More"; **Orders** (v3) in look D, with Accept (Pickup Date; a Preorder's is limited to the harvest window; the Farmer is told the Buyer pays once they have the produce, wording in `order_wording.js`), Decline (reason), Picked up, Arrived (take photo), Buyer collected, arrival photo and messaging; `#orders/<order_id>` opens that Order; messages; profile with the phone number and the Payout number panel), `address-check/` (POST), `map/…` (public tiles, glyphs, assets, lookup) | [farmers/static/farmers/](../farmers/static/farmers/); Home and Orders are in `orders_web.js`, the menu in [farmers/frame.py](../farmers/frame.py). Tokens are stored under `fth_access` and `fth_refresh`. |
| Buyer (`/users/frontend_access/businesses/`) | `""` (V2 registration, four steps), `login/` (sign in; verify, request code and reapply under "Trouble signing in?"), `dashboard/` (**Home**, the default view: "To pay" and "Waiting on you", each row linking to `#orders/<order_id>`, plus any Unpaid block; **Marketplace** from `v3/listings/`: cards with crop, price per kg, Farm and its town (`farm_area`), a photo or placeholder and one Preorder badge, with the browse filters (capstone ticket 06: a `market-filters` form whose named fields go to `v3/listings/` as query parameters; search, Crop, In stock or Preorder and Sort always shown, a list or date applying at once; Category, Province, Town or city, Farm, At least kg, Price per kg up to, Harvest from and to and Fresh only, labelled an estimate, behind "Filters" with a count, Apply and Clear all; the province and town lists are rendered from the Region III catalogue by `region3_places()`, and the Category list is filled from `v3/produce-categories/` (ticket 25); a refused filter shows its label and the API's words under the form; search and Farm still narrow the cards in the browser; the Crop list keeps every crop type seen in the page), and a Propose dialog: quantity, Agreed Price, delivery or Buyer Pickup, and a live quote drawn as a receipt (Produce, Delivery Fee, Total, the map credit small), whose "Add to selection" puts the item in **Your selection** (capstone ticket 07: a card above the Listings with each item's own quote, Remove, the total, and Propose all through `v3/orders/batch/`; per-item errors show on their rows; kept in the page only); **Orders** (v3) in look D (see "Orders in look D" below), with Pay with GCash, Withdraw, Arrival photo, Report a problem, the unchosen-Delivery choice and messaging, plus earlier v1/v2 reservations; `#orders/<order_id>` opens the Orders view with that Order open; Message Farmer and Message Mover start a conversation naming the Order; messages; notifications (a bell in the phone top bar; a `strike.reviewed` one opens Profile); profile with details, Strikes and any Unpaid block from `strikes/`: each Strike with its Order, Staff's note, "What to do now" and its Strike Review ("Review asked on …", "Removed after review", "Kept: <reply>", or "This was a mistake? Ask for a review" with a reason, ticket 20)) | [businesses/static/businesses/](../businesses/static/businesses/). The page sits in the shared frame (menu in [businesses/frame.py](../businesses/frame.py): Home, Marketplace, Orders, Messages, with Notifications and Profile under More on a phone; see "The shared look" below) and its own styles are in `buyer_look.css`; Withdraw and Cancel reservation ask in the shared confirm dialog. Tokens are stored under `fth_buyer_access` and `fth_buyer_refresh`. A proposal's idempotency key (`ordersV3.idempotencyKey()`: `crypto.randomUUID` where the browser offers it, otherwise a v4 UUID from `crypto.getRandomValues`, since plain `http://` pages on another address have no `randomUUID`) is kept in `sessionStorage` until the outcome is known (Retry pending proposal); for a selection the whole `{items: […]}` body with its keys is kept, and Retry resends it to `v3/orders/batch/`. The web portal no longer places v1/v2 reservations; those endpoints stay for the mobile apps. The gateway returns Buyers here with `?payment=…&order=…`, which shows a message and opens that Order (`#orders/<order_id>`). |
| Mover (`/users/frontend_access/movers/`; the old `…/logistics/…` paths redirect here with 301) | `""` (V2 registration, four steps, with the Mover, first Vehicle and 7 documents), `login/` (sign in; verify, request code and reapply under "Trouble signing in?"), `dashboard/` (**Home**, the default view: today's pickups, what is on the road, the next pickups and the number of Open Deliveries, each linking to its Delivery; **Open** (Open Deliveries) and **Mine** (the Mover's own Deliveries) in look D, see "The Mover's pages" below; **Older Deliveries** (v1/v2) with trip planning, shown only when the Mover has some; **Trips** as run sheets (start/complete for v1 Trips only); **Vehicles** and **Drivers** with add forms, Remove and busy marks (phone numbers tap-to-call); messages; notifications (a `strike.*` one opens Profile); profile with Payouts (a failed one explained), the Payout number panel and Strikes, each with its Order, Staff's note, "What to do now" and its Strike Review, as on the Buyer's Profile (architecture ticket 07); see "Trips, Vehicles, Drivers and Profile" below) | [movers/static/movers/](../movers/static/movers/), pages in [movers/web_views.py](../movers/web_views.py) (they embed the body-type list). The page sits in the shared frame (menu in [movers/frame.py](../movers/frame.py)) and its own styles are in `mover_look.css`; every question is asked in the shared confirm dialog. Open Deliveries, Mine and v3 Trips show the road distance with "© OpenStreetMap contributors" (`roadDistance()` from the shared `orders_v3.js`, which the dashboard loads). Reuses the buyer `portal.js` and `login.js`, configured by `data-api` (`/api/movers`)/`data-storage`/`data-home` on `<body>`. Tokens are stored under `fth_movers_access` and `fth_movers_refresh` (was `fth_logistics_*`, so signed-in users had to sign in again once). |

Portal pages do no server-side authentication. The protected data comes from
the JWT-protected API.

The Order wording for every portal lives in
[shared/static/shared/orders_v3.js](../shared/static/shared/orders_v3.js)
(`window.ordersV3`): status labels, a "what happens next" sentence, and the
view-model. Which actions an Order allows is the server's to say
(architecture ticket 01): each Order arrives with its `actions` and the
portals draw only those (they lost `buyerActions`, `farmerActions`,
`moverActions`, `owes`, `canReport`, `collectBy` and the Mover page's
`lateToGiveBack`). The JS tests (`shared/test_orders_v3.js`,
`shared/test_order_view.js` and the portal tests) take those actions from
the server's own output: `businesses/test_order_fixtures.py` drives the real
flows to every Order state with fixed times, renders the Buyer's, Farmer's
and Mover's projections, and fails unless
`shared/test_data/orders_v3.json` is exactly that (rewrite it with
`FTH_WRITE_ORDER_FIXTURES=1`); `shared/test_data/fixtures.js` loads it.
Screens read them through the Order
view-model, `ordersV3.view()` (see "Orders in look D" below). The Buyer and
Farmer pages draw Orders in look D; ticket 17 removed the older Order card
(`ordersV3.card`) and its `orders_v3.css`. `orders_v3.js` formats
dates and money with the shared format helper, so a page that loads it loads
`format.js` first (the frame does).

The Buyer and Mover dashboard scripts are tested in Node too
(`businesses/test_buyer_dashboard.js`, `movers/test_dashboard.js`): they run
in [shared/fake_page.js](../shared/fake_page.js), a small stand-in for a
browser page whose `location.hash` fires `hashchange` later, as a browser
does. The Buyer dashboard shows results and errors next to what the Buyer
did (code review P1): an Order's beside its buttons (`list.notice`), kept
for the Orders page when the page switches there itself (after Propose, back
from GCash); a pending proposal's beside Retry; a Marketplace card's in the
card (`fthOrdersList.noticeBox`). Its page banner is only for a view that
fails to load.

### The shared look (UI refresh ticket 05)

One design system for all four portals, with no build step: plain Django
templates, hand-written JS and CSS. Its pieces live in the `shared` app.
Portal tickets use them and never change them; a change to a shared piece
goes back to the foundation owner.

| Piece | File | Interface |
|---|---|---|
| Tokens and components | [shared/static/shared/look.css](../shared/static/shared/look.css) | `<body class="fth" data-portal="farmer\|buyer\|mover\|staff">` picks the accent. Classes are all `fth-…` (below). |
| Page frame | [shared/look.py](../shared/look.py), [shared/templates/shared/frame.html](../shared/templates/shared/frame.html) | A portal's `Frame` in the context as `frame`; pages `{% extends "shared/frame.html" %}`. |
| Icons | [shared/static/shared/icons/](../shared/static/shared/icons/) (Lucide, ISC, `LICENSE.txt`), [shared/templatetags/look.py](../shared/templatetags/look.py) | `{% load look %}{% icon "name" %}`; in JS `fthLook.icon("name")`. |
| Confirm dialog | [shared/static/shared/look.js](../shared/static/shared/look.js) | `await fthLook.confirm({...})` gives `true` or `false`. |
| Format helper | [shared/static/shared/format.js](../shared/static/shared/format.js) | `fthFormat.date / time / dateTime / money / weight / number / distance / today / longDate / place / phone`. |
| Messages, Notifications, Payout number | `shared/templates/shared/{messages,notifications,payout_number}.html` with their `.js` and `.css` | `{% include %}` with the role's API; see "Messages, Notifications and Payout number" below. |
| Development-only material | [shared/templatetags/dev.py](../shared/templatetags/dev.py) | `{% load dev %}{% dev_mode as dev %}{% if dev %}…{% endif %}`: true only with DEBUG on. |

**Moving a portal onto the frame.**

1. Describe the menu once, in the portal's app. The Buyer's is
   [businesses/frame.py](../businesses/frame.py):
   ```python
   from shared.look import Frame, MenuItem

   MOVER_FRAME = Frame(
       "mover",
       "Mover",
       [
           MenuItem("open", "Open", "inbox"),
           MenuItem("messages", "Messages", "message-circle", badge="data-unread"),
           MenuItem("vehicles", "Vehicles", "car", phone_tab=False),
           ...,
       ],
   )
   ```
   - `MenuItem(key, label, icon, href="", badge="", phone_tab=True,
     group="", count=None)`.
   - `key` names the view. `href` defaults to `#<key>` for hash portals;
     give a real URL for server-rendered pages (Staff).
   - `icon` must be a file in `shared/static/shared/icons/`. `Frame` raises
     `ValueError` on an unknown icon or portal, so a typo fails at import.
   - `badge` is the attribute a script fills with a count. The frame draws
     `<span class="fth-count" data-unread>`. `messages.js` and
     `notifications.js` write a bare number into a `.fth-count` and "(n)"
     elsewhere. An empty count is hidden.
   - A server-rendered portal may also give:
     - `group`: a heading drawn above the first item of each group, in the
       sidebar and in More. Keep a group's items next to each other.
     - `count`: a count the server already knows, drawn in the badge; 0
       leaves the badge empty, so hidden. Staff uses both.
   - On a phone, a menu of five items or fewer is all bottom tabs. A longer
     menu shows the items with `phone_tab=True` (at most four, or `Frame`
     raises) plus "More", which opens the rest.
   - The phone layout (below 900 px; capstone ticket 49) in `look.css`:
     the More panel is never taller than the screen above the tab bar
     (`100dvh`, with a `100vh` fallback, less the tab bar, safe areas and an
     8 px gap) and scrolls by itself without moving the page behind
     (`overscroll-behavior: contain`), so a long menu (Staff: 18 items)
     reaches its first and last items. `<html>` gets scroll padding
     (72 px top, 80 px plus the safe area bottom) so a field or link
     reached with Tab is never hidden under the sticky top bar or the tab
     bar (WCAG 2.4.11). A tab label has the tab's full width and
     hyphenates before it breaks mid-word. Dialogs are at most
     `100dvh - 32px` tall and scroll inside. A floating menu placed by
     script keeps between the two bars (the Staff Columns menu,
     `dashboard/static/dashboard/columns.js`). The browser flows check
     these at 360×640 and 740×360 with touch (`tools/demo/flows.py`,
     flows 9–12).
2. Pass it to the page:
   `TemplateView.as_view(template_name=…, extra_context={"frame": MOVER_FRAME})`.
   For a server-rendered page, pass `MOVER_FRAME.at("vehicles")` to mark the
   current item. The frame then also marks More as current when that item
   is under it.
3. The template extends `shared/frame.html` and fills these blocks:
   - `title`;
   - `head` (extra stylesheets, loaded after `look.css`);
   - `body_class` (with a leading space) and `body_attrs`;
   - `main_class`;
   - `content`;
   - `sidebar_foot` (Sign out on a computer);
   - `topbar_actions` (by default a bell with the unread count,
     `a.fth-bell`, when the menu's `notifications` item sits under More:
     `Frame.bell`; Buyer, Farmer and Mover get it this way, ticket 18);
   - `dialogs`;
   - `scripts`.

   The frame already loads `look.css`, the icon sprite, `format.js` and
   `look.js` (in that order, before `scripts`).
   On a computer the frame also paints the sidebar's column (white, with
   its border), so a page taller than the screen shows no gap under the
   one-screen-tall sticky sidebar, even in a full-page screenshot.
4. A hash portal calls `fthLook.select(view)` when its view changes. That
   sets `aria-current="page"` on the item in the sidebar, the tabs and More,
   and closes More.

**Accent and status colours.** Each `.fth[data-portal=…]` block sets only
the accent family (`--fth-accent`, `-hover`, `-soft`, `-line`) and the page
tint `--fth-page`:

| Portal | Accent |
|---|---|
| Farmer | `#287c39` |
| Buyer | `#a84300` |
| Mover | `#1d5fa8` |
| Staff | `#1f3a68` |

The status colours are shared and never set per portal:

- `--fth-red`: destructive, or brings a Strike;
- `--fth-amber`: waiting on someone;
- `--fth-green`: done;
- `--fth-grey`: ended.

**Colour by viewer** (ticket 18, owner's decision of 2026-12-18). A tone
says what the state means *to the reader*, so the same Order Status can
take different tones in different portals:

| Status | Buyer | Farmer | Mover | Staff |
|---|---|---|---|---|
| Arrived | amber (waiting for payment; `tone-you` while Pay is their move) | amber | green (their job is done) | amber |
| Closed as Unpaid | red (it blocks them) | grey | grey | red |

The Order view-model (`ordersV3.view(order, role)`, so also Notifications
and the Mover's Trip stops) applies it for the three portals;
`dashboard/marketplace_order_views.py` `STATUS_TONES` for Staff.
`shared/test_order_view.js` and `dashboard/test_orders_and_money_pages.py`
pin both.

**The Farmer's `tone-you`.** Farmer green is close to "done" green, so in
the Farmer portal a `tone-you` badge is drawn darker and outlined on white;
a filled light green badge always means done.

`shared/test_look.js` checks both rules. Other tokens: `--fth-ink`,
`--fth-muted`, `--fth-line`, `--fth-surface`, `--fth-space-1…6` (4–32 px),
`--fth-radius`, `--fth-text` (16 px), `--fth-tap` (44 px).

**Components** (all classes in `look.css`):

- **Buttons:** `fth-btn`, with one of:
  - `is-primary`: the single main action, filled in the accent;
  - `is-danger`: red outline, for Withdraw, Report a problem, Delete;
  - `is-danger-solid`: a destructive dialog's confirm button;
  - `is-quiet`: a text button;
  - `is-block`: full width.

  Put a row of buttons in `fth-actions`. Every button is at least 44 px tall.
- **Badges:** `fth-badge` with a tone:
  - `tone-you`: your move, in the accent;
  - `tone-wait`: amber;
  - `tone-done`: green;
  - `tone-danger`: red;
  - `tone-ended`: grey.

  `fth-count` is a small number pill.
- **Cards:** `fth-card`, with an optional `fth-card-head` (an `h2` and
  actions).
- **Empty state:** `fth-empty`, holding an icon, an `h2`/`h3`, a `p` and an
  optional button.
- **Page head:** `fth-page-head`, with an `h1` and at most one
  `p.fth-lead`.
- **"How this works":** `<details class="fth-how"><summary>How this
  works</summary><p>…</p></details>`, closed by default. Staff's "Recent …
  Strikes" lists fold away the same way (`fth-how staff-more`).
- **Profile values and Sign out** (ticket 18, the same in every portal): an
  empty value reads "Not set" in `dd.is-empty` (muted); Staff pages say
  "Not set" too. Sign out at the end of a phone's Profile is
  `fth-btn is-block fth-signout-page`, hidden on a computer, where the
  sidebar has it. Strikes are a card with a count badge ("No Strikes" in
  green, "2 Strikes" in red) and one red-edged item per Strike (Buyer and
  Mover; Farmers have no Strikes).
- **Form fields:** `label.fth-field` around an input, select or textarea,
  with `.fth-hint` and `.fth-error`. Typed text is 16 px and fields are
  44 px tall. Field borders are `--fth-grey-line` (`#7d8696`, capstone
  ticket 47): at least 3:1 against white and every page tint, as WCAG
  1.4.11 asks (`shared/test_look.js` checks it). An example goes in the
  hint ("For example 0917 123 4567."), never in a placeholder, which
  disappears as one types.
- **Number fields** (capstone ticket 47; no `type="number"` anywhere but
  the developer simulator and Region III picker): `type="text" data-number`
  with `inputmode="decimal"` or `"numeric"`, `autocomplete="off"`, and the
  old rules as `data-min`, `data-max` and `data-places` (decimal places:
  `"2"` for money, `"0"` for a whole number, none for any; not
  `data-step`, which marks registration steps). `look.js` sets the
  browser's validity message as one types, from
  `fthLook.numberProblem(text, {min, max, places})`: "Enter a number, like
  12 or 12.5.", "Enter the number without commas, like 1200.", "Enter a
  whole number, like 3.", "Enter 0.01 or more." and so on. The server
  checks every number again. `shared/test_number_fields.js`.
- **Contact Farm to Home** (capstone ticket 47, WCAG 3.2.6 Consistent
  Help): `{% contact_help %}` (`shared/templatetags/look.py`, the contact
  settings via `account_page_context()`) draws `shared/_contact.html`. The
  frame ends every portal page's `<main>` with it in block `help`, which
  `dashboard/base.html` empties for Staff; registration pages end with it
  too, and sign-in keeps it under "Trouble signing in?". Its `.fth-contact`
  styles are in `look.css`.
- **Dialogs:** `dialog.fth-dialog`, with `fth-dialog-title`,
  `fth-dialog-body` and `fth-dialog-actions`.

**Confirm dialog.** Never use `window.confirm()`. Write:

```js
const yes = await fthLook.confirm({title: `Withdraw Order #12 (Tomato)?`,
    message: "This ends the Order … records a Strike against you.",
    confirmLabel: "Withdraw", cancelLabel: "Keep the Order", tone: "danger"});
```

- Name the Order in `title` and the consequence (any Strike) in `message`.
- `tone: "danger"` (the default) gives a red confirm button and starts
  focus on Cancel. `"primary"` uses the accent and starts on the confirm
  button.
- Escape, Cancel or a click outside resolves `false`, and focus returns to
  the opener.
- It is a modal `<dialog>`: `role="alertdialog"` when danger, labelled by
  its title and described by its message.
- In Node tests, `shared/fake_page.js` stubs `window.fthLook`. Pass
  `loadPage({look: {confirm: async (options) => …}})` to record or answer
  it (see `businesses/test_buyer_dashboard.js`).

**Icons.** The frame inlines every stored icon once as `<symbol
id="fth-i-NAME">` (`{% icon_sprite %}`, for pages that don't use the
frame). Then use one of:

- `{% icon "bell" %}`: hidden from screen readers;
- `{% icon "check" label="Paid" %}`: read out;
- `fthLook.icon("bell", {label, className})`, which returns an `<svg>`.

An unknown name raises at render. To add an icon:

1. Copy its SVG from the `lucide-static` npm package into
   `shared/static/shared/icons/`, keeping the name.
2. Note it in the CHANGELOG.

Nothing is loaded from another site; `shared/test_look.py` checks the
Buyer page.

**Format helper** (`window.fthFormat`, loaded by the frame; tested in
`shared/test_format.js`). It is the only place display formats live, and it
shows times in Philippine time (Asia/Manila) whatever the device's zone.

| Call | Gives |
|---|---|
| `date(value, now?)` | "Today", "Tomorrow", "Yesterday"; "Sat, Dec 19" within a week either way; otherwise "Dec 19, 2026". Takes "YYYY-MM-DD" (a calendar day) or an ISO date-time. |
| `time(value)` | "2:30 PM" |
| `dateTime(value, now?)` | "Today, 2:30 PM" or "Dec 1, 2026, 9:00 AM" |
| `money(value)` | "₱16,000.00" ("-₱50.00" when negative) |
| `weight(value)` | "20 kg", "20.5 kg", "1,200 kg": decimals only for fractions, at most two |
| `number(value)` | "12,000", "2.5", "0.33": thousands separators, at most two decimals (a Farm's size) |
| `distance(value)` | "12.5 km", "1,234.57 km" (a road distance) |
| `duration(minutes)` | "45 min", "1 h", "2 h 15 min" (a road travel time) |
| `today(now?)` | today's calendar day in the Philippines, "2026-12-18" (date inputs' defaults and limits, "is the Pickup Date today?") |
| `longDate(value?)` | "Friday, December 18" (a heading's date; now by default) |
| `place(address, {short}?)` | the parts of an address or area that are set: "12 Rizal St, San Jose, Arayat, Pampanga"; `short`: "Arayat, Pampanga", or the barangay when neither is set |
| `phone(value)` | "0917 123 4567" from a stored "+639171234567"; any other number as given |

Empty values (`null`, `undefined`, `""`) give `""`.

### Orders in look D (UI refresh ticket 06)

The Orders page of the Buyer, Farmer and Mover portals, as chosen in the
prototype verdict (`.scratch/ui-refresh/decisions.md`). Two shared pieces,
used by the Buyer page today; tickets 09 (Farmer) and 11 (Mover) reuse them.

| Piece | File | Interface |
|---|---|---|
| Order view-model | [shared/static/shared/orders_v3.js](../shared/static/shared/orders_v3.js) | `ordersV3.view(order, role, now?)`, role `"buyer"`, `"farmer"` or `"mover"`; tested in `shared/test_order_view.js` |
| Orders list | [shared/static/shared/orders_list.js](../shared/static/shared/orders_list.js), `orders_list.css` | `fthOrdersList.create(box, options)`; its pure parts are tested in `shared/test_orders_list.js` |

**The view-model.** `view()` gives everything a screen draws for one Order,
from the viewer's side:

| Field | What it is |
|---|---|
| `bucket` | `"you"` (an available action of kind primary, `collect` included: code review P9), `"waiting"`, or `"past"` (Completed or ended). Buyer Home's "Waiting on you" and the "Needs you" filter both read it. |
| `stage` | The stage-menu key: `proposed`, `accepted`, `picked_up`, `arrived`, `completed` or `ended` |
| `headline` | A few words: "Ready to pay", "Coming tomorrow", "Accept or decline", "Payment overdue", "Closed as Unpaid" |
| `tone` | `you`, `wait`, `done`, `danger` or `ended`: the `tone-…` class from `look.css` |
| `icon` | The icon for the headline card |
| `tracker` | Steps `{key, label, icon, state, day}`: Ordered → Accepted → On the way → Arrived → Paid, or Ordered → Accepted → Collected → Paid for a Buyer Pickup. `state` is `done`, `now`, `todo`, or `off` for a step an ended Order never reached; `day` is the day it happened ("Today", "Mon, Dec 14") |
| `next` | One sentence on what happens next (`ordersV3.nextStep`) |
| `notes` | A reported problem and how Staff settled it |
| `actions` | `[{key, kind, icon, available, reason}]`: the server's Available Actions for the viewer (the Order's own `actions`, architecture ticket 01), then messaging the other parties. Kind `primary`, `plain` or `danger`, icon the Lucide name drawn on its button (code review P2; a handler's own `icon` wins), main action first and destructive ones last. `available: false` (briefly out of reach) is drawn as a disabled button with `reason`, the server's text, under the buttons. Keys are the server's: Buyer `pay`, `unchosen_choice`, `collect` (no button: an Accepted Buyer Pickup to collect, which makes the Order the Buyer's move), `withdraw`, `report_problem`, `photo`; Farmer `accept`, `decline`, `picked_up`, `collected`, `arrived`, `photo`; Mover `choose`, `add_to_trip`, `picked_up`, `arrived`, `give_back`, `photo`; plus `message_*`. The screens keep no rules of their own: `ordersV3.strikeNow(order, key, now)` reads a `strike` consequence's deadline (the Withdraw and Give back warnings) and `ordersV3.collectDay(order)` the collect-by deadline |
| `details` | `[[label, value]]` for the Details list, in shared formats; an "ETA" row from the server's `eta` (`ordersV3.etaText`: "Tomorrow, the same day as pickup (about 45 min by road) · estimate" before pickup, "About 2:30 PM today · estimate" after; no row when `eta` is `null`, capstone ticket 02) |
| `timeline` | `[{label, when, by, note}]` from the Order's history; `by` is "You" for the reader's own steps, the other party by name ("Ana Dela Cruz", "Reyes Grocery", "Bautista Hauling"), else the role word, "Staff" or "Automatic" |
| `id`, `crop`, `farm`, `title`, `total`, `credit`, `search`, `rank` | Row text ("Tomato · 20 kg"), the Farm from the Order's own `farm_name`, the amount (the Delivery Fee for a Mover), the OpenStreetMap credit, the search text, and the sort rank (needs you and overdue first, ended last) |
| `route` | Where a Mover's Delivery goes, by area: "Arayat, Pampanga → Malolos, Bulacan" ("Not set" for a blank side); `""` for an Order without areas |

A Mover's Delivery uses `weight_kg` and `trip_id` where an Order has
`quantity_kg`; the view reads both.

**Names, not roles** (UI refresh ticket 19). `headline`, `next`, `details`
("How it travels"), `notes` and `timeline` name the other parties from the
Order's `farmer_name`/`farmer_first_name`/`farm_name`, `buyer_name` and
`mover.name`: "Waiting for Ana", "Reyes Grocery collects tomorrow",
"Bautista Hauling will carry it tomorrow", "Declined by Ana Dela Cruz.". A
Farmer without a name is named by the Farm; without either, the role word as
before. `ordersV3.messageLabel(order, key)` gives the message buttons'
labels ("Message Ana", "Message Reyes Grocery", "Message Bautista Hauling";
"Message Farmer" without a name); the three portals use it. The Farmer's
collected button reads "Reyes Grocery collected it". So that a long name in
a row's headline wraps instead of squeezing the crop, an Orders row keeps at
least 9rem for the crop (`orders_list.css`).
`ordersV3.noteDetails(order, role, now)` gives the Notifications page's
`{stage, tone, lines}` (see "Notifications" in §12). Tested in
`shared/test_party_names.js`.

**The Farmer's own Payout** (ticket 09). For role `"farmer"`, `total` is
what the Farmer gets, not what the Buyer pays: the produce, plus the
Delivery Fee when the Farmer delivers, less any shortfall Staff settled. An
ended Order gets `""`. `details` then read "Buyer pays" for the Buyer's
total and add "Your Payout": "₱980.00 when the Buyer pays", or for a
Completed Order "₱980.00 · Paid out" or "· On the way". A page may put the
Farmer's own Payouts for the Order (rows of `GET /api/farmers/payouts/`) on
`order.payouts`; their amounts and status are then used. Tested in
`farmers/test_farmer_order_view.js`.

**The list.**

```js
const list = fthOrdersList.create(document.getElementById("orders"), {
    role: "buyer",
    actions: (order) => ({pay: {label: "Pay ₱980.76 with GCash", run: async () => …}, withdraw: {…}, …}),
    onError: showError,                 // anything a run throws
    onSelect: (orderId) => { location.hash = orderId ? `orders/${orderId}` : "orders"; },
    empty: "No orders yet. Propose one from the Marketplace.",
});
list.render(orders);   // draw again after any change; stage, search and selection stay
list.select(12);       // open Order #12 (null for the list)
```

- The page supplies, for each Order, the label and `run` of every action key
  it handles; the view-model decides which show and in what kind (filled
  accent, red outline or plain). A key the page leaves out is not drawn.
  `run` may be async; the button is disabled while it runs.
- Search covers crop, Farm and Order number. The arrow at the right of the
  search box opens the stage menu: All, Needs you, Proposed, Accepted,
  Picked up, Arrived, Completed and Ended, with counts. Empty stages are
  hidden, the current one is ticked, and while filtered the arrow takes the
  accent and the placeholder reads "Search accepted orders" ("Search orders
  that need you" for Needs you). The menu works with Up, Down, Home, End
  and Escape.
- Rows show crop · kg, # and Farm, a headline badge, the total and a small
  tracker, sorted with what needs you first.
- From 1024 px wide, the open Order sits beside the list and the first row
  opens by itself. Narrower, the list fills the screen and an Order opens
  full screen with "← All orders". Put `class="fth-orders-page"` on the
  section around the list and `class="fth-orders-mount"` on its box: the
  rest of the section then hides while an Order is open on a phone.
- The open Order shows the coloured headline card, the full tracker with
  days, the next-step sentence, the buttons, and Details and Timeline (side
  by side on a computer, stacked on a phone).
- `select()` with an Order the stage or search hides clears them first; an
  Order not in the list leaves the list showing.

**Options added for the Mover (ticket 11).** All optional; without them the
list behaves as above.

- `groups: [{key, label}]` with `groupOf: (view) => key` draws the rows under
  headings, in the groups' order, leaving out empty groups (pure part:
  `fthOrdersList.grouped`). With a wide screen the first row shown opens.
- `extra: (order, view) => Node | null` adds content to the open Order, under
  its buttons (the Mover's addresses).
- `noun: "deliveries"` changes the words: "Search deliveries that need you",
  "3 deliveries", "← All deliveries".
- `fthOrdersList.noticeBox(text, tone, onClose)` is the same closable
  notice as an element, for a result next to a form or a card.
- `list.notice(orderId, text, tone)` shows a closable result or error next to
  the open Order's buttons (tone `done`, `wait` or `danger`). It is kept
  across `render()` while the Order is listed; with `null`, or an Order no
  longer listed (given back), it shows above the rows. Only the notice is
  drawn again, so a button still working stays disabled. Text `""` clears it.
- Each row shows `view.route` after the Order number when the view has one.

**The Mover's pages (ticket 11).** Both lists use role `"mover"`:

- **Open** draws `open-deliveries/` with `open: true` on each item. The
  view-model then gives the single action `choose` ("Choose this delivery",
  asked in the confirm dialog with the Pickup Date and the Strike rule), the
  headline "Pickup tomorrow", and `route` "Arayat, Pampanga → Malolos,
  Bulacan" from the areas. After choosing, the Delivery opens under Mine with
  a notice. `#open/<order_id>` opens one. Above the list, the filters form
  (`#open-filters`, capstone ticket 09) shows Sort and "Pickup within (km)"
  and keeps the other filters behind "Filters" (with a count of those set),
  like the Staff list toolbar. Its field names are the API's query
  parameters. The first visit fills it from `open-deliveries/filters/`; a
  changed list or date applies at once, typed numbers on Apply. "Save as my
  defaults" PUTs what is shown; "Clear all" empties it. A refused filter is
  shown under the form by its label. Straight-line km are labelled as such.
  Above the filters, `#open-groups` (capstone ticket 10) shows the
  Consolidation Groups from `open-deliveries/groups/` (not filtered) as
  "Suggested group" cards: route by town, Pickup Dates, total kg and
  Delivery Fees, each Order, the window labelled a suggestion, and "Choose
  all N", asked first, which posts `groups/choose/` and opens Mine with a
  notice. A 409 reloads the groups and says `detail` above them. The single
  list below still has every Open Delivery. The shared Order view gives the
  Buyer a "Consolidated" row ("Travels with 2 other Orders to your area")
  when `consolidated_with` is above 0. A Ready Load card (ticket 11) has a
  "Ready Load" badge and a green edge; a lighter one says "Needs 950 kg
  more to be a Ready Load (1,000 kg)" and can still be chosen. A
  `load.ready` notification opens `#open`. Capstone ticket 34: behind
  "Filters", "Vehicle fit" (`fits_my_vehicles`: "Any weight" or "Fits one
  of my Vehicles") is saved with the rest; each group card and the open
  Open Delivery (under "Where", `vehicleFit()` in `dashboard.js`) say "Fits
  your Isuzu Elf: 820 kg of 1,000 kg" (", and N more of your Vehicles"), or
  "Fits none of your Vehicles", from `fits_vehicles`; nothing when the
  field is missing.
- **Mine** draws `v3/deliveries/` grouped To do (Accepted), On the road
  (Picked up) and Done (Arrived; Completed ones leave the list). The open
  Delivery shows its addresses as Maps links (by the pin where it has one)
  and its Trip. "Add to a Trip" opens the Trip dialog (`#v3-trip-dialog`),
  which lists only Deliveries that can go on a Trip, with this one ticked.
  Picked up asks first; Arrived takes a photo; Give back asks in a red dialog
  that states any Strike. `#orders/<order_id>` opens one; `#chosen` (before
  ticket 11) still opens Mine.
- For a Mover, the view-model's `total` is the Delivery Fee.
- The **Older Deliveries** tab is drawn for every Mover and hidden by
  `mover_look.css` until the page finds v1/v2 deliveries
  (`data-legacy="shown"` on `<body>`).
- Notifications about an Order or Delivery open it under Mine; "Order
  completed" opens Profile, where its Payout is listed.

**Options added for the Mover (ticket 12).** An action's `run` receives
`progress(text)`. Calling it shows the text on the button (with
`aria-busy`) and disables the open Order's other buttons until `run` ends;
the label comes back after. A disabled button ignores clicks. The Mover's
Arrived uses it ("Sending the photo…", "Marking it arrived…"), so a double
tap sends once. `ordersV3.pickImage()` resolves `null` when the file chooser
closes without a photo, so the asking button is enabled again.

**Trips, Vehicles, Drivers and Profile (ticket 12).** What these pages say
comes from [movers/static/movers/fleet.js](../movers/static/movers/fleet.js)
(`window.moverFleet`, pure, tested in `movers/test_fleet.js`); `dashboard.js`
draws it.

| Call | Gives |
|---|---|
| `sheets(trips, {deliveries, older, vehicles, drivers}, now?)` | Each Trip as a run sheet: `title`, `status` and `tone` (In transit `you`, Planned `wait`, Completed `done`), `group` (`road`, `planned`, `done`), `vehicle` ("NBC 1234 · Isuzu Elf"), `driver` and `phone`, `pickup` (the earliest stop's Pickup Date), `load` ("40 kg of 1,000 kg"), `eta` (the Mover's, or the worked-out one with "· estimate", ticket 02), `canSuggest` (a Planned v3 Trip: the card shows "Suggest stop order", which posts `v3/trips/<id>/optimize/` and shows `optimize_detail` when the order was kept), `suggestion` ("Suggested stop order: 70 km, about 1 h 10 min of driving (a suggestion, not counting stops)") and `pickupOrder` (stop titles in pickup order, shown as "Pick up in this order"), ticket 13; `stops` in drop-off order (`title` "Tomato · 20 kg", `route` by area, `eta` the stop's ETA text when known, `state` and `tone` the Order view-model's headline and tone for the Mover, `href` `#orders/<id>`), `older` (a v1 Trip). Sorted on the road, planned, completed, newest first. A stop no longer in Mine (completed) reads "Order #11", and the Trip's weight then comes from `weight_utilization_pct` × the Vehicle's cap. |
| `busy(trips)` | `{drivers: {id: tripId}, vehicles: {id: tripId}}` for Planned and In transit Trips: the Carriers the server would refuse |
| `driverChoices(drivers, trips)`, `vehicleChoices(vehicles, trips)` | Picker options `{value, label, busy}`, a busy one labelled "· on Trip #4" |
| `vehicleFacts(vehicle, bodyTypes)` | "Up to 1,000 kg · 12 m³ · Closed van · Refrigerated" |
| `licence(driver, now?)` | `{text, flag, tone}`: "Licence N01 · expires Jun 1, 2027"; flag "Licence expired" (danger) or "Expires soon" (within 30 days, wait) |
| `payoutState(payout)` | `{label, tone, note}`: Failed and No Payout number carry a note saying what happened and what happens next (Staff retry failed Payouts; one waiting for a number goes once the number is saved) |

- **Trips** are drawn under On the road, Planned and Completed, each a card
  with the facts and the numbered stops; the OpenStreetMap credit shows once
  under the list. Older (v1) Trips keep Start Trip and Complete Trip.
- **The pickers** (Trip dialog, Older Deliveries) disable a busy option and
  start on a free pair; when none is free the form says why. The Trip dialog
  loads Drivers, Vehicles and Trips each time it opens.
- **Vehicles** and **Drivers** list each one with "On Trip #N" while busy
  (then no Remove: the server refuses it), else a red Remove asked in a red
  dialog. The add forms disable their button while sending and say the
  result next to it. The Vehicle form (and the first Vehicle at
  registration) says the Mover Manager sets the weight cap, not their
  Drivers, and that it holds each Trip to it and shows which Open
  Deliveries and suggested groups fit (capstone ticket 34).
- **Profile** shows Failed and No Payout number Payouts as notes above the
  Payout list, and each Payout's state as a badge.

**Deep link (contract with ticket 07).** On the Buyer page,
`#orders/<order_id>` opens the Orders view with that Order open (full screen
on a phone), whether the page loads with it or the hash changes to it. A
notification about an Order links there. Opening or leaving an Order sets the
hash, so the browser's Back button returns to the list. The Farmer page
(ticket 09) and the Mover page (ticket 11) have the same link.

### Messages, Notifications and Payout number (UI refresh ticket 07)

Three shared
pieces every trading portal includes. Each root element carries `class="fth"`
and the portal's `data-portal` (worked out from the API it is given), so they
use the tokens, accent and icons even in a portal not yet on the frame. Such a
portal's page must load `look.css`, `{% icon_sprite %}`, `format.js` and
`look.js` itself, as the Mover dashboard does. Each template links
its own stylesheet (`messages.css`, `payout_number.css`); `notifications.css`
is linked by the portals.

- **Messages** (`{% include "shared/messages.html" with message_api="/api/farmers" %}`):
  - Each row shows the person, their role in glossary words (Farmer, Buyer,
    Mover), the latest message ("You: …", or "2 photos"), its time (a time
    today, else the day) and the Order it is about.
  - The newest conversation comes first.
  - The Order is the one the conversation was opened from on this page, else
    the last "Order #N" in its latest message. The API has no link between a
    conversation and an Order.
  - `messaging.start(recipientId, {order_id, crop_name})` opens the
    conversation and starts an empty draft with "Order #12 (Tomato): ", so the
    other person sees which Order it is about. Farmer Orders and Mover My
    deliveries pass the Order.
  - Under 760 px the list and a conversation are two screens. The root's
    `data-view` is `list` or `thread`; "← All conversations" goes back.
    While a conversation is open, the page title and anything else beside the
    component are hidden.
  - Block asks in `fthLook.confirm`. Report opens a dialog asking why.
  - Unsend (capstone ticket 36) shows under one's own message until its
    `unsend_until`, asks in `fthLook.confirm`, then reloads the
    conversation. An unsent message shows "Message unsent" in the
    conversation and the list.
  - "See an example conversation" renders only with DEBUG on (`dev_mode`).
- **Notifications** (`{% include "shared/notifications.html" with notification_api=… routes=… %}`):
  - Grouped by day (Today, Yesterday, "Mon, Dec 14"), newest first. Each
    shows a kind icon and its time.
  - An unread one is tinted in the accent, with an accent bar, a bold title
    and a "New" label. A read one is plain white.
  - All / Unread switch (`?unread=1`).
  - Amounts, weights and dates in the server's text go through the format
    helper ("₱16554.20" reads "₱16,554.20"; "pickup on 2026-12-18" reads
    "pickup tomorrow").
- **Payout number** (`{% include "shared/payout_number.html" with payout_api="/api/movers" %}`):
  - Shows the current number formatted, one line of explanation, and any
    change waiting for Staff.
  - "Change" ("Add number" when there is none) opens the form; Cancel closes
    it. A refused number keeps the form open with the reason under the field.

`shared/fake_page.js` also gives scripts `document.querySelector` (seeded
through `loadPage({elements: {selector: {dataset: …}}})`), element attributes,
`page.query(selector)`, `page.within(element, pattern)`, `page.hash()` and
`page.window`. Tests: `shared/test_messages.js`,
`shared/test_notification_inbox.js`, `shared/test_payout_number.js`,
`shared/test_inbox_pages.py`.

**Where it is used so far.**

- The Buyer and Farmer portals' frames and every Staff page (§13 "The Staff
  frame") are on the shared look: sidebar, top bar, bottom tabs, icons and
  accent. The Buyer's and Farmer's Orders pages are in look D (tickets 06
  and 09). Buyer Home, Marketplace, Profile and the dialogs moved in
  ticket 08, with the Buyer's own styles in `businesses/buyer_look.css`; the
  Buyer page no longer loads the old stylesheets.
- The Farmer's Farms page moved in ticket 10 ("The Farms page" below); the
  Farmer page no longer loads the old stylesheets either.
- The Mover portal is on the frame (ticket 11), and every page of it is on
  the shared look (ticket 12), with its own styles in `movers/mover_look.css`;
  it no longer loads the old stylesheets.
- The sign-in and registration pages of all three portals use the
  shared look ("Sign-in and registration" below).
- Ticket 17 deleted the old stylesheets (`farmer_portal.css`, `buyer.css`,
  `movers.css`, `orders_v3.css`): every page is on the shared look, each
  portal's own styles in `buyer_look.css`, `farmer_look.css`,
  `mover_look.css` and the Staff stylesheets. `shared/test_old_styles.py`
  checks they stay gone and that every page links only stylesheets that
  exist. The icon folder holds only icons some page draws, since the frame
  inlines all of them into every page.

### The Farmer portal (UI refresh ticket 09)

The Farmer dashboard (`farmers/templates/farmers/dashboard.html`) extends
`shared/frame.html` with `FARMER_FRAME` from
[farmers/frame.py](../farmers/frame.py): Home, Orders, Farms and Messages
as phone tabs, with Notifications and Profile under "More". The Orders item
has a `data-orders-count` badge.

| File | What it does |
|---|---|
| `dashboard_web.js` | Shows the panel the hash names (`#orders/12` is Orders) and calls `fthLook.select`; clears the page's message on a change of view; Profile forms; starts the Farms page (`farms_web.js`, see "The Farms page" below) |
| `farmer_page.js` | What the Farmer's scripts share (code review S7): `farmerPage.say` (the message banner), `failure(result)`, `setResult(form, …)` and `busy(form, work)` |
| `analytics_web.js` | Home's "Your sales": `analytics/` drawn as totals, monthly revenue columns and a table per Crop (capstone ticket 04) |
| `orders_web.js` | Home and Orders. Loads `v3/orders/` and `payouts/`, puts each Order's own Payouts on `order.payouts`, and draws the Orders list (`fthOrdersList`, role `farmer`), the Home lists (from the view-model's stage and bucket) and the Orders badge. Arrived shows its upload's progress and holds the Order's other buttons, as the Mover's (code review P5) |
| `profile_view.js` | `farmerProfile.rows(profile)` and `phone(profile)`: what Profile shows, "Not on file" for a missing value |
| `order_wording.js` | What the Farmer is told on accepting (the Buyer pays on receipt); harvest dates through `fthFormat.date` |
| `farmer_look.css` | Home, Farms, Profile and the message banner on the shared tokens; typed text 16 px on every field of the page |

- **Home** lists proposals to accept (oldest first) and Orders to hand
  over: Accepted ones, soonest Pickup Date first, and the Farmer's own
  deliveries still on the road. Each row links to `#orders/<order_id>` and
  shows the view-model's headline and the Farmer's Payout. "Your Payouts"
  shows Paid out and On the way once, with Recent Payouts in a closed
  section.
- **Orders** supply the Farmer's action map. Accept and Decline open
  `fth-dialog`s with a field (Pickup Date; reason). Decline's button is
  `is-danger-solid`. Picked up, Buyer collected and Arrived ask first in
  `fthLook.confirm` (tone primary), naming the Order; Arrived then opens
  the camera.
- **Notifications** route Order and Delivery notifications to
  `orders/{order_id}`.
- **Profile** shows the phone number formatted in its own card; "Change"
  opens the form.

- **Your sales** (Home, capstone ticket 04; `analytics_web.js`) loads
  `analytics/` when Home shows, for the From/To dates (empty: the last 90
  days). It shows the totals as tiles (revenue, kg sold, estimated, active
  Listings), a line with the Orders by status and any Preorders, one column
  per month for revenue (one series in the accent, at most 24 px wide, 4 px
  rounded top, only the tallest labelled; every column has its amount as
  its accessible name and title), the months as a table under "Each month
  as a table", and a table per Crop. The hint says revenue and kilograms
  sold count on the day each Order was completed, Order counts and
  estimated amounts on the day it was proposed (ticket 26), and that
  estimated amounts may change.

Tests: `farmers/test_farmer_dashboard.js` (Home, Orders, deep link and
dialogs, in `shared/fake_page.js`), `test_farmer_analytics.js` (Your sales),
`test_farmer_order_view.js`,
`test_profile_view.js` and `test_farmer_frame.py` (the rendered frame).

### The Farms page (UI refresh ticket 10)

The Farms panel of the Farmer dashboard, on the shared look. The dashboard
loads `shared/account.css` for the Add farm map pin, which is the
registration's (`shared/registration/_address.html`).

| File | What it does |
|---|---|
| `farm_crops.js` | `window.farmCrops`, pure: `group(listings)` (Listings into their Crops), `stock`, `area` (a Farm's size in the Farmer's unit, "" when not on file), `place`, `calendarRows`, `suggestion(pricing)` (the one-line suggested price and the price to apply) |
| `farms_web.js` | Draws the page and runs its dialogs; `window.farmsPage.start(profile)`, called by `dashboard_web.js` once the profile loads |
| `listing_sale.js` | `check(values, listing)`: what to send from a Listing's form (only changed fields; `title` and `delivers` are optional) and the errors per field; `savedNote` |
| `farmer_look.css` | The Farms styles (`farms-…` classes) |

- **Farm card:** name, size and place; "Add crop" and "More" (Edit farm:
  name and size by `PATCH farms/<id>/`; add, change or remove the farm
  photo).
- **Crop card:** one per Crop, named by its crop type, with its stock, the
  crop calendar in one line (or "Add crop calendar") and "More" (crop
  calendar, Operating expenses, Growth photos, crop photo). The **For sale**
  part lists the Crop's Listings: name, price per kg, a Listed (green) or
  Hidden (grey) badge, and "A Mover delivers" or "You deliver". "Edit"
  opens the Listing's form in place: name Buyers see, stock (the Crop's,
  shared by its Listings), price per kg, Listed, and who delivers delivered
  Orders. After a save the Listing says whether Buyers can see it.
- **Suggested price:** when the pricing endpoint has one, the Listing shows
  it in one line with "Use ₱…", which opens the form with that price; it
  is saved only with Save. The markup is set in the Operating expenses
  dialog.
- **Add crop** asks for the crop type, name, stock, price per kg and
  Listed, and posts them all at once (`POST listings/`). Under the crop
  picker it shows the chosen crop type's latest Reference Price, if any
  (capstone ticket 33).
  Listed, and posts them all at once (`POST listings/`). The crop types are
  grouped by Produce Category, each group named by `category_name` and the
  groups in name order (`farmCrops.cropTypeGroups`, ticket 25).
- **Crop calendar** asks the stage dates, expected harvest, packing days
  and Crop Stage. The calendar's old `delivery_date` is neither shown nor
  sent, so a stored value is kept.
- **Deletes** (farm or crop photo, growth photo, expense) ask in
  `fthLook.confirm` with `tone: "danger"`, naming the thing.
- The "More" menu is a disclosure: a button with `aria-expanded` and a
  panel of buttons; Escape or a click outside closes it.

Tests: `farmers/test_farms_page.js` (in `shared/fake_page.js`: Crop cards,
editing in place, the suggested price, More, Add crop, deletes, the
calendar), `test_listing_sale.js`, and `test_farms_page.py` (the rendered
page: no old stylesheet, every dialog an `fth-dialog`, no Delivery date, no
`window.confirm()` in the Farms scripts).

### Sign-in and registration (UI refresh ticket 16)

The pages a person sees before they have an Account. They use the shared
look's tokens and components (`look.css`, icons) but not the page frame,
which is for signed-in pages. All three portals share one sign-in layout
and one four-step registration; each portal supplies only its fields,
documents and script. The pages send the same data to the same endpoints as
before (§7).

| Piece | File | What it does |
|---|---|---|
| Page context | [shared/account_pages.py](../shared/account_pages.py) | `AccountPage` (a `TemplateView`) and `account_page_context()` add the contact details (`CONTACT_PHONE`, `CONTACT_EMAIL`). The "Testing page" note and PREVIEW use the documented `{% dev_mode %}` gate (`shared/templatetags/dev.py`, `DEBUG` on), code review S5. `Document(doc_type, label, counts, why, accept)` describes one registration document. |
| Styles | [shared/static/shared/account.css](../shared/static/shared/account.css) | Sign-in card, recovery options, the registration layout, progress bar, map pin, document tiles. Loaded after `look.css`. |
| Show password | [shared/static/shared/account.js](../shared/static/shared/account.js) | The eye button of `shared/_password_input.html`, on the three portals' sign-in and registration and on the Staff sign-in (ticket 18). |
| Steps | [shared/static/shared/registration.js](../shared/static/shared/registration.js) | `window.fthRegister`: `start(form, {aliases, submit})`, `fieldErrors(data, aliases)`, `passwordRules(password)`, `serverError(body)`. Tested in `shared/test_registration.js`. |
| Sign-in page | `shared/templates/shared/sign_in.html` | Blocks `portal`, `portal_label`, `sign_in`, `register_url`, `recovery`, `scripts`. Buyer and Mover include `shared/_sign_in_form.html` and `shared/_account_recovery.html` (used by `businesses/login.js`). |
| Registration page | `shared/templates/shared/registration/base.html` | Blocks `portal`, `portal_label`, `login_url`, `root_attrs`, `eyebrow`, `headline`, `intro`, `main`, `scripts`. Partials: `_progress.html`, `_account.html`, `_address.html`, `_pin.html`, `_documents.html`, `_nav.html`. |

**Sign-in.** Each page is in its portal's colour and shows only Sign in,
Register and one closed "Trouble signing in?". Inside it:

- **I have a Verification Code**: phone number and code
  (`verify-code/`). The Farmer page opens it by itself when a sign-in is
  refused for want of verification, then signs the Farmer in.
- **My code expired or never arrived** (Buyer, Mover): `code-requests/`.
- **I need to send my documents again** (Buyer, Mover): upload slots,
  then `v2/reapply/`.
- **Contact Farm to Home**, from the settings.

The Verification Code field (`shared/_code_input.html`, Farmer, Buyer and
Mover; capstone ticket 47) takes a pasted code: `maxlength` is
`CODE_INPUT_MAX_LENGTH` (from `account_page_context()` as
`code_max_length`), `autocomplete="one-time-code"`,
`autocapitalize="characters"`, `spellcheck="false"`, monospace, and a hint
"8 letters and numbers, as on your letter, for example ABCD-EFGH. Spaces
and dashes are fine.", linked by `aria-describedby`.

Each form shows its result under its own fields; `?registered=1` and
`?phone_changed=1` show a notice at the top of the sign-in form.

**Registration.** Four steps: 1 Account, 2 Where you live, 3 the portal's
own step ("Your farm", "Your business", "Your company" with the first
Vehicle), 4 Documents. A template fills them like this:

```django
{% extends "shared/registration/base.html" %}
{% block main %}{% with business="Your farm" %}
{% include "shared/registration/_progress.html" %}
<form id="registration-form" novalidate>{% csrf_token %}
<section class="fth-reg-step" data-step="1" data-step-title="Account" …>
  {% include "shared/registration/_account.html" with strict=True %}</section>
<section class="fth-reg-step" data-step="2" data-step-title="Where you live" … hidden>
  {% include "shared/registration/_address.html" with prefix="personal_" place="your home" house="optional" %}</section>
…
{% include "shared/registration/_nav.html" %}
</form>{% endwith %}{% endblock %}
```

and its script ends with
`fthRegister.start(form, {aliases: {phonenumber: "phone_number"}, submit})`.

- **The address** (`_address.html`): `house` set gives a separate "House
  or lot number" field before "Street" (the Farmer's two addresses);
  without it one "House number and street" line (Buyer, Mover). Both are
  labelled "(optional)" and have no `required` (capstone ticket 46); the
  province, town, barangay, postal code and pin stay required.
- **Next** checks only the current step: every field, each map pin of the
  step (the hidden `<prefix>gps_coordinates` must be set by "Confirm pin")
  and each document's type and size (10 MB). Errors appear under their
  fields, linked by `aria-describedby` (capstone ticket 47):
  - **Messages** say what to do about that field: "Enter your mobile
    number, like 0917 123 4567.", "Enter your first name.", "Choose your
    town or city." (`MISSING` in `registration.js`, keyed by the field
    name without its `personal_`/`farm_`/`business_`/`company_` prefix;
    otherwise "Enter <label>."). `fieldMessage(input, label)`.
  - **"There is a problem"** (the GOV.UK error summary,
    `registration/_error_summary.html`, `role="alert"`, `tabindex="-1"`) at
    the top of the page lists every error as a link to its field and takes
    the focus; a link focuses its field. The page title starts "Error: ".
    The server's errors fill it too. `errorSummary(problems)`,
    `pageTitle(title, hasErrors)`.
- **Date of birth** (capstone ticket 47, the GOV.UK date input): a
  fieldset "Date of birth" with Day, Month and Year text fields
  (`date_of_birth_day/_month/_year`, `inputmode="numeric"`,
  `autocomplete="bday-day"`…), hint "For example 27 3 1990.". A month may
  also be a name ("Mar", "March"). `birthDate({day, month, year}, today)`
  checks it ("Date of birth must be a real date.", "Year must include 4
  numbers.", "Date of birth must be in the past.") and fills the hidden
  `date_of_birth` with the ISO date the API has always taken.
- **The progress bar** (`data-progress`) shows "Step 2 of 4: Where you
  live", a bar, and on a computer the four numbered steps.
- **Sending:** `submit(ui)` is the portal's own code: it calls
  `ui.status(text)` while it works and throws
  `fthRegister.serverError(body)` when the server says no.
  `fieldErrors` then puts each message under its field:
  - `username` goes to `username`;
  - `personal_address.street_address` goes to `personal_street_address`;
  - `vehicle.plate_number` goes to `vehicle_plate_number`;
  - an error about a whole address (`business_address: [...]`) goes to its
    map pin;
  - `aliases` renames API fields (the Farmer API's `phonenumber`,
    `street`, `farm_municipality`…);
  - `detail` and `non_field_errors` stay at the bottom of the form.

  The page then goes back to the earliest step with an error.
- **Password rules** shown and ticked as the user types: at least 8
  characters, not only numbers, not a common password (the last is checked
  by the server only).
- **Map pin** (`_pin.html`): the map comes first, then Province, Town or
  city and Barangay; latitude and longitude sit in a closed "Enter
  coordinates instead". The markup keeps the hooks of
  `dashboard/region3_picker.js`, which the simulator and the Farmer
  dashboard also use; the registration script only rewords its "Pin
  confirmed: <coordinates>" to plain words. The postal code is filled
  from the town.
- **Documents** (`_documents.html`): one tile per `Document`, saying what
  counts, why Farm to Home needs it, and the file types. The lists are
  `FARMER_DOCUMENTS` (farmers/web_views.py), `BUYER_DOCUMENTS`
  (businesses/web_views.py) and `DOCUMENTS` (movers/web_views.py); the
  Buyer and Mover "send your documents again" forms use the same lists.
- **A way back:** the top bar always has "Sign in".

`shared/test_account_pages.py` checks the rendered pages: portal colour,
the four steps and progress bar, the testing note only with `DEBUG`,
coordinates hidden, each document explained, password rules, the Sign in
link, the three sign-in choices, the recovery options inside "Trouble
signing in?", no staff jargon, the show-password button and the contact
settings.

## 15. Simulators and map data

- **Simulator** ([dashboard/simulator.py](../dashboard/simulator.py)): staff act
  as a Farmer, Buyer or Mover Manager (sections `farmers`, `businesses`,
  `movers`) against the **real configured database**.
  Access requires `manage_dashboard_records` plus one of the following:
  - `ENABLE_LIVE_SIMULATOR=true`; or
  - `DEBUG`, `ENABLE_LOCAL_SIMULATOR`, a loopback client, a loopback database
    host, and no `X-Forwarded-For` header.

  Live-mode calls are logged.
- **Region III catalogue:** `PROVINCES`, `MUNICIPALITIES` and `BARANGAYS`, from
  the frozen PSGC 2026-Q2 snapshot (migration `api.0013`), plus JSON
  boundary, locality and postal files in `dashboard/static/dashboard/`.
  `region3.validate_address` checks the names and a point-in-polygon match for
  the map pin. Every address field must be set except `street_address`
  (`OPTIONAL_ADDRESS_FIELDS`, capstone ticket 46): the house number and
  street may be left out everywhere an address is entered, because the pin
  places the address and road distances use it. A blank street is stored
  as `""` (`shared.registration.street_line()` joins a house number and a
  street); anything that shows an address joins only the parts that are set
  (`fthFormat.place()`, the Staff `{{ address|place }}` filter).
- **Map serving** ([dashboard/map_data.py](../dashboard/map_data.py)): MapLibre
  assets from `node_modules`, glyphs from a zip, vector tiles from
  `local_map_data/philippines.mbtiles`. The farmer portal's copy is public. Its
  CPU-heavy pin lookup is rate-limited per IP (`map_lookup_ip`).

## 16. Audit and retention

- `AUDIT_LOGS` ([shared/audit.py](../shared/audit.py)) is written by two helpers:
  - `log_staff_audit_change` raises on failure.
  - The legacy `_log_audit_change` **silently swallows exceptions**.

  `repair_calendar_pickup_addresses --apply` writes one
  `CALENDAR_PICKUP_ADDRESS_REPAIRED` entry per crop calendar it moves
  (target `CROP_CALENDARS`, old and new `pickup_address_id`, the Farm's
  Farmer as the user).

  Entries store old and new values as JSON and the client IP (taken from
  `X-Forwarded-For` when present).
- `FARMER_ADMIN_AUDIT_EVENTS` records farmer code-request actions.
- **Daily housekeeping:** `run_daily_maintenance [--days 90] [--dry-run]`
  ([shared/management/commands/run_daily_maintenance.py](../shared/management/commands/run_daily_maintenance.py))
  is the single command to schedule as a daily cron job. It runs the following,
  continues past a failing step, and exits non-zero if any step failed:
  - `purge_rejected_documents`: deletes the R2 documents of farmers rejected
    more than N days ago.
  - `purge_rejected_account_documents [--kind businesses|movers|all]`: does
    the same for rejected Buyers and Mover Managers, and also deletes
    objects from replaced documents. `--kind logistics` is still accepted and
    means `movers`, so older scheduled jobs keep working.
    `purge_rejected_buyer_documents` still works (it is `--kind businesses`).
  - Deletes expired rows from `FARMER_REVOKED_REFRESH_TOKENS`.
  - Wipes the encrypted copies of expired Verification Codes
    (`USERS.verification_code_copy`, ticket 45).
- **Order deadlines:** `process_order_deadlines`
  ([businesses/management/commands/process_order_deadlines.py](../businesses/management/commands/process_order_deadlines.py))
  must run **every 15 minutes** as its own cron job. In order, it:
  1. reminds Buyers 4 hours before their 24 hours to pay run out
     (`remind_due_payments`) and, when they run out, records a Buyer Strike
     and emails Staff once per Order (`flag_overdue_payments`, ticket 43);
  2. emails Staff about Open Deliveries no Mover has chosen for 48 hours
     (`alert_unchosen`) and, on the Pickup Date, offers the Buyer of a
     still-unchosen Delivery cancelling or Buyer Pickup
     (`offer_unchosen_choice`), cancels those whose Buyer hasn't answered 2
     days later (`cancel_unanswered`), and lapses Buyer Pickups not
     collected within 3 days after their Pickup Date or the switch to Buyer
     Pickup, with a Buyer Strike (`lapse_uncollected_pickups`, ticket 45);
  3. releases Payouts whose recipient now has a number, sends pending Payouts, and resends attempts stuck in
     `sending` for 10 minutes with the same reference (`process_payouts`).
     With payments unconfigured, Payouts simply stay pending. It sends no
     refunds: v3 has none (ticket 47);
  4. from 08:00 Manila, texts each SMS-only Farmer with Ratings Due the
     Orders to rate, once a day (`text_ratings_due`, capstone ticket 41);
     then, on day 3 after an Order completed, sends `rating.due` once to
     each person still owing a Rating on it (`remind_due`, capstone ticket
     40, §10 "Ratings Due"). Each Order is locked while its reminders are
     checked and sent; nobody gets more than one Ratings Due text a day.

  **It fails safe and visibly** (ops-safety ticket 01): each of its nine
  sweeps (payment reminders, overdue payments, unchosen Delivery alerts,
  unchosen Delivery offers, unanswered Delivery offers, uncollected Buyer
  Pickups, Payouts, Ratings Due texts, Ratings Due reminders) runs even if an earlier one raised. A failure is logged
  with its traceback (`ERROR businesses.management.commands.process_order_deadlines:
  Deadline sweep <name> failed`), the summary lines of the sweeps that ran
  are still printed, and the command ends with `CommandError: N of 9 deadline
  sweeps failed: <names>`, so it exits 1 and Render marks the cron run
  failed. A clean run ends with `All 9 deadline sweeps ran.` One failing
  Order inside a sweep still stops the rest of that sweep until the next run.
  `run_daily_maintenance` logs a failed step the same way.

  It no longer lapses unpaid Orders or completes Arrived ones (ticket 41):
  only the Buyer's Payment completes an Order. It is safe to run twice at
  once: each Order is locked and re-checked, and each Payout is locked before it
  changes.
- Approved users' documents are kept indefinitely.
- Audit action names to know: `MOVER_DOCUMENT_REPLACED` (older rows say
  `LOGISTICS_DOCUMENT_REPLACED`; history is not rewritten),
  `RATE_CARD_BAND_UPDATED` / `_CREATED` / `_DELETED`,
  `PAYOUT_NUMBER_APPROVED` / `_REJECTED`, `PAYOUT_RETRIED`,
  `ORDER_COMPLETED_BY_STAFF` (older rows; since ticket 44
  `ORDER_PROBLEM_SETTLED_BY_STAFF`), `ORDER_CANCELLED_BY_STAFF`,
  `ORDER_CLOSED_UNPAID_BY_STAFF`, `BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF`,
  `PAYMENT_SORTED_BY_STAFF` and `MOVER_NO_SHOW_STRIKE` (older rows may say `REFUND_RETRIED`, from before
  ticket 47), and for inbound SMS (target `SMS_MESSAGES`) `SMS_COMMAND`,
  `SMS_FROM_UNKNOWN_NUMBER` and `SMS_THROTTLED` (capstone ticket 16),
  and for the Staff SMS tester `SMS_TESTER_TEXTED` / `SMS_TESTER_READ`
  (ticket 29; the Staff user and the phone, never a text or code).
- **Every early end of an Order is audited** (ticket 37,
  [businesses/order_audit.py](../businesses/order_audit.py)
  `audit_order_ended`): target `ORDER_TERMS` and the Order's id, `user` the
  Buyer, old and new status, and `caused_by` naming who or what caused it
  (a `CausedBy` choice, ticket 50, stored as `staff`, with `staff_user`
  set; `buyer`; or `system`; anything else is refused):
  `ORDER_CANCELLED_BY_STAFF`, `ORDER_CLOSED_UNPAID_BY_STAFF` (Staff),
  `ORDER_WITHDRAWN_BY_BUYER` (with `strike`), `ORDER_CANCELLED_BY_BUYER`
  (an unchosen Delivery), `ORDER_CANCELLED_UNANSWERED` (`system`: an
  unchosen Delivery whose Buyer didn't answer within 2 days; `strike`
  false), `ORDER_LAPSED` (`system`, with the reason and `strike`). A Buyer switching an unchosen Delivery to Buyer Pickup is
  audited `ORDER_SWITCHED_TO_BUYER_PICKUP`, and Staff sorting out a flagged
  Payment `PAYMENT_SORTED_BY_STAFF` (target `PAYMENTS`, with `caused_by`
  and the `order_id`). The entry is written in the same transaction as the
  change. v3 has no refunds (ticket 47), so none is audited. A Farmer's
  Decline is a refusal of a proposal, not an early end, and is recorded only
  in the Order's history.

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
    CROP_TYPES ||--o{ REFERENCE_PRICES : priced_by
    CROP_TYPES ||--o{ REGIONAL_CROP_SEASONS : usually_grown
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
    ORDERS ||--o| ORDER_TERMS : v3_terms
    ORDER_TERMS }o--|| MARKETPLACE_LISTINGS : from
    ORDER_TERMS }o--|| CROPS : of
    ORDERS ||--o{ ORDER_STATUS_CHANGES : history
    ORDERS ||--o{ PAYMENTS : paid_by
    ORDERS ||--o{ PAYOUTS : pays_out
    PAYOUTS }o--|| USERS : to
    USERS ||--o| PAYOUT_ACCOUNTS : payout_number
    USERS ||--o{ PAYOUT_NUMBER_CHANGES : requests
    USERS ||--o| MOVERS : manages
    MOVERS ||--o{ VEHICLES : owns
    MOVERS ||--o{ DRIVERS : employs
    ORDERS ||--o{ DELIVERIES : chosen_as
    DELIVERIES }o--|| MOVERS : by
    DELIVERIES }o--o| DELIVERY_TRIPS : on
    MOVERS ||--o{ STRIKES : earns
    USERS ||--o{ BUYER_STRIKES : earns
    ORDERS ||--o{ BUYER_STRIKES : for
    BUYER_STRIKES ||--o| STRIKE_REVIEWS : reviewed_by
    ORDERS ||--o| logistics_deliveryassignment : assigned
    logistics_deliveryassignment }o--|| MOVERS : to
    logistics_deliveryassignment }o--o| DELIVERY_TRIPS : on
    DELIVERY_TRIPS }o--|| VEHICLES : uses
    DELIVERY_TRIPS }o--o| DRIVERS : driven_by
    DELIVERY_TRIPS ||--o{ TRIP_MANIFESTS : stops
    USERS ||--o{ FARMER_CODE_REQUESTS : requests
    USERS ||--o{ ACCOUNT_CODE_REQUESTS : requests
    USERS ||--o{ FARMER_DOCUMENT_REQUESTS : asked_for
    USERS ||--o{ CONVERSATIONS : participates
    CONVERSATIONS ||--o{ CONVERSATION_MESSAGES : contains
    CONVERSATION_MESSAGES ||--o{ MESSAGE_IMAGES : attaches
    CONVERSATIONS ||--o{ MESSAGE_REPORTS : reported
```

`RATE_CARD_BANDS` and `PAYMENT_GATEWAY_EVENTS` stand alone (no foreign keys).
`STRIKES.recorded_by` and `BUYER_STRIKES.recorded_by` point to the Staff member
(`auth_user`), as do `BUYER_STRIKES.removed_by` (a Strike removed after a
Strike Review; `removed_at` set) and `STRIKE_REVIEWS.decided_by`.

### Tables by owner app

| App | Tables |
|---|---|
| shared (`api`) | USERS, ADDRESSES, PHONE_NUMBERS, EMAIL_ADDRESSES, ENUMERATED_VALUES, ELECTRONIC_DOCUMENTS, AUDIT_LOGS, ORDERS, ORDER_ITEMS, ORDER_STATUS_HISTORY, ACCOUNT_CODE_REQUESTS, NOTIFICATIONS, FARMER_MESSAGES (legacy), CONVERSATIONS, CONVERSATION_MESSAGES, MESSAGE_IMAGES, MESSAGE_BLOCKS, MESSAGE_BLOCK_HISTORY, MESSAGE_REPORTS, PROVINCES, MUNICIPALITIES, BARANGAYS, PAYOUT_ACCOUNTS, PAYOUT_NUMBER_CHANGES, SMS_MESSAGES, SMS_SETTINGS, SMS_CONFIRMATIONS, FAKE_SMS_TEXTS, api_mockbuyer, api_mockbuyerreply |
| shared (`api`) | USERS, ADDRESSES, PHONE_NUMBERS, EMAIL_ADDRESSES, ENUMERATED_VALUES, ELECTRONIC_DOCUMENTS, AUDIT_LOGS, ORDERS, ORDER_ITEMS, ORDER_STATUS_HISTORY, ACCOUNT_CODE_REQUESTS, NOTIFICATIONS, FARMER_MESSAGES (legacy), CONVERSATIONS, CONVERSATION_MESSAGES, MESSAGE_IMAGES, MESSAGE_BLOCKS, MESSAGE_BLOCK_HISTORY, MESSAGE_REPORTS, PROVINCES, MUNICIPALITIES, BARANGAYS, PAYOUT_ACCOUNTS, PAYOUT_NUMBER_CHANGES, SMS_MESSAGES, SMS_SETTINGS, SMS_CONFIRMATIONS, PUSH_DEVICES, PUSH_SETTINGS, api_mockbuyer, api_mockbuyerreply |
| farmers | FARMS, CROP_TYPES, CROP_ALIASES, REFERENCE_PRICES, REGIONAL_CROP_SEASONS, CROPS, CROP_CALENDARS, CROP_STAGE_PHOTOS, PAST_PHOTOS, CROP_OPERATING_EXPENSES, MARKETPLACE_LISTINGS, LISTING_OPERATING_EXPENSES, FARMER_CODE_REQUESTS, FARMER_DOCUMENT_REQUESTS, FARMER_REVOKED_REFRESH_TOKENS, FARMER_ADMIN_AUDIT_EVENTS |
| businesses | BULK_BUYERS, businesses_orderreservation, businesses_orderrequest, businesses_buyerdocumentupload, ORDER_TERMS, ORDER_STATUS_CHANGES, RATE_CARD_BANDS, BUYER_STRIKES, STRIKE_REVIEWS, RATINGS, RATING_REVIEWS |
| movers (app label `logistics`) | MOVERS (was LOGISTICS_COMPANIES), VEHICLES, DRIVERS, DELIVERY_TRIPS, TRIP_MANIFESTS, TRIP_MANIFEST_HISTORY, VEHICLE_STATUS_HISTORY, DELIVERIES, STRIKES, logistics_deliveryassignment, logistics_moverdocumentupload |
| payments | PAYMENTS, PAYMENT_GATEWAY_EVENTS, PAYOUTS |

Mover names in the schema (renamed by `logistics.0008`, reversible): primary
key `mover_id`, `mover_name` (the word Business is reserved for Buyers),
`VEHICLES.mover_id`, `logistics_deliveryassignment.mover_id`, address type
`mover`, index `idx_movers_address`. `ACCOUNT_CODE_REQUESTS.kind` and
`FARMER_MESSAGES.sender_kind` store `movers` (was `logistics`, `api.0022`).
`BULK_BUYERS.is_verified` and the Mover's `is_verified` were dropped
(`businesses.0008`, `logistics.0007`): Verified lives on the Account.

### Database constraints

These are the constraints enforced in the database itself:

- **Value checks** (migrations `farmers.0014`, `api.0020`, `businesses.0007`
  and `logistics.0005`):

  | Constraint | Rule |
  |---|---|
  | `crop_stock_nonnegative`, `crop_price_nonnegative` | `CROPS` stock and price ≥ 0 |
  | `listing_price_nonnegative` | `MARKETPLACE_LISTINGS` price ≥ 0 |
  | `listing_is_active_flag` | `is_active` is 0 or 1 |
  | `listing_deleted_is_inactive` | a Listing with `deleted_at` has `is_active` 0 (`farmers.0027`, mobile-app asks ticket 01) |
  | `user_is_verified_state` | `USERS.is_verified` is 0 (unverified), 1 (verified) or 2 (rejected) |
  | `order_total_nonnegative` | `ORDERS.total_payment` ≥ 0 |
  | `order_item_quantity_positive`, `order_item_price_nonnegative` | `ORDER_ITEMS` quantity > 0 and price ≥ 0 |
  | `reservation_status_valid` | reserved, cancelled or delivered |
  | `order_terms_quantity_positive`, `order_terms_price_nonnegative` | `ORDER_TERMS` quantity > 0, Agreed Price ≥ 0 |
  | `order_terms_status_valid` | one of the ten Order Statuses |
  | `order_terms_accepted_has_pickup_date` | an accepted Order has a Pickup Date |
  | `order_terms_preorder_taken_within_quantity` | 0 ≤ `preorder_taken_kg` ≤ `quantity_kg` |
  | `order_status_change_kind_valid` | `ORDER_STATUS_CHANGES.kind` is `status` or `switched_to_buyer_pickup` (`businesses.0035`) |
  | `rate_band_weight_positive`, `rate_band_fees_nonnegative` | `RATE_CARD_BANDS` weight > 0, fees ≥ 0 |
  | `crop_type_category_supported` | `CROP_TYPES.category` is fruit, vegetable, grain or legume (`farmers.0016`; dropped by `farmers.0024`, where a foreign key to `PRODUCE_CATEGORIES.slug` replaced it) |
  | `reference_price_range_valid` | `REFERENCE_PRICES` low ≥ 0 and high ≥ low (`farmers.0018`) |
  | `regional_season_months_valid`, `regional_season_ranges_whole` | `REGIONAL_CROP_SEASONS` months are 1–12; planting and availability have both ends or neither (`farmers.0019`) |
  | `vehicle_weight_capacity_positive`, `vehicle_volume_capacity_positive` | `VEHICLES` capacities > 0 |
  | `driver_name_present` | `DRIVERS.full_name` not empty |
  | `payment_amount_positive` | `PAYMENTS.amount` > 0 |
  | `payout_amount_not_negative` | `PAYOUTS.amount` ≥ 0 |

  NULL passes every check, because the legacy columns are nullable.

  The checks on `ORDER_TERMS`, `RATE_CARD_BANDS` and the Driver and payments
  tables were created with their new tables. The older checks were added as PostgreSQL **`NOT VALID`** constraints. They apply
  to every new or updated row immediately, but the migration does not scan or
  fail on existing rows. `python manage.py audit_data_integrity` prints
  violation counts and row IDs. `--validate` marks clean checks VALID.
- **Index:** `PHONE_NUMBERS.mobile_number`, used for verification and recovery
  lookups.
- **Indexes for the polls** (performance ticket 06, `api.0033`, built with
  `CREATE INDEX CONCURRENTLY` in a non-atomic migration so chats and
  notifications keep being written during the build):
  `conversation_thread_idx` on `CONVERSATION_MESSAGES (conversation_id, id)`
  (one thread in id order: the `?after=` poll, unread counts, the list's
  latest message) and `notification_newest_idx` on
  `NOTIFICATIONS (user_id, created_at DESC, notification_id DESC)` (a page of
  the inbox newest first with no sort). `notification_inbox_idx (user_id,
  read_at, created_at DESC)` stays for `unread-count/` and `?unread=1`; the
  single-column FK index on `CONVERSATION_MESSAGES.conversation_id` is now
  redundant and kept (drop it later). If a concurrent build fails, PostgreSQL
  leaves an INVALID index and the next `migrate` stops at "already exists":
  `DROP INDEX CONCURRENTLY IF EXISTS <name>;` and deploy again. Undo:
  `python manage.py migrate api 0032`.
- `uq_enumerated_value (type, value)`
- `conversation_pair`, `conversation_ordered_pair`
- `message_block_pair`, `message_block_not_self`
- `buyer_order_request_key (buyer, key)` (shared by v2 and v3 idempotency keys)
- unique `RATE_CARD_BANDS.max_weight_kg`; one `ORDER_TERMS` row per order
- **Partial unique indexes** that make the marketplace rules hold under
  concurrency:

  | Constraint | Rule |
  |---|---|
  | `uq_driver_one_trip_in_progress` | a Driver is on at most one Planned or In-transit Trip that is not removed (`deleted_at` null, `logistics.0012`) |
  | `uq_driver_licence_per_mover` | a licence number once among a Mover's current Drivers |
  | `uq_one_active_delivery_per_order` | at most one unreleased `DELIVERIES` row per Order (one Mover wins) |
  | `uq_one_live_payment_per_order` | at most one pending or succeeded Payment per Order |
  | `uq_one_payout_per_order_and_kind` | one `farmer` and one `delivery_fee` Payout per Order |
  | `uq_gateway_event` | each gateway event (gateway, event id) is stored once |
  | `uq_one_pending_payout_number_change` | one pending Payout number change per Account |

- unique `PAYMENTS.reference_id` and `gateway_reference`,
  `PAYOUTS.reference_id`; one `PAYOUT_ACCOUNTS` row per
  Account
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
- Registration refuses a number another active Account holds (§7). There is
  no database uniqueness rule yet; `audit_data_integrity` reports phone
  numbers shared by more than one active Account, printing only Account ids.

### Migration history

Latest migration per app:

| App | Latest migration |
|---|---|
| shared/api | `0032_user_verification_code_copy` |
| farmers | `0028_soft_deletes` |
| businesses | `0035_order_history_kind_and_strike_times` |
| logistics (package `movers/`) | `0019_strike_given_at_the_action_time` |
| payments | `0005_remove_refunds_and_owed` |

The original tables come from
[database_migrations/20260930_local_dev_schema.sql](../database_migrations/20260930_local_dev_schema.sql).
A fresh database needs that script **before** `migrate`.

**Wiping the server database** (Render → web service → Shell; deletes every
account, Order, Payment and message, and cannot be undone):

```
python manage.py shell -c "from pathlib import Path; from django.db import connection; c = connection.cursor(); c.execute('DROP SCHEMA public CASCADE; CREATE SCHEMA public;'); c.execute(Path('database_migrations/20260930_local_dev_schema.sql').read_text(encoding='utf-8')); print('Database wiped.')"
python manage.py migrate --noinput
python manage.py createsuperuser
```

`migrate` puts back what the migrations seed: the Staff role groups, the
five Produce Categories (fruit, vegetable, grain, legume and nut), the 128
Region III Crop Types with their 131 Crop Aliases (`farmers.0026`, §9), the
Region III provinces, towns and barangays (`api.0013`), the Enumerated
Values and the rate card. Shelf lives Staff typed, Crop Types
and aliases Staff added, Regional Crop Calendar seasons and Reference
Prices are not restored. Files in R2 (photos, documents) are not deleted.

## 18. Throttling and abuse protection

Rate limits for public and credential-checking endpoints are in
[shared/throttles.py](../shared/throttles.py). Two kinds work together:

- **Per IP:** generous, because mobile networks share one IP across many
  people.
- **Per account:** strict, keyed on the `username` or `phone_number` in the
  request body (case-insensitive).

Rates are in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]` and can be overridden
with `THROTTLE_*` environment variables. A limited request gets 429.

| Endpoints | Scopes (default rate) |
|---|---|
| `login/` (all three roles) | `login_ip` (100/h) + `login_account` (10/h per username) |
| `verify-code/` (all roles), farmer `recover/` and `code-requests/` | `code_ip` (60/h) + `code_account` (10/h per phone number or username) |
| Buyer and Mover `code-requests/`, farmer `document-requests/…` (credentials in the body) | `code_ip` (60/h) + `login_account` (10/h) |
| `token/refresh/` (all roles) | `refresh_ip` (600/h) |
| V1 `register/` (all roles) | `register_ip` (20/h) |
| Public map pin lookup | `map_lookup_ip` (300/h) |
| Farmer, Buyer and Mover V2 registration and uploads | 20/h and 60/h per IP (fixed in their views; Mover scopes `movers_register_v2`, `movers_upload_v2`) |
| Farmer V2 document-request upload and submit | 60/h per IP + `login_account` |
| Farmer password and phone change | 10/h per user |
| Farmer photo endpoints | 120/h per user |
| v3 `photo-slot/` and `arrived/` (Movers and Farmers) | `arrival_photo` (120/h per user, one counter for both) |
| Mover `v3/road-matrix/` | `road_matrix` (60/h per user; each new list of stops is a call to a free road router) |
| SMS inbound webhook `/api/sms/inbound/` | `sms_inbound_ip` (600/minute; wrong-token requests count), plus `SMS_TEXTS_PER_HOUR` (30) inbound texts per phone, beyond which texts get no reply |
| Payment gateway webhook | `payment_webhook_ip` (600/minute; Xendit sends from a few addresses, so the rate sits well above its callback and retry volume; wrong-token requests count) |
| Other authenticated domain endpoints (orders, v3 quotes, listings, messaging, trips) | None |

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
  - `FTH_DATABASE_TESTS=1 python manage.py test farmers businesses movers payments shared dashboard tools --keepdb`
    (the variable includes the integration tests)
  - `node --test businesses/test_*.js farmers/test_*.js dashboard/test_*.js movers/test_*.js shared/test_*.js`
  - `python -m ruff check .` and `python -m ruff format --check .`
    (applied migrations are excluded)
- **CI** ([.github/workflows/ci.yml](../.github/workflows/ci.yml)) runs on
  pushes to `main`, `fth-web-v3`, `ui-refresh`, `fth-web-v2` and `super-fth`,
  and on pull requests. Two jobs, each with its own PostgreSQL 17 service:
  - `test` runs everything above, plus a check that production settings
    refuse to start without `SECRET_KEY`;
  - `browser-flows` runs the demo browser check headless: installs
    `tools/demo/requirements.txt`, `python -m playwright install --with-deps
    chromium` and `npm ci`, then `python -m tools.demo --db fth_demo_ci reset`,
    starts `serve` in the background, waits until `/dashboard/login/`
    answers, and runs `flows` (all 21 must pass). On failure it uploads the
    failed flows' screenshots and the server log as the `flow-failures`
    artifact.
  `tools/test_deploy_config.py` checks the triggers and the job's steps.
- **Demo and browser check** ([tools/demo/](../tools/demo/README.md),
  development only). `python -m tools.demo [--db fth_demo…] [--port N]
  reset | serve | states | skip-ahead | screens | flows | audit`. Every
  command refuses unless DEBUG is on, the database host is local and the
  database name starts with `fth_demo` (`tools/demo/safety.py`, tested in
  `tools/demo/test_safety.py`), so `reset` can never drop a developer's own
  database. The demo uses Fake GCash, a road-distance stand-in and the moto
  S3 emulator (one bucket per demo database). Parallel builders each use
  their own `--db fth_demo_t<NN> --port 81<NN>`. The 26 flows (Mover trip to
  arrival, Fake GCash pay and decline, Payouts, cancel-or-collect, report and
  settle, flagged Payment, Close as Unpaid and lift, Farmer expense and
  photo, and five phone checks with touch: the More panel scrolls to both
  ends, Tab never hides the focused item under the bars, the Crop calendar
  fits 360 px, no tab label is cut mid-word, the Staff Columns menu stays
  between the bars sideways) are the UI refresh's browser quality bar; they need Playwright from
  `tools/demo/requirements.txt`, and CI runs them in its `browser-flows`
  job. The flows wait for a condition (the page's network going quiet, a
  dialog closing, the Order's state in the API) rather than fixed sleeps,
  except after Staff form posts; a wait that runs out never fails a flow by
  itself, the check after it does. Waits pause through Playwright
  (`page.wait_for_timeout`), never `time.sleep`: the sync API runs event
  handlers such as the file chooser only during its own calls.
- The shared look (§14) is tested in `shared/test_format.js` (format
  helper), `shared/test_look.js` (accent never overrides the status colours)
  and `shared/test_look.py` (frame tabs and More, icons, the Buyer frame).
- `shared/tests.py` checks that every `{% static %}` file referenced by a
  template exists (the tests' plain static storage does not fail a render on a
  missing file; production's manifest storage would, with a 500).
- `shared/test_static_files.py`: production uses the manifest storage,
  `collectstatic` with it succeeds and pages link hashed names, and
  runserver sends `max-age=0` with DEBUG on (see "Static files" under
  Deployment).
- Seed commands (`seed_users`, `seed_farms`) refuse to run against a non-local
  database host.
- Tests never call OpenRouteService or OSRM: the v3 order tests stub the
  road route at 30 km and 45 minutes, `shared/test_routing.py`,
  `businesses/test_eta.py`, `movers/test_trip_eta.py` and
  `movers/test_route_optimization.py` mock the HTTP call
  (`movers/test_stop_order.py` checks the optimizer on fixed matrices),
  and
  `OSRM_URL` is empty under `manage.py test`. The demo sets
  `ROUTING_PROVIDERS=openrouteservice`, so it only asks its local stand-in.
- Tests never call Xendit or R2 for the new flows: `payments/tests.py` and
  `payments/test_payouts.py` fake the gateway, and the arrival-photo tests
  (`movers/test_trips_v3.py`) fake photo storage. Other v3 suites:
  `businesses/test_completion.py`, `businesses/test_cancellation.py`,
  `movers/test_drivers.py`, `movers/test_open_deliveries.py`,
  `movers/test_open_delivery_filters.py` (with `movers/test_straight_line.py`
  for the straight-line km, no database),
  `businesses/test_browse_filters.py` (the Buyer's `v3/listings/` filters,
  each and combined, with pagination; and the Marketplace page's fields),
  `movers/test_releases.py`, `shared/test_payout_numbers.py`.
  `businesses/test_import_order.py` (no database) imports each Order flow
  module first in a fresh interpreter to catch an import cycle.

## 20. Known gaps and risks

Kept in sync with the backlog. Remove an item here (and log it in the
changelog) when it is fixed.

The architecture walk-through of 2026-12-21 planned fixes for several of
these (one place per Order rule, Order step, New Commitment check, Trip,
Listing, notice and Strike): see `.scratch/architecture-deepening/spec.md`
and its tickets 01–11. Items stay here until those are built. Ticket 01 (one
place per Order rule: `businesses/order_policy.py`, §10) and ticket 02 (one
check for New Commitments: `businesses/new_commitments.py`, §10) are built,
and so is ticket 03 (one place moves an Order from step to step: the Order
lifecycle, `businesses/order_flow.py`, §10), which also closed item 15, and
ticket 06 (one list of who gets told what: `businesses/order_notices.py`,
§12 "Order notices"), which closed the missing SMS kinds of item 7.

1. **Security:**
   - `check --deploy` reports mail.E001 until `EMAIL_HOST` is set on Render.
     It also warns that HSTS subdomains and preload are off, which is
     deliberate until there's a custom domain.
   - **Live Verification Codes are recoverable** (ADR 0011, ticket 45): a
     database leak together with `CODE_ENCRYPTION_KEY` exposes the codes
     that still work (at most 14 days' worth). Keep the key only on Render
     and rotate it if it may have leaked (codes already issued then need
     reissuing). Staff who issue codes can see any working code; each look
     is in the audit log, but nothing limits how often.
2. **Fresh-database setup** depends on raw SQL and is not purely migration-driven.
3. **Data rules on existing rows:** run `audit_data_integrity --validate`
   against production once its counts are zero. Enum duplicates are reported
   only. `gps_coordinates` may contain region names instead of coordinates.
4. **Pagination is opt-in.** Older clients that send no `limit` still get
   full lists.
5. **Cron jobs must be created in Render:**
   `python manage.py run_daily_maintenance` (daily) and
   `python manage.py process_order_deadlines` (every 15 minutes). They are
   written down in render.yaml, which takes effect only once the owner
   adopts the Blueprint (§3 "Deployment (Render)"). Without the
   second, unchosen Deliveries are never flagged, offered to the Buyer or
   cancelled when unanswered, uncollected Buyer Pickups never lapse, and interrupted Payouts are never resent.
   A failed run is now visible (exit code 1, traceback in the logs, ops-safety
   ticket 01), but nothing alerts anyone yet: watch Render's cron history or
   set up Render's failure notifications.
6. **Status columns that no flow keeps up to date:** `ORDERS.order_status`
   (v1/v2 use the reservation status, v3 uses `ORDER_TERMS.status`).
7. **Not built:** a real SMS provider (ADR 0008: SMS is off in production
   until the owner chooses one, capstone tickets 20-21; the `fake` provider
   works in development), push notifications (the channel hook exists), and
   the older `CROP_OPERATING_EXPENSES` has no API. Once a provider is set,
   the `process_order_deadlines` cron job needs `SMS_PROVIDER` and the
   provider's credentials too, since it sends notifications.
   `SMS_MESSAGES` has no retention rule yet. SMS `LIST` can't set a batch
   number, a harvest calendar or Farmer Delivers (use the app), and a
   Confirmation Code's change is checked again only at `YES`. An SMS-only
   Farmer can set an app password only through account recovery, and
   has no way to change SMS kinds by text (STOP/START is deferred).
   Payment reminders and overdue notices have no SMS kind (Buyers), nor
   does the Mover's no-show Strike; the seven Order kinds that had none are
   texted since architecture ticket 06. An Account that saved its own SMS
   `kinds` before ticket 06 doesn't get the new kinds until it ticks them
   (only Buyers who never chose get `delivery.unchosen` by default).
   The Shared pickup nudge (`order.shared_pickup_suggested`, capstone ticket
   28) is sent when an Order is accepted, so an Order that gains nearby
   Farms only when a Delivery is given back or a Pickup Date changes is not
   nudged then. A Farmer who said no (`NOSHARE`, or the toggle) before any
   nearby Farm shipped can still get the nudge once, since only "yes" is
   stored. `HELP` now lists 11 commands in 151 of its 160 characters; more
   commands (ticket 41) will need a shorter HELP or a second page.
8. **Delivery Fees depend on outside routers.** With no key they use the
   public OSRM server, which is fair-use only and may block heavy traffic
   (ADR 0006); a self-hosted OSRM is the way out. ADR 0003 asks for about 20 real routes to
   be checked by hand against Google Maps before Payments go live.
   The Suggested Stop Order (ticket 13) needs a matrix: OpenRouteService's
   free plan allows 59 places, the public OSRM server about 100, and the
   server asks for at most 100, so a bigger Trip keeps the Mover's order. Its
   minutes leave out loading at each Farm, so stop ETAs along it run early.
   The Mover app's road matrix (ticket 32) uses the same free routers: at
   60 requests an hour per Mover Manager and a 7-day cache it stays within
   their limits at pilot volume, but many Movers re-planning at once could
   reach the public OSRM server's fair use; a self-hosted OSRM is the way
   out, as for Delivery Fees.
   A Mover's own stop order (ticket 31) has no minutes along it: its stop
   ETAs are each Order's direct drive, and the Mover website shows it but
   can't edit it (only the app, by `PUT v3/trips/<id>/stops/`).
   The ETA (capstone ticket 02) is the router's free-flow driving time: it
   leaves out loading, traffic and the other stops on a Trip, so it is shown
   only as an estimate. Orders quoted before 2026-12-20 have no travel time
   and show no ETA.
9. **Addresses without a map pin** (capstone ticket 48): a Business, Farm or
   company address may have none (registered without one, Staff's Register
   a Farmer, which has no map, or older rows). Delivery Fees, listing and
   Mover distance filters wait for it, with a clear 400. A Mover with saved
   distance filters but no pin gets no Ready Load notifications that need
   them. A pin can only be added, not changed, through `map-pins/`; an
   older address whose place is not in the Region III catalogue can't take
   one until Staff correct the address. The local simulator has no skip.
   Nothing reminds a Farmer again after the one `map_pin.missing`
   notification, apart from the portal banner and the listing refusal.
10. **Payments are sandbox-only and unverified against Xendit.** The field
    names of e-wallet charges and Payouts (v2; Xendit also has a newer v3
    Payouts API), and of their webhooks, follow Xendit's documentation but
    have never been called. Check them in the sandbox. `PAYMENTS_LIVE_MODE` stays off until the legal opinion
    (ticket 16).
11. **Phone uniqueness** is checked at registration only, with no database
    rule until `audit_data_integrity` reports no shared numbers.
12. **Deprecated names still served:** the `/api/logistics/` prefix and the
    `business_name` key in Mover responses. Remove them once the mobile app
    uses `/api/movers/` and `mover_name`.
13. **Trips check weight only (decided, ticket 33).** v1 and v3 Trips ignore
    the Vehicle's volume cap, which is information only; Orders carry no
    volume. The one weight rule is `movers/vehicle_fit.fits` (architecture
    ticket 04), so a volume rule would go beside it. Revisit (give each Crop a volume per kg) if Movers report full
    vehicles below their weight cap.
14. **Day boundaries are Manila days (done 2026-12-18).** `TIME_ZONE` was
    UTC, so every day boundary turned over at 08:00 Philippine time and,
    between 00:00 and 08:00, the growth photo refused the browser's today
    and the unchosen-Delivery offer came late. `TIME_ZONE` is now
    `Asia/Manila`: lapses and Pickup Date checks turn over at Manila
    midnight (see Settings).
15. **No import left inside a function (done 2026-12-21, architecture
    ticket 03).** `businesses/orders_v3.py` imported
    `movers.releases.choose_after_unchosen` inside
    `OrderV3UnchosenChoiceView.post`; the Buyer's answer is now the Order
    lifecycle's (`order_flow.choose_after_unchosen`), imported at the top.
16. **Conversations aren't linked to Orders.** A conversation is per pair of
    users. The Messages screen names an Order only when the conversation was
    opened from one on that page, or when the latest message mentions
    "Order #N" (ticket 07). A per-Order link needs its own server ticket.
17. **A Mover can't call the Buyer or the Farmer from the website.** A
    Mover's Delivery data (`v3/deliveries/`) has the addresses but no phone
    numbers, so only Drivers' numbers are tap-to-call (ticket 11). Adding
    them needs its own server ticket.
18. ~~**Mover Strikes have no Strike Review.**~~ Fixed by architecture
    ticket 07 (2026-12-21): Movers ask for a Strike Review like Buyers, and
    one Strike module (`businesses/strikes.py`) serves both parties.
19. **Open Delivery distance-from filters measure in Python** (capstone
    ticket 09): pins are strings, so `max_km_to_pickup` and
    `max_km_from_dropoff` read each remaining Open Delivery's pins (one
    Business lookup per Delivery) after the database filters. Fine at pilot
    volume; numeric latitude and longitude columns would let the database
    do it. A Mover registered before V2 may have no company pin. Movers
    can't edit their company address and no Staff screen edits it yet, so
    such a Mover gets a 400 for those two filters until the pin is added by
    hand.
20. **Region III only, and Farmer V1 registration unchecked.** Every V2
    registration and `v2/farms/` refuse addresses outside the Region III
    catalogue (Delimitation 1; capstone ticket 22), so a Farmer in a
    neighbouring area the catalogue does not cover cannot register alone.
    Staff-assisted registration (capstone ticket 19) is their way in: it
    skips the catalogue check, and Staff confirm the area. The catalogue can
    grow later. Farmer V1 `register/` (legacy) still stores
    addresses unchecked.
21. **Farmer analytics use two days** (capstone tickets 04 and 26). Kg sold
    and revenue count on the completion day, Order counts and estimates on
    the proposal day, so a month's `orders_by_status.completed` is not the
    number of Orders behind its revenue; the answer's `counted_on` and the
    card's hint say which is which. A Completed Order without `completed_at`
    (completed before it was recorded) counts on its proposal day. Analytics
    are summed in Python per request, fine for one Farmer's Orders; a Farmer
    with many thousands would need it in SQL.
22. **The Buyer's selection is not saved** (capstone ticket 07). It lives
    in the open page; reloading or signing out empties it (a proposal whose
    outcome was unknown is still kept for Retry). Proposing it is all or
    nothing, so one sold-out item stops the rest until it is removed.
23. **Two Buyer browse filters work in Python** (capstone ticket 06).
    `min_kg` reads each remaining Preorder Listing's committed Preorders
    (one query each) and `freshness=fresh` each remaining harvest, after the
    database filters. Fine at pilot volume; at scale, annotate the Preorder
    room and store the Freshness level's change day. Province and town match
    the address text, so an address stored before the Region III check
    (Farmer V1, item 20) with another spelling is not found by them. Search
    has no server parameter: the web searches the page it was sent.
24. **Consolidation Groups are worked out per request** (capstone ticket
    10, ADR 0009). Each request reads every Open Delivery and its Business
    address; the Buyer's Order list works them out once per page, and only
    when the page holds an Order still open (performance ticket 05), a
    single Order once per request. Fine at pilot volume; a busy region would want
    the areas denormalised. Grouping is by province and town names as typed
    (case and spaces ignored), so "City of San Fernando" and "San Fernando"
    differ until addresses come from the Region III catalogue everywhere.
    The groups list ignores the Mover's saved filters.
25. **Ready Loads are announced on events, not on a schedule** (capstone
    ticket 11): accepting a Mover-carried Order, giving a Delivery back and
    a Staff threshold change. Each announcement works out every group and
    checks every Mover's saved filters (a query per Mover per Ready Load),
    after the commit, so a failure is logged and the Ready Load waits for
    the next event. A Mover who saves new filters is not told of Ready
    Loads already standing until something changes. The 1,000 kg default
    is a starting value for Staff to tune.
26. **Group pooling is worked out per Order** (capstone ticket 12): each
    Farmer v3 Order in a list reads the nearby shipping Orders and their
    Business addresses. Fine for one Farmer's few Accepted Orders. It
    counts Farms by the pickup's town name as typed (case and spaces
    ignored), like Consolidation Groups.
27. **Staff monitoring pages work out groups per request** (capstone ticket
    14): the Consolidation page computes every current group as Movers'
    GET does, and computes Preorder room per Preorder Listing on the
    Listings page (one query each, 50 a page at most). Fine at pilot scale.
28. **Crop calendars left on an old Farm address (ops step, capstone ticket
    30).** Before ticket 30, editing a Farm's address gave the Farm a new
    address row and left its crop calendars on the old one, so a Farm whose
    old address had no map pin could not be ordered from. New edits move the
    calendars. Rows edited before need a one-off repair after the deploy:
    `python manage.py repair_calendar_pickup_addresses --dry-run` (counts
    calendars and Farms only, no names), then `--apply` (one transaction,
    audited per calendar). It moves a calendar of an active Farm whose pickup
    address is a Farm address (`address_type` `farm`) that is not its Farm's
    current one; a calendar with none, or with another kind of address, is
    left alone. Remove this item once it has run on production.
29. **Freshness still sends `best_before`** (capstone ticket 23). It is the
    day after `good_until`, deprecated and kept only for mobile apps built
    before ticket 23. Remove it once the apps read `good_until`.
    `farmers.freshness.best_before_for` is likewise an old name for
    `expires_at_for`.
30. **Unsending reaches the other person only on a reload** (capstone ticket
    36). Messages come by an `after=` cursor, so a message unsent after the
    other person fetched it stays on their screen until they reload the
    conversation from `after=0` (the web portal does on every open). Unsent
    messages' images stay in R2 for Staff, like every message image; there
    is no retention limit on unsent text either. A mock buyer still answers
    a message unsent within its 10-second wait.
31. **Produce Categories: what a retired or renamed one leaves** (capstone
    ticket 25). A key is made from the first name and never changes, so
    after a rename the key can read differently from the name ("vegetable"
    for "Gulay"), and a new category cannot reuse a key that is taken. A
    retired category's Listings already up stay on the Marketplace, but
    Buyers can no longer filter by it. Apps that still hard-code the four
    categories group a Staff-added one nowhere until they read
    `category_name` and `v3/produce-categories/`. The refusal for a crop
    type with no category still names "fresh fruits, vegetables, grains and
    legumes" (paper Delimitation 3), whatever Staff added. Nothing stops
    Staff adding a category the paper excludes (processed food, livestock);
    the page says fresh produce only.
32. **The suggested shelf life covers few crops** (capstone ticket 24).
    Room-temperature figures exist for 6 crops (pechay, kangkong, eggplant,
    mango, banana, garlic) from single trials, mostly one cultivar and one
    season, some from 1997; 8 more show cold storage only. Tomato's
    Philippine room-temperature figure is left out because the scanned
    paper is not legible enough, okra's because it is an uncited claim in a
    review, and calamansi's and onion's because no primary source was
    opened. Acedo 1997 gives mango and banana identical figures, which may
    be a printing error (the row says so). Mushrooms and grains have no row.
    A crop type is matched only by its exact name or a Crop Alias, so
    "Carabao mango" matches but "Mango (Carabao)" does not until Staff add
    the alias. Figures are cited, not copied; NAST's and ACIAR's licence
    terms were not checked with them.
33. **Vehicle fit is by weight only, per request** (capstone ticket 34):
    `fits_vehicles` and `fits_my_vehicles` read the Mover's Vehicles once
    per request and compare kg with each weight cap; volume, body type and
    refrigeration are not considered, and a Vehicle on a Trip still counts.
    A Ready Load check with a saved `fits_my_vehicles` adds a query per
    Mover per Ready Load. Fine at pilot volume.
34. **Ratings are not fully built until tickets 40-41** (capstone ticket
    37; comment approval and Rating Reviews came with ticket 39, see 35).
    There are no Ratings Due (nothing
    holds a New Commitment while Ratings are owed) and no rating by text: the
    SMS-only Farmer's text asks for a Rating they can't give yet. Averages
    are worked out per request (two queries a page; one per Order detail
    for the Mover), and Consolidation Groups don't carry averages. A
    Mover's Ratings are kept on its Manager's Account, so a Mover whose
    Manager changes keeps its Ratings only if the Account stays the same.
35. **The Staff SMS tester lets its holder act as any Farmer by text**
    (capstone ticket 29). While `SMS_PROVIDER=fake`, anyone granted
    `api.test_sms` can text as any phone and read every Confirmation Code,
    so a Farmer's Listings and Orders can be changed in their name: the
    server must be a test server, and the permission granted sparingly.
    Every use is audited, and the tester is gone (404) once a real provider
    is set. `FAKE_SMS_TEXTS` keeps a day of full fake texts, codes included;
    rows are pruned only when the fake provider sends, so after switching to
    a real provider up to a day of old test texts stay until someone deletes
    them (they are unreadable through the app by then).
36. **Push is built but off until ticket 38** (capstone ticket 35, ADR
    0010). Nothing is pushed in production until the owner's Firebase
    service account is set (`cryptography`, which signs the token, is in
    requirements.txt). The real FCM answers were
    checked against Google's documentation only, never a live project.
    Pushes go out in the request after commit, one HTTP call per phone (5 s
    timeout each), with no queue or retry: a push FCM refused for a
    passing reason is not sent again. The access token is kept per gunicorn
    worker. iOS needs the APNs key uploaded in Firebase. Push has no
    per-kind choice: every notification is pushed, or none.
37. **Rating moderation is by hand and in one queue** (capstone ticket 39).
    Every comment waits for a Staff member with
    `businesses.moderate_ratings`; until one is granted it, no comment is
    shown to anyone but its writer. There is no filter for abusive words,
    and Staff can't hide an approved comment except through a Rating Review
    the person rated asks for. Rating Reviews have no time limit. The
    writer of a removed comment or of removed stars is not told. SMS-only
    Farmers are not texted when their comment is not shown or a review is
    decided (`rating.*` kinds are app only), and can't ask for a Rating
    Review by text. Low averages are worked out on every Staff page load for
    Staff with the permission (one grouped query); fine at pilot volume.
    Ticket 40 has since added Ratings Due (gap 35).
38. **New Commitments are gated by their operations, and the list is
    kept by hand** (capstone ticket 40, architecture ticket 02). Every New
    Commitment's operation asks `new_commitments.gate` in its transaction,
    so every screen and SMS Command that reaches it is gated; a new
    operation that commits someone to something new must name itself in
    `COMMITMENTS` and call `gate`, or it is not gated (the trip planners, the
    v1/v2 Order view and the Listing pricing and calendar views still hold
    their operation in the view until the Trip and Listing modules, tickets
    04 and 05). A Mover with Ratings Due cannot plan a Trip for Deliveries
    it chose before day 3 until it rates or skips (owner's choice: planning
    a new Trip is a New Commitment). Field validation answers before the
    gate, and an idempotent replay of a proposal already made is answered
    with its Order even while due. `due()` is worked out on each New
    Commitment (one query when nothing is due; a group choice asks once per
    Delivery as well). The portal's "Later" is remembered per browser
    session, not per sign-in. Reminders are looked up by `data.order_id` in
    `NOTIFICATIONS`, with no index on it; the query is per Order on day 3 to
    7, so fine at pilot volume.
39. **By text, the Listing commands also ask the gate before their code**
    (capstone ticket 41, architecture ticket 02). `LIST`, `STOCK` and
    `PRICE` call `refuse_if_waiting` before sending a Confirmation Code, and
    their `YES` actions get the gate's refusal from the Listing operations
    themselves (`command_refused`); a new SMS Command for a New Commitment
    is gated at `YES` by its operation, but texts a code first unless it
    asks `refuse_if_waiting` too. A malformed `LIST` still gets its usage
    text (the parser answers before the gate). A refusal other than Ratings
    Due (none reaches a Farmer today) would be texted as `reply.not_done`
    with its message. `RATE` gives stars only: comments are given in the app
    or portal. A skipped Order can still be rated by text until it is
    revealed, as through the API (`answer()` changes any hidden answer). The
    text a day goes only to SMS-only Accounts with the `rating.due` kind on;
    Farmers with the app and SMS on get only the day-3 `rating.due`, at most
    one a day, so on a day two Orders reach day 3 they are texted about one.
    The day mark (`rating_texted_on`) is set before the Text is sent, so a
    provider failure means no Ratings Due text that day, and one the next.
40. **Proposed Crop Types are hidden by convention, not by the database**
    (capstone ticket 43). `CropType.objects` still returns every row: new
    code that lists crop types must use `.approved()` or
    `.visible_to(farmer)`, or it shows other Farmers' proposals.
    Proposing is by the app only (not by SMS). Expenses belong to a
    Listing, so a Crop of a waiting crop type has none until it is listed.
    Two Farmers may propose the same new name; Staff approve one and match
    the other. A decision is final (no undo); a matched proposal's row
    stays, with no Crops, for the Farmer's history. The queue is only on
    the Crop types page (not in Needs attention). Approving or matching
    does not recompute the Freshness of a harvest already recorded.
41. **The Region III seed is a starting list** (capstone ticket 44,
    `farmers.0026`). It covers crops PSA reports at 1 tonne or more a year
    in Region III (2023–2025); a crop a Farmer grows below that, or one PSA
    does not report (Pao Galiang, Alubihod), is missing until Staff add it.
    97 of the 128 have no shelf life, so their Harvests show no Freshness
    until Staff fill one in. The aliases are Tagalog and common names from
    the research; no Kapampangan names are seeded. Variety names (saba,
    lakatan, carabao, piko) are aliases of one Crop Type, so a Farmer
    texting `LIST saba …` lists Banana. On a database that already has two
    Crop Types of one name (case ignored), the aliases go to the older one
    and every empty shelf life of that name is filled. The migration runs
    once: Crop Types or aliases Staff later delete are not put back, and a
    later change to the list needs a new migration.
42. **The Listing module covers posting, changing, taking down and deleting
    only** (architecture ticket 05; deleting from mobile-app asks ticket 01). A Listing's schedule
    (`PATCH listings/<id>/calendar/`) and markup (`PATCH .../pricing/`)
    still live in their views, which ask the New Commitment gate
    themselves; neither has an SMS Command, so no rule of theirs is written
    twice. A price or stock of 0 is taken, as before (only a negative one is
    refused). The codes are not on the wire: the app's 400 and 404 bodies
    and the SMS replies are as before the module, except that a Farm's pin
    lost between `LIST` and `YES` now gets `reply.farm_no_pin` too (it got
    `reply.not_done` with the API message).
43. **Putting a Listing back on sale by text waits while Ratings Due**
    (architecture tickets 08 and 12). `OFF <listing>` hides a Listing and
    `ON <listing>` shows it again, through the same `listings.change` as
    the app. Taking down never waits (Q20), but putting back on sale is a
    change like any other, so it is a New Commitment, in the app (403
    `ratings_pending`) and by text (the rate prompt) alike. GLOSSARY: New
    Commitment names it since ticket 12. Fixed in ticket 12: `STOCK` on a
    hidden Listing no longer says "for sale".
44. **A deleted Listing can't be brought back** (mobile-app asks ticket 01).
    `DELETE listings/<id>/` has no undo in the app or the dashboard: to sell
    the Crop again the Farmer posts a new Listing of it. The row is kept
    (soft delete) because its Orders protect it, and Staff see it on the
    Listings page as Deleted. The Staff simulator's Farmer API does not send
    `DELETE` (it allows GET, POST and PATCH), so Staff can't delete a
    Listing from there. A Crop once listed keeps its crop type even when all
    its Listings are deleted, as before.

45. **A Farmer's profile names them to any signed-in Buyer** (mobile-app-asks
    tickets 03, 04). `GET /api/businesses/farmers/<id>/` gives every verified
    Buyer the Farmer's first and last name; the owner chose this on
    2026-12-23 and GLOSSARY: Party name now says so. Its `listings` are
    not paginated. Of the codes beside the matched words, `map_pin_invalid`
    is reserved: `has_pin` answers an unreadable pin as `map_pin_missing`
    before the router is asked, so no Delivery Fee refusal carries it today.

46. **What a deleted Farmer leaves behind** (soft deletes ticket 01). Staff
    "Delete Farmer" keeps the Account, so its username stays taken (a hard
    delete freed it), and its open Code Requests stay in the Code Requests
    queue and its count: Staff can reject them, but no code is issued.
    Every Staff list and count of Farmers, Buyers and Movers leaves deleted
    Accounts out (soft deletes ticket 02, §13). Their Orders carry on and
    keep their names. There is no
    undo in the dashboard. Past main photos (`PAST_PHOTOS`) and deleted
    growth photos and expense lines are stored but shown on no page yet.
    `purge_rejected_documents` still erases rejected documents (the
    owner's privacy call), and so do the other places listed in
    `shared/test_no_hard_deletes.py` (Staff settings tables, tokens, seed
    and demo tools). Unblocking and a Delivery leaving its Trip keep their
    history (`MESSAGE_BLOCK_HISTORY`, `TRIP_MANIFEST_HISTORY`, soft deletes
    ticket 02), shown on no page yet.
47. **What a Block hides is worked out on every request** (business blocks
    tickets 01-02): nothing is stored, so an unblock shows everything at
    once, but Ready Loads are announced only on the usual events (§11):
    unblocking doesn't announce a Ready Load the Mover may now choose; they
    hear of it at the next event and see it in the groups list at once. A
    block counts between the two Accounts only: a Mover is blocked through
    its Manager's Account (`Mover.user`), never its Drivers. An Open
    Delivery whose Farmer or Buyer has blocked every Mover goes unchosen and
    takes the usual path (the 48-hour Staff alert, then the Buyer's choice on
    the Pickup Date). Staff pages, Django admin, shared pickup, group
    pooling counts and the Buyer's `consolidated_with` ignore blocks.
