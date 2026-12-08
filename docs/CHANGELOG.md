# Changelog

All notable changes to the Farm to Home backend. Newest first.
[ARCHITECTURE.md](ARCHITECTURE.md) describes the current state; this file
records how the system got there.

**Last commit documented:** `a8a6b81` (2026-12-07).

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

### 2026-12-08 — Architecture documentation started
**What:** Added `docs/ARCHITECTURE.md`, a full description of the current
system, and this changelog, rebuilt from the git history.
**Migrations:** none. **API impact:** none.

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
