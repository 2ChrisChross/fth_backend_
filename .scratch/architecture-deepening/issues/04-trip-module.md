# 04: Tidy up Trips: one Trip module (candidate D)

**Source:** Architecture review of 2026-12-21 (candidate D), decisions Q24–Q27 in `../spec.md`.

**Status:** ready-for-agent

**Blocked by:** 03 (Trip progress moves into the lifecycle)

## Problem

Trip planning lives in two view bodies, `movers/trips_v3.py:74-136` and `movers/operations.py:540-610`, each with its own weight-cap check; `movers/vehicle_fit.fits` says it is "the same test a Trip passes" but neither view calls it. Trip rules can only be tested over HTTP. Today the three checks agree (at or under the cap; deleted Vehicles refused) but are three copies.

## What to build

- One weight rule, `vehicle_fit` (weight only, ARCHITECTURE §20 item 13) used by planning, adding to a Trip and the "Fits your …" hints (Q24).
- One Trip module plans a Trip (the Driver and Vehicle are the Mover's own; the Deliveries are this Mover's, not picked up, not on a Trip; the load fits) and follows its Deliveries (Q25).
- Both routes keep working as thin fronts: `/api/movers/v3/trips/` and the old `/api/movers/trips/` (Q26; retiring it is ticket 09).
- Coded refusals with today's English and HTTP 400: `over_weight`, `not_your_delivery`, `already_on_trip`, `carrier_not_yours` (Q27).
- Keep ADR 0007 (Suggested Stop Order).

## Tests

- Trip module tests without HTTP: plan, refuse each code, fit at exactly the cap.
- One HTTP test per route that it renders the module's answers as today.

## Checklist

- [ ] One fit rule used everywhere
- [ ] Trip module; both views thin
- [ ] Coded refusals, same text and status
- [ ] Tests at the agreed seams
- [ ] Docs: API_GUIDE, farmers/MOBILE_API_CHANGELOG.md (codes, add-only), docs/ARCHITECTURE.md, docs/CHANGELOG.md

## Comments
