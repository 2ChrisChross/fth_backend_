# 11: Mover trips/ without per-Trip queries

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong", and later "Continue on working while I'm gone and do as much work as possible without my help". Measurements: `../survey.md`.

**Status:** resolved (branch perf-11)

**Blocked by:** none

## Problem
Survey 1.7: Mover `trips/` makes 2 queries per Trip for every Trip ever (103 queries / 100 ms for 47 Trips): `movers/operations.py` `trip_data` calls `trip.deliveries.exists()` and a manifests query per Trip, from `TripsView.get`.

## What to build
- Prefetch the manifests (with what `trip_data` reads) and the deliveries, or an `Exists` annotation, on the list queryset; `trip_data` uses them when present and keeps its single-Trip behaviour otherwise. Same answers, same order.
- Risk: wrong stop order or ETA on a Trip card; the safety net covers stop order and every field.

## Tests
Before changing code, a test that records the full JSON answer of each affected route on a rich fixture and asserts it identical after, plus a query-count test whose ceiling does not grow with the number of rows (run it red first). One commit per ticket.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md.

## Comments

2026-12-24 (built on branch `perf-11`, from `f3c3d2c`):

- `movers.operations.with_trip_data(trips)` adds `has_deliveries` (`Exists` over every Delivery row pointing at the Trip, released ones too, as `trip.deliveries.exists()` counted) and prefetches the manifests into `listed_stops`, ordered and joined by the new `stop_manifests` (drop-off sequence, then manifest id; `select_related("order__terms")`), the one place the stop query lives. `trip_data` and `trip_stops` use them when present and query as before otherwise, so the planning (`POST trips/`, `POST v3/trips/`), reordering, optimize and status (`PATCH trips/<id>/`) answers take the old path. Only `TripsView.get` uses the new loader. `leave_trip` untouched.
- Safety net: `movers/test_trip_list_answers.py`. Fixture per round: v1 Planned (with the Mover's ETA), In transit, Completed; an old Trip with no Driver, no planner and no stops; v3 Planned with a suggested order, with the Mover's pickup and drop-off order (and ETA), with the pickup order only, suggested after planning; v3 In transit suggested (clock-time stop ETAs, estimated Trip ETA) and Mover's with one arrived; v3 Completed; a Planned Trip a Delivery was released from; a Trip every Delivery left (removed, not listed); old data with a released Delivery still pointing at its Trip; the rival Mover's Trip. Each listed Trip equals `trip_data` of that Trip loaded alone; `FTH_TRIPS_SNAPSHOT` records every answer met (31 planning, step and release answers and 8 lists/pages, ids, user ids in `planned_by`, order ids in `pickup_order_ids` and times numbered): recorded on the unchanged code (stable over two runs), identical after.
- Query test red first on the old code: `[81, 10, 12, 82, 5] != [29, 10, 12, 30, 5]` (13 → 39 Trips; `trips/`, `?limit=3`, `?limit=4&offset=2`, `?limit=100`, rival). After: `[4, 5, 5, 5]` and 4 for the rival, at 13 and at 39 Trips.
- Measured (test client, Windows + local Postgres, 39 Trips, median of 30): `trips/` 81 queries / 73 ms → 4 / 10 ms; `trips/?limit=20` 40 → 11 ms. The list still returns every Trip ever without `limit` (survey 5.2, ticket 10).
- If another branch soft-deletes manifests (instead of `leave_trip`'s delete), its filter belongs in `stop_manifests` so the list and the single Trip stay the same.
