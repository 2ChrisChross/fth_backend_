# Architecture and change history

New here? Start with [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md), a guided tour
with recipes for common changes.

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) describes how the whole system is
built and is kept current with every change. [docs/CHANGELOG.md](docs/CHANGELOG.md)
records each change: what changed, why, which migrations, and the API impact.
[GLOSSARY.md](GLOSSARY.md) defines the domain terms (Mover, Order, Delivery
Fee, Rate Card, …) and [docs/adr/](docs/adr/) records design decisions.

# Local setup and tests

Create a git-ignored `.env` file in the repo root with your local values:

```
DEBUG=true
POSTGRES_PASSWORD=...
```

`DEBUG` defaults to off. With it off, `SECRET_KEY` must be set or the app
refuses to start.

Run the tests:

```
python manage.py prepare_test_database        # once, or after schema changes
FTH_DATABASE_TESTS=1 python manage.py test farmers businesses movers payments shared dashboard tools --keepdb
```

After pulling new code, run `python manage.py migrate` on your local database
as well.

To see the portals with demo accounts, or to run the browser check (page
screenshots and 26 scripted flows), use the development-only demo tools: see
[tools/demo/README.md](tools/demo/README.md).

On Render (the deploy is also written down as a Render Blueprint in
[render.yaml](render.yaml): build, pre-deploy `migrate`, start and both cron
jobs. It holds no values and is not connected yet; before connecting it, fill
in the `OWNER` items and follow "Adopting the Blueprint" in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) §3, so Render updates the
existing services instead of creating second ones):

- schedule `python manage.py run_daily_maintenance` as a daily cron job;
- schedule `python manage.py process_order_deadlines` **every 15 minutes**.
  It flags unchosen Open Deliveries and offers their Buyers a choice, lapses
  Buyer Pickups not collected within 3 days after their Pickup Date, and sends (or resends) Payouts. Without
  it none of these happen;
- set `SECRET_KEY`, `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`;
- Delivery Fees use the public OSRM server with no setup. Optionally set
  `OPENROUTESERVICE_API_KEY` (free at openrouteservice.org) to ask
  OpenRouteService first, and `OSRM_URL` for a self-hosted OSRM (ADR 0006).
- set `CODE_ENCRYPTION_KEY` (a Fernet key: `python -c "from cryptography.fernet
  import Fernet; print(Fernet.generate_key().decode())"`) so Staff who issue
  Verification Codes can see a code again and print its letter while it
  works (ADR 0011); without it a code is shown once. Optionally set
  `CODE_LETTER_CONTACT_PHONE`, `CODE_LETTER_CONTACT_EMAIL` and
  `CODE_LETTER_CONTACT_ADDRESS` for the help lines on the letter.

Payments (Xendit, GCash) are configured with these environment variables:

| Variable | Default | What it does |
|---|---|---|
| `XENDIT_SECRET_KEY` | empty | Xendit secret key. Use a **test** key (`xnd_development_…`). Without it, paying returns 503 and Payouts wait. |
| `XENDIT_CALLBACK_TOKEN` | empty | The "Verification token" from Xendit Dashboard → Settings → Webhooks. Without it every webhook is refused. |
| `XENDIT_API_URL` | `https://api.xendit.co` | Xendit API base URL |
| `PAYMENTS_GATEWAY` | `xendit` | `fake` uses **Fake GCash** for development: no Xendit key, no money moves, and Buyers pay on a local page with a QR code to scan with a phone. Only works with `DEBUG=true`. |
| `PAYMENTS_LIVE_MODE` | off | `true` allows a live (non-test) key. **Leave it off** until the legal opinion (ticket 16); with it off, live keys are refused and no real money moves. |
| `PAYMENT_RETURN_URL` | the Buyer web dashboard | Where Xendit sends the Buyer after paying; `?payment=success` or `failed` and `&order=<id>` are appended |
| `STAFF_ALERT_EMAILS` | empty | Comma-separated Staff addresses emailed about Open Deliveries no Mover has chosen for 48 hours. Empty: dashboard only. |

In the Xendit dashboard, register the webhook URL
`https://<your host>/api/payments/xendit/webhook/` for e-wallet and Payout
callbacks. ⚠ The Xendit field names have not been checked against Xendit
yet: try a charge and a Payout in the sandbox before go-live.

# API documentation

[API_GUIDE.md](API_GUIDE.md) is the single complete API reference: every
endpoint for farmers, buyers, Movers (`/api/movers/`; `/api/logistics/` is a
deprecated alias), the payments webhook, conversations, notifications and the web pages, with auth, request fields, responses and errors. Mobile-facing
changes are listed in [farmers/MOBILE_API_CHANGELOG.md](farmers/MOBILE_API_CHANGELOG.md).

# Farmer registration preview

The farmer registration test page is available at
`/users/frontend_access/farmers/`. Address fields use the Region III dropdowns
and a confirmed map pin (same picker as the staff simulator), and "Validate
details" checks both addresses server-side. It does not create accounts, upload
documents, or connect to Cloudflare R2; document uploads are disabled.

The map tiles, fonts, library and pin lookup are served publicly under
`/users/frontend_access/farmers/map/` (no login, no rate limiting yet). They
need the same local setup as the simulator (`npm ci` and
`python manage.py prepare_simulator_assets`, about 490 MB of tile data).

# Dashboard reference filters

Run Django migrations before using the updated dashboard (`python manage.py
migrate`). Migration `api.0013_region3_localities` creates and populates
province, city/municipality, and barangay reference tables from the frozen
PSGC 2026-Q2 snapshot. Angeles and Olongapo are independent cities grouped
geographically with Pampanga and Zambales respectively. The migration does
not modify existing addresses or crop types; its data snapshot must remain
unchanged so fresh installations are reproducible. Make future catalogue
updates in a new migration.

Farmers, Bulk Buyers, and farm-detail filters offer catalogue localities plus
values already stored in addresses. Select a province and city/municipality to
narrow the next list; without JavaScript, clear dependent selections and press
Search after changing a parent. Matching is case-insensitive but otherwise
exact, so legacy spellings remain separate choices. Crop choices come from
existing crop types, identify duplicate names by ID, and match active crops
exactly. Older bookmarked filters with partial names or crop names must be
selected again. This migration does not import the separate review-only crop
seed.

## Simulator on Render

The simulator changes real records in the configured database. Staff with
dashboard-management permission can select a farmer and access or edit their
records without that farmer's password, including unverified farmers. Review
staff permissions before enabling it: superusers and staff with
`manage_dashboard_records` can use it (staff with no group have no dashboard
access). Keep `DEBUG=False` and take a verified database backup.

The live simulator is **off by default**, independently of `DEBUG`. To enable
it, set `ENABLE_LIVE_SIMULATOR=true` in Render and redeploy. Set it to `false`
or remove it and redeploy to disable it. `ENABLE_LOCAL_SIMULATOR` still enables
the original local-only mode and does not allow access through a proxy or to
a remote database.

The map uses MapLibre and locally served OpenStreetMap Shortbread tiles. Append
these commands to the existing Render build command, after dependency
installation, and ensure failures stop the build:

```sh
npm ci && python manage.py prepare_simulator_assets
```

The preparation command downloads the
[BBBike Philippines Shortbread archive](https://data.bbbike.org/osm/mbtiles/region/asia/philippines/)
and validates its MBTiles database. It may download roughly 374 MB and needs
around 900 MB of temporary disk while extracting; the installed tiles occupy
roughly 490 MB. Actual sizes change as the source is updated. Builds fail
explicitly if the assets cannot be downloaded or validated. The assets live in
the build filesystem, not Git; future builds must prepare them again when they
are absent. Map data is OpenStreetMap contributors' data under the Open Database
License; the map displays the attribution.

Web registration postal codes come from the kon2raya24/ph-postal dataset, which
is derived from GeoNames postal codes (CC BY 4.0, https://www.geonames.org/).
`dashboard/static/dashboard/region3_postal_codes.json` covers 124 of the 130
Region III cities; the other six (Carranglan, General Mamerto Natividad,
Science City of Muñoz, Talugtug, Angeles City, Olongapo City) must be entered
manually and are checked only for a 4-digit format.

After deployment, sign in as an authorized dashboard manager and click the
Farmers, Bulk Buyers, or Movers page title to open its simulator. The banner
identifies live-database mode. Farmer simulator access is logged without
passwords or request bodies.

## Staff SMS tester on Render (test servers only)

Until a real SMS provider is chosen (ADR 0008), a test server can run with
`SMS_PROVIDER=fake`: nothing is sent to a phone. Staff granted
`api.test_sms` (in no group; grant it in Django admin under the user's
permissions) then get the **SMS tester** page (`/dashboard/sms-tester/`):
they text the server as any phone and read the replies, Confirmation Codes
included.

**Warning: while it is on, a tester can act as any Farmer by text**, posting
Listings, answering proposals and confirming changes in that Farmer's name.
Use it only on a test server with test Accounts, and grant the permission to
as few Staff as possible. Every use is in the audit log (`SMS_TESTER_TEXTED`,
`SMS_TESTER_READ`). The tester answers 404 as soon as `SMS_PROVIDER` names a
real provider or is empty; `DEBUG` does not matter.

## Optional mock buyer messaging

Mock buyers are disabled by default. After backing up the database, reviewing
the migration plan and applying migrations, set `ENABLE_MOCK_BUYERS=true` in
the application environment and restart or redeploy. On Windows PowerShell,
set `$env:ENABLE_MOCK_BUYERS = "true"` in the same shell before starting Django.
On Render, add the variable in the service Environment and redeploy. Remove
the variable or set it to `false` and restart to disable the feature.

The farmer dashboard's Messages tab can create and delete private mock buyers.
These are real test rows in the configured database. Deletion permanently
removes the mock buyer's conversations, reports and image objects. Replies
occur only while the dashboard remains open; see
[API_GUIDE.md](API_GUIDE.md#mock-buyers-feature-flag) for the API, cleanup,
timing and rate-limiting limitations. Test in staging before production.
