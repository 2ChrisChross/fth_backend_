# 09: Retire the old Trip address

**Source:** Architecture walk-through of 2026-12-21, Q26 in `../spec.md`: noted as a possible later ticket, not part of the planned work.

**Status:** needs-triage

**Blocked by:** 04

`/api/movers/trips/` (v1) is kept as a thin front after ticket 04. Ask the mobile developers whether they use `v3/trips/` only; if so, retire v1 with a notice in farmers/MOBILE_API_CHANGELOG.md.

## Comments
