---
name: fth-review
description: Review a diff or branch in the Farm to Home backend against project-specific risks (role scoping, auth defaults, locking, enum handling, R2, audit, migrations, mobile compatibility, docs). Use before committing or opening a PR, or when asked to review changes.
---

# Project review checklist

Run `git diff` (or `git diff main...HEAD` for a branch) and check every changed
file against the list below. Report only real problems, each with a
`file:line` and a concrete failure scenario. Rank them by severity.

## Access control

- [ ] Every new view sets `authentication_classes` **and** `permission_classes`.
      DRF's defaults are Session/Basic auth and `AllowAny`.
- [ ] Role enforcement uses the right authentication class (Farmer, Buyer or
      Logistics). Nothing trusts a `user_id` or role from the request body.
- [ ] Queries are scoped to the caller (farm owner, buyer, company). Another
      user's object returns 404.
- [ ] Staff views use `dashboard_permission_required` with the narrowest
      codename. Remember that ungrouped staff and superusers pass every check.
- [ ] Public endpoints that check credentials or codes are throttled, and don't
      reveal whether an account exists.

## Data integrity

- [ ] Stock, money and status changes use `transaction.atomic()` and
      `select_for_update()`, in a consistent lock order.
- [ ] `Decimal` is used for money and kg, never `float`. Values are rounded
      half-up to 0.01.
- [ ] Soft-deleted rows (`deleted_at`, `date_time_deleted`) are excluded.
- [ ] Enum values are resolved through `resolve_enum_order_id` or `enum_rows`,
      not hard-coded.
- [ ] Reservation status, not `ORDERS.order_status`, is treated as the source of
      truth.

## Uploads and secrets

- [ ] R2: tokens are checked against the purpose and user, `verify_upload` runs
      before the copy, the database stores keys rather than URLs, cleanup runs
      on failure, and view URLs are issued only after a permission check.
- [ ] No secrets, codes or passwords appear in logs, audit values, responses or
      the repo. A plaintext verification code is returned once, with `no-store`.

## Audit

- [ ] Staff actions call `log_staff_audit_change`. New code does not use the
      silent `_log_audit_change`.

## Migrations and compatibility

- [ ] `makemigrations --check` is clean. No applied migration was edited.
      Constraints on existing data come with a plan for checking violations.
- [ ] V1 mobile endpoints are unchanged. Breaking changes go under `v2/` and
      are recorded in `farmers/MOBILE_API_CHANGELOG.md`.

## Frontend portals

- [ ] Event handlers are attached at load time, not inside other handlers.
- [ ] POSTs to Django views send CSRF. Tokens stay in `sessionStorage`.
- [ ] User content is rendered with `textContent`, not `innerHTML`.

## Docs and tests

- [ ] Tests cover the auth, scoping and error paths.
- [ ] `docs/ARCHITECTURE.md` and `docs/CHANGELOG.md` are updated
      (`fth-update-docs`), as are the API docs if endpoints changed.
