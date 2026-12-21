# Farm to Home backend: a guided walkthrough

This is the tour to read before you change the code yourself. It tells you
where things live, how one request travels through the system, and how to
make the changes you are most likely to need, step by step.

For the full reference, see:

- [ARCHITECTURE.md](ARCHITECTURE.md): how everything is built, section by section.
- [../API_GUIDE.md](../API_GUIDE.md): every endpoint, with request and response.
- [CHANGELOG.md](CHANGELOG.md): what changed, when, and why.

---

## 1. The system in one paragraph

One Django project (`fth_backend/`) serves three kinds of users: **Farmers**
who list crops, **Buyers** who order them, and **Mover Managers** whose
**Movers** deliver them. Each role has its own JSON API (`/api/farmers/`,
`/api/businesses/`, `/api/movers/`), used by the mobile app and by a small
web portal per role. (`/api/logistics/` is a deprecated alias of
`/api/movers/` for older clients.) [GLOSSARY.md](../GLOSSARY.md) defines
the domain words used here. **Staff** use a separate server-rendered dashboard to
review registrations, mail verification codes and manage records. Buyers pay
through GCash via Xendit (sandbox only for now), and Farm to Home pays
Farmers and Movers out of each Payment. Data lives in PostgreSQL; uploaded
files live in Cloudflare R2; the app runs on Render.

## 2. Where things live

| Folder | What is in it | Open it when you… |
|---|---|---|
| `fth_backend/` | `settings.py` (all configuration), `urls.py` (top-level routes) | add an env var, mount a new app or portal |
| `shared/` (app label **`api`**) | Users, addresses, phones, documents, audit logs, orders, conversations, notifications, the Buyer/Mover account API, Verification Code helpers (`verification_codes.py`), road distance (`routing.py`), Payout numbers (`payout_numbers.py`), the deprecated-API middleware, pagination, throttles, phone helpers | touch anything used by more than one role |
| `farmers/` | Farmer API, farms, crops, listings, Crop Stages (`crop_stages.py`), pricing, v3 Orders on the Farmer's side (`orders_v3.py`: accept, decline, Picked Up and Arrived when the Farmer carries it), R2 helper (`r2.py`), tokens (`tokens.py`), farmer web portal | change farmer features, uploads or tokens |
| `businesses/` | Buyer API, marketplace and v1/v2 orders (`commerce.py`), v3 Orders (`order_flow.py`, `orders_v3.py`), completion (`completion.py`), cancellation (`cancellation.py`), arrival photos (`arrival_photos.py`), Delivery Fees and the Rate Card (`delivery_fees.py`), the `process_order_deadlines` command, buyer web portal | change buying or orders |
| `movers/` (app label **`logistics`**) | Mover API, vehicles, Drivers, v1 deliveries and trips (`operations.py`), Open Deliveries (`open_deliveries.py`), v3 Trip views (`trips_v3.py`), the Trip module that plans v1 and v3 Trips and follows their Deliveries (`trips.py`), releases and Strikes (`releases.py`), Mover web portal | change delivery features |
| `payments/` | Payments and Payouts (no refunds); `xendit.py` is the only file that knows Xendit; `views.py` has `pay/` and the webhook | change how money moves, or the gateway |
| `dashboard/` | Staff dashboard pages and permissions, the Rate Card (`rate_card.py`), Payout Numbers (`payout_numbers.py`), Payouts (`payouts.py`) and Marketplace Orders (`marketplace_orders.py`) pages | change what staff can see or do |
| `docs/` | Architecture, changelog, this walkthrough | after every change |
| `database_migrations/` | The original raw SQL schema | set up a brand-new database |
| `.agents/skills/` | General engineering skills for coding agents (specs, tickets, triage, TDD, review), set up through `AGENTS.md` and `docs/agents/` | ask an agent to plan, ticket or review work |

Inside each app the file names repeat:

| File | Holds |
|---|---|
| `api_urls.py` | The app's JSON routes, mounted at `/api/<app>/` |
| `views.py`, `*_v2.py`, `commerce.py`, `operations.py`, `marketplace.py`, `orders_v3.py`, `open_deliveries.py`, `trips_v3.py` | Endpoint code |
| `serializers.py` | Input validation (DRF serializers) |
| `models.py` + `migrations/` | Database tables |
| `web_urls.py`, `web_views.py`, `templates/`, `static/` | The web portal |
| `test_*.py`, `tests.py` | Tests |

## 3. Follow one request: a buyer reserves crops

Tracing one real request shows every layer once.

1. The buyer app sends `POST /api/businesses/v2/orders/` with a Bearer token.
2. **Routing:** `fth_backend/urls.py` sends `api/businesses/` to
   `businesses/api_urls.py`, which maps `v2/orders/` to `OrdersV2View` in
   `businesses/commerce.py`.
3. **Authentication:** the view declares `BuyerAuthentication`
   (`shared/account_api.py`). It decodes the JWT, loads the user, and checks
   the role is `Bulk_Buyer`, the account is verified and not deleted, and the
   token's `password_version` matches the current password. Any failure → 401.
4. **Validation:** `OrderV2InputSerializer` checks `listing_id`,
   `quantity_kg`, `idempotency_key` and the optional fields. Bad input → 400
   with field errors.
5. **Business logic, inside one transaction (`transaction.atomic()`):**
   - looks up an earlier request with the same idempotency key (safe retries);
   - **locks** the listing and the crop row (`select_for_update`) so two
     buyers cannot reserve the same stock at once;
   - checks stock, creates `Order`, `OrderItem`, `OrderReservation` and, if a
     Mover was chosen, a `DeliveryAssignment`;
   - subtracts the stock;
   - calls `notify_order_placed(...)`, which stores notifications for the
     farmer and the Mover Manager.
6. **After commit:** the notification channels run (email if configured).
7. **Response:** `order_data(order)` builds the JSON; the view returns 201.

Almost every endpoint follows this shape: **route → authentication class →
serializer → atomic block with locks → audit/notify → JSON**.

The newer v3 Orders (`/api/businesses/v3/orders/`) keep that shape but move
the middle into one module: the views in `orders_v3.py` validate input and
call `businesses/order_flow.py` (`propose`, `accept`, `decline`, `withdraw`,
`mark_paid`, `mark_picked_up`, `mark_arrived`), which
locks rows, changes the Order Status, writes `ORDER_STATUS_CHANGES` and
notifies. `completion.py` and `cancellation.py` build on it. Change Order
rules there, nowhere else.

Money follows one more rule: **write the row, commit, then call the
gateway.** `payments/payouts.py` creates a Payout inside the business
transaction and sends it with
`transaction.on_commit`; each attempt's reference is the gateway's
idempotency key, so a resend never pays twice. Lock the Order first, then the
Payment, Delivery or Trip.

## 4. Five ideas that explain most of the code

1. **One user table, three roles.** Farmers, Buyers and Mover Managers
   are all rows in `USERS` (`shared.models.User`); `role` is an enum number
   (`Farmer`, `Bulk_Buyer`, `Mover_Manager`).
   Staff are ordinary Django `auth.User` accounts, a separate system.
2. **Enums live in a table.** Roles, body types, document types and so on are
   rows in `ENUMERATED_VALUES`. Code turns a name into its number with
   `resolve_enum_order_id(type, name)` and lists options with
   `enum_rows(type)`. Never hard-code the numbers.
3. **Accounts are verified by mailed codes.** Registration creates an
   unverified user and a review request. Staff approve it in the dashboard,
   issue a code and mark it mailed; the user types the code into
   `verify-code/`. Only verified accounts can sign in.
4. **Files go straight to R2.** The server hands out a presigned upload URL,
   the client uploads directly, then submits a signed token; the server checks
   and copies the file. The database stores the object key, never a URL.
5. **Deny by default.** DRF's defaults require authentication with no
   authentication classes, so a view that forgets to declare its classes
   rejects everyone. Public endpoints explicitly set
   `authentication_classes([])`, `AllowAny` and a throttle.

## 5. Your local setup

1. Create `.env` in the repo root (git-ignored):

   ```
   DEBUG=true
   POSTGRES_PASSWORD=your-local-password
   ```

2. Run the server: `python manage.py runserver`, then open
   - `http://127.0.0.1:8000/users/frontend_access/farmers/` (farmer portal)
   - `…/businesses/` (buyer portal), `…/movers/` (Mover portal)
   - `http://127.0.0.1:8000/dashboard/` (staff; create a staff user with
     `python manage.py createsuperuser`)

3. Run the checks before every commit:

   ```
   ruff check . && ruff format --check .
   python manage.py check
   python manage.py makemigrations --check --dry-run
   python manage.py prepare_test_database      # once, or after schema changes
   FTH_DATABASE_TESTS=1 python manage.py test farmers businesses movers payments shared dashboard --keepdb
   node --test farmers/test_*.js dashboard/test_*.js movers/test_*.js
   ```

   The same steps run on GitHub Actions for every push (`.github/workflows/ci.yml`).

## 6. Recipes for common changes

Each recipe ends the same way: **run the checks, update the docs**
(ARCHITECTURE.md, CHANGELOG.md, and API_GUIDE.md if an endpoint changed),
then commit.

### Add a field to an existing endpoint

1. Add the field to the model in `models.py` if it is stored.
2. `python manage.py makemigrations <app>` (the shared app's label is `api`).
   Read the generated file before keeping it.
3. Add it to the input serializer (with `max_length`, `required` and so on).
4. Add it to the function that builds the JSON response (for example
   `order_data`, `listing_data`, `trip_data`, or `terms_data` for v3 Orders).
5. Add a test that sends and reads the field.
6. Update the endpoint's entry in `API_GUIDE.md`; if the mobile app is
   affected, add a note to `farmers/MOBILE_API_CHANGELOG.md`.

### Add a new endpoint

Follow these steps:

1. Write the view in the app's endpoint module. Subclass the role's base view
   (`BuyerView`, `FarmerView`, `MoverView`) or declare
   `authentication_classes`/`permission_classes` yourself.
2. **Scope every query to the caller** (`filter(user=request.user)` or the
   caller's Mover). Return 404, not 403, for other users' records.
3. Wrap writes in `transaction.atomic()` and lock rows you read and then
   change (`select_for_update()`).
4. Add the route to `api_urls.py`.
5. Tests: success, validation error, another user's record (404), wrong role
   (401).

### Send a new notification

1. Add a kind to `Kind` in `shared/notifications.py`
   (for example `LISTING_EXPIRING = "listing.expiring"`).
2. Inside the transaction that makes the change, call
   `notify(user, Kind.LISTING_EXPIRING, "Title", "Body", {"listing_id": id})`.
   Pass `email=True` only for things the user might otherwise miss.
3. Add the kind to the table in ARCHITECTURE.md §12 and in API_GUIDE.md's
   Notifications section. If the web portals should jump to a view when it is
   clicked, add the prefix to the `routes` of the dashboard template's
   `notifications.html` include.

### Add SMS or push notifications

1. Copy `LogChannel` in `shared/notifications.py` into a new class whose
   `send(notification, email)` calls your provider.
2. Set `NOTIFICATION_CHANNELS=shared.notifications.EmailChannel,yourmodule.YourChannel`
   on Render. Nothing else changes; a failing channel is logged and does not
   break requests.

### Add a document type to registration

1. Add it to `DOCUMENT_TYPES` in the app's `registration_v2.py` (businesses
   or movers) or the farmer equivalent.
2. Make sure an `ENUMERATED_VALUES` row exists for it (type
   `document_type`); add a data migration if not.
3. Add the file input to the web portal template (movers reads them from
   `web_views.DOCUMENTS`).
4. Tests and API_GUIDE.md. The mobile app must also send the new file.

### Change a model safely on live data

The rules that matter most:

- New columns on big tables should be nullable or have a default.
- New CHECK constraints on existing tables are added `NOT VALID` (see
  `api.0020`), then checked with `python manage.py audit_data_integrity`, and
  validated with `--validate` once the counts are zero.
- Never run migrations or tests against the Render database from your
  machine.

## 7. Day-to-day operations

| Task | How |
|---|---|
| Deploy | Push to the branch Render deploys; Render builds; run `python manage.py migrate` |
| Daily housekeeping | Render cron: `python manage.py run_daily_maintenance` (document retention, expired tokens) |
| Order deadlines | Render cron **every 15 minutes**: `python manage.py process_order_deadlines` (flags unchosen Deliveries, lapses Buyer Pickups not collected within 3 days after their Pickup Date, sends and resends Payouts) |
| Change Delivery Fee rates | Dashboard → Rate Card (needs `businesses.manage_rate_card`) |
| Approve a Payout number change | Dashboard → Payout Numbers (needs `api.review_payout_number_changes`) |
| Retry a failed Payout | Dashboard → Payouts (needs `payments.manage_payouts`) |
| Settle a reported problem, cancel an Order, sort out a flagged Payment, record a no-show | Dashboard → Marketplace Orders (needs `businesses.manage_orders`) |
| Check stored files work | `python manage.py check_r2` |
| Check data quality | `python manage.py audit_data_integrity` |
| Fix old phone formats | `python manage.py normalize_phone_numbers` (dry run), then `--apply` |
| Review new accounts | Dashboard → verification requests: approve → issue code → mark mailed |
| Raise a rate limit | Set `THROTTLE_LOGIN_IP=200/hour` (and similar) on Render |

### Still to do on Render (from this round of work)

1. Set `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`.
2. Set `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`,
   `DEFAULT_FROM_EMAIL` so notification emails are sent.
3. Run `python manage.py migrate`.
4. Create the daily cron job for `run_daily_maintenance`, and a cron job
   every 15 minutes for `process_order_deadlines`.
5. Delivery Fees use the public OSRM server with no setup. Set
   `OPENROUTESERVICE_API_KEY` to ask OpenRouteService first (ADR 0006).
6. Set `XENDIT_SECRET_KEY` (a test key) and `XENDIT_CALLBACK_TOKEN`, register
   `https://<host>/api/payments/xendit/webhook/` in the Xendit dashboard, and
   check a charge and a Payout in the sandbox (the Xendit field
   names are unverified). Leave `PAYMENTS_LIVE_MODE` off. Optionally set
   `STAFF_ALERT_EMAILS`.
7. Grant the Payout Numbers, Payouts and Marketplace Orders permissions to
   the staff who need them.
8. Run `audit_data_integrity`, fix what it reports (including phone numbers
   shared by several Accounts), then `audit_data_integrity --validate`.
9. Optionally `normalize_phone_numbers --apply`.

## 8. Where to look when something breaks

| Symptom | First place to look |
|---|---|
| 401 on every call | Wrong prefix for the role, expired access token (refresh it), the password changed, or the account is not verified |
| 429 | Rate limit; see API_GUIDE.md "Rate limits" and the `THROTTLE_*` settings |
| 503 on uploads | R2 environment variables missing; run `check_r2` |
| 503 "Road distance is not configured" on v3 quotes | No road-distance source: `OSRM_URL` empty and `OPENROUTESERVICE_API_KEY` not set, or `ROUTING_PROVIDERS` names neither |
| 503 "Road distance is unavailable right now" | Every source is down or refusing; the log has a warning per source |
| Unchosen Deliveries are never flagged or offered to the Buyer, Payouts stay "Sending" | The `process_order_deadlines` cron job is not running |
| 503 on `pay/`, Payouts stay pending | `XENDIT_SECRET_KEY` missing, or a live key without `PAYMENTS_LIVE_MODE` |
| Orders stay Arrived (or Picked Up) after the Buyer paid | The Xendit webhook is not registered, or `XENDIT_CALLBACK_TOKEN` does not match (the webhook answers 401) |
| `Deprecation: true` header on responses | The client still calls `/api/logistics/`; move it to `/api/movers/` |
| App won't start: "SECRET_KEY must be set" | `DEBUG` is off and `SECRET_KEY` is unset; add `DEBUG=true` to `.env` locally |
| Tests fail with missing legacy tables | Run `python manage.py prepare_test_database`, then use `--keepdb` |
| No emails arrive | `EMAIL_HOST` not set (emails go to the console), or the user has no email address |
| A change works locally but not on Render | Did `migrate` run? Is the env var set on Render? |

## 9. Open decisions

These need your call; nothing has been changed for them yet.

- **Ungrouped staff** currently get full dashboard access. Decide whether new
  staff should get nothing until they are put in a group.
- **Logging:** there is no `LOGGING` configuration, so errors go only to
  Render's default output. Decide where logs should go.
- **Known quirks** listed at the end of API_GUIDE.md (for example the unused
  `order_status`, the farmer `PATCH me/` password change without the current
  password, trips that ignore volume).
- **Payments go-live:** turning on `PAYMENTS_LIVE_MODE` waits for the legal
  opinion (ticket 16) and a sandbox check of the Xendit field names.
- **Day boundaries:** `TIME_ZONE` is Asia/Manila, so Pickup Date rules and
  lapses start each day at midnight Philippine time.
