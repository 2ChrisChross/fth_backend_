# 04: Tidy up Trips: one Trip module (candidate D)

**Source:** Architecture review of 2026-12-21 (candidate D), decisions Q24–Q27 in `../spec.md`.

**Status:** resolved (branch arch-04-trip-module)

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

- [x] One fit rule used everywhere
- [x] Trip module; both views thin
- [x] Coded refusals, same text and status
- [x] Tests at the agreed seams
- [x] Docs: API_GUIDE, farmers/MOBILE_API_CHANGELOG.md (codes, add-only), docs/ARCHITECTURE.md, docs/CHANGELOG.md

## Comments

### 2026-12-22 — built (branch arch-04-trip-module)

Built as specified: `movers/trips.py` is the Trip module. `plan_trip` (v3,
with the optional Suggested Stop Order after the transaction, ADR 0007
unchanged) and `plan_v1_trip` each ask the gate (`PLAN_TRIP`), lock the
Carrier (`lock_carrier` moved in; `CarrierBusy` gone), check the
Deliveries, hold the load to `vehicle_fit.fits` and save the Trip, at the
action's `now`. Trip progress (`advance_trip`, `advance_trip_of`,
`leave_trip`, `mark_released`) moved in from `movers/trip_progress.py`
(gone, not re-exported; `order_flow`, `deliveries`, `releases` and the
import-layer test now name `movers.trips`). Both views read the request
into a `TripPlan`, take `now` once and render `refusal_body`. Tests:
`movers/test_trips.py` (module without HTTP, v3 and v1; one HTTP test per
route), `movers/test_portal_config.js` (the portal leaves `code` out of the
words it shows). Decisions the spec didn't settle, each the option closest
to today:

- **`carrier_not_yours` stays 404**, not 400: Q27 says "same English, HTTP
  400", but today a Driver or Vehicle that isn't the Mover's (or was
  removed) is a 404 `{"detail": "No Driver matches the given query."}` (or
  `No Vehicle …`) and the tests and API guide rely on it. Add-only, like
  Q23: same status and English, `code` added. The three Delivery and weight
  refusals were already 400 and stay so.
- **A fifth code, `carrier_busy`** (409, "Driver/Vehicle has an active
  trip."), so every refusal of the planner carries one. Add-only.
- **Messages stay per route:** v3's Delivery refusal is the Order policy's
  `NOT_FOR_A_TRIP` and v1's "Orders are not available to this company.",
  for both `not_your_delivery` and `already_on_trip`, as each route said for
  both before; the weight messages differ per route as before. Only `code`
  tells them apart.
- **Which code when several Orders fail:** checks run carrier, then "all
  found" (`not_your_delivery`), then "none on a Trip" (`already_on_trip`),
  then (v3) the policy's `add_to_trip` (`not_your_delivery`), then weight.
  A picked-up Delivery is on a Trip, so it is `already_on_trip`.
- **v1 keeps its notice** (`notify_trip`, text unchanged) inside the
  transaction, and its second "still Reserved" read under the locks.
- **The v1 hand status change** (`PATCH trips/<id>/`) stays in
  `operations.py`: the ticket names the planning routes, and ticket 09
  retires v1 Trips.
- **The portals' `flatten`** (businesses/static/businesses/portal.js, used
  by the Buyer and Mover portals) now leaves a string `code` out of the
  error words it shows; without it the Mover portal would have shown "…
  weight cap. over_weight". It also stops ticket 02's 409 codes showing in
  the Buyer portal. A field named `code` (a list of messages) is still
  shown.
- The planners take `now` for the gate's Ratings Due and the policy;
  `DELIVERY_TRIPS` has no timestamp of its own.
