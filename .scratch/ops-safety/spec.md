# Operational safety fixes

Source: the in-depth architecture review of 2026-12-18 (roadmap "Now"; risk register 1, 3, 6, 8). Owner chose to do these before any refactoring.

## Problem
The system's correctness depends on a 15-minute job that stops at its first error and is invisible when it fails; there is no logging configuration or real health check; Staff with no group get every permission; CI ignores the working branch and the browser flows run only by hand; the deploy (build, migrate, collectstatic, both cron jobs) exists only in Render's settings.

## Decisions
- Staff access: **deny by default** (owner, 2026-12-18). A Staff account with no group gets no dashboard permission; superusers keep everything. A management command lists active Staff with no group so they can be put in groups before deploying. ADMIN_GUIDE and ARCHITECTURE change "the configured policy" wording.
- Xendit sandbox verification is out of scope for now: it needs the owner's test keys (a later human-run wizard).
- No new paid service (no Sentry etc.) without the owner's say: logging goes to stdout/stderr (Render collects it), with error emails to Staff/admins only where settings already provide addresses.

## Tickets
01 deadline job and observability · 02 Staff deny-by-default and token rotation · 03 CI and deploy as code. They touch different files and can run in parallel.
