# 01: The deadline job fails safe and visible; logging and a real health check

**What to build:** `process_order_deadlines` runs every sweep even when one fails (payment reminders, overdue flags, unchosen alerts/offers/auto-cancel, lapses, Payouts), logs the failure with its traceback, prints a summary, and exits non-zero if any sweep failed, so Render marks the run failed. `run_daily_maintenance` keeps its current behaviour (already isolated) but logs the same way. The project gets a `LOGGING` configuration (console handler, sensible levels, the app loggers that already exist; no secrets or PII in log lines). The health endpoint checks the database (and the cache table) and returns 503 when they fail, without exposing details.

**Blocked by:** None (can start immediately).

**Status:** resolved (merged in cd45c15)

- [x] A failure in any sweep no longer stops the later sweeps; each failure is logged with a traceback; exit code non-zero if any failed
- [x] `LOGGING` configured; existing `getLogger` users and the notification/gateway failure logs actually reach stdout/stderr
- [x] Health check: 200 with a minimal body when DB + cache work, 503 otherwise; no internals in the response; still unauthenticated and cheap
- [x] Tests for each of the above (a sweep that raises, exit code, health check up/down)
- [x] ARCHITECTURE (runtime/operations, §20 register) and CHANGELOG updated; ADMIN_GUIDE says what a failed cron run means and where to look

## Follow-ups found while building (not done here)
- A single Order that raises inside a sweep still stops the rest of that sweep (isolation is per sweep, not per Order).
- `ADMINS` is unset, so Django sends no error emails; nothing alerts anyone when a cron run fails — check Render's cron run history, or add an alert.
