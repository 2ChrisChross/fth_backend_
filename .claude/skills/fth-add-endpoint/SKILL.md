---
name: fth-add-endpoint
description: Add or change a JSON API endpoint in the Farm to Home backend (farmers, businesses/buyers, logistics, conversations) following the project's auth, scoping, locking, throttling, testing and documentation conventions.
---

# Add or change an API endpoint

## 1. Pick the right place

| Audience | Routes | Views |
|---|---|---|
| Farmer | `farmers/api_urls.py` (`/api/farmers/`) | `farmers/marketplace.py` (domain); `views.py` (V1 account); `views_v2.py`, `profile_v2.py`, `photos_v2.py` (V2) |
| Bulk buyer | `businesses/api_urls.py` (`/api/businesses/`) | `businesses/commerce.py`; `registration_v2.py` |
| Logistics | `logistics/api_urls.py` (`/api/logistics/`) | `logistics/operations.py` |
| All roles | `shared/conversation_urls.py` (`conversation_patterns(auth)`) | `shared/conversations.py` |
| Staff | `dashboard/urls.py` (HTML), or `farmers/api_urls.py` `admin/…` (session JSON) | `dashboard/*` |

- **Never break V1 endpoints that the mobile app uses.** Put new behaviour under
  `v2/…` instead.
- `farmers/urls.py`, `businesses/urls.py` and `logistics/urls.py` are empty
  placeholders. Don't add routes there.

## 2. Authentication and permissions (always explicit)

There is no `REST_FRAMEWORK` settings block, so DRF's defaults (Session + Basic
auth, `AllowAny`) apply to anything you leave unset. Always set both:

- **Farmer:** subclass `FarmerView` in `farmers/marketplace.py`. It uses
  `FarmerJWTAuthentication` + `IsAuthenticated`.
- **Buyer:** `BuyerAuthentication` + `IsAuthenticated` (`shared/account_api.py`).
- **Logistics:** `LogisticsAuthentication` + `IsAuthenticated`.
- **Public endpoint:** `@authentication_classes([])` + `@permission_classes([AllowAny])`.
- **Staff JSON:** `SessionAuthentication` + a permission class from
  `farmers/permissions.py`.
- **Staff HTML:** `dashboard_permission_required("farmers.<codename>")`. New
  codenames go in `FarmerCodeRequest.Meta.permissions`, and need a data
  migration that assigns them to groups.

Tokens carry no role claim; the authentication class enforces the role. Never
trust a role or user ID sent in the request body.

## 3. Scoping, consistency and safety

- **Scope every query to the caller:**
  - farmer: `farm__user=request.user`
  - buyer: `buyer=request.user`
  - logistics: `company_for(request.user)`

  Return 404 rather than 403 for resources the caller doesn't own.
- **Respect soft deletes** (`deleted_at__isnull=True`, `date_time_deleted`).
  Don't hard-delete domain rows.
- **Stock, status or money changes:** use `transaction.atomic()` and
  `select_for_update()`, locking in this order: buyer user → listing → crop
  (see `businesses/commerce.py`). Use `Decimal` with `ROUND_HALF_UP` to 0.01.
- **Write requests a client may retry:** accept an idempotency key (see the
  `OrderRequest` pattern).
- **Staff state changes:** write an audit entry with `log_staff_audit_change`.
  Don't use the legacy `_log_audit_change`, which hides failures.
- **Enum values:** resolve them with `resolve_enum_order_id` or `enum_rows`.
  Never hard-code ordering numbers.
- **Public endpoints and expensive endpoints** (login, codes, lookups, uploads)
  need a throttle class with an explicit `scope` and `rate`. See
  `farmers/views_v2.py`.
- **Endpoints that check codes or accounts** must not reveal whether an account
  exists. Follow `code-requests/` (always 202) and `verify-code/` (always
  200 `{valid}`).
- **File uploads:** use the `fth-r2-upload` skill.
- **List endpoints:** bound the result size. The API currently has no
  pagination, so agree on any response-shape change before adding it.

## 4. Tests

- Add tests next to the code, in `<app>/tests.py` or `<app>/test_<feature>.py`.
- Cover:
  - the happy path;
  - an unauthenticated request (401);
  - the wrong role;
  - another user's resource (404);
  - validation errors;
  - concurrent or idempotent cases where relevant.
- Then run the `fth-verify` skill.

## 5. Docs

- Update the endpoint's entry in `API_GUIDE.md`, the single complete API
  reference (auth, throttle, request table, response, errors).
- Mobile-facing farmer changes also go in `farmers/MOBILE_API_CHANGELOG.md`.
- Run the `fth-update-docs` skill (ARCHITECTURE.md §5, the domain section,
  §18 throttles, CHANGELOG).
