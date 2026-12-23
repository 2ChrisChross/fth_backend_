# 11: Mover trips/ without per-Trip queries

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong", and later "Continue on working while I'm gone and do as much work as possible without my help". Measurements: `../survey.md`.

**Status:** ready-for-agent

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
