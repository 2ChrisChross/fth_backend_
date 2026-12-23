# 02: Unblocking and leaving a Trip keep their history

**Source:** soft-deletes 01's builder found two more hard deletes outside that ticket; the owner's rule (2026-12-24): "we never delete anything. Everything is just a soft delete". Owner, later: "Continue on working while I'm gone and do as much work as possible without my help".

**Status:** ready-for-agent

**Blocked by:** none

| Where | Today |
|---|---|
| `shared/conversations.py` unblock (`DELETE conversations/<id>/block/`) | `MessageBlock` row deleted |
| `movers/trips.py` `leave_trip` (a not-yet-picked-up Delivery taken off its Trip, e.g. on release) | `TripManifest` row deleted |

## What to build
- Lowest-risk form, so no existing query changes: before deleting the live row, copy it into a history table (`MESSAGE_BLOCK_HISTORY`: blocker, blocked, blocked_at, unblocked_at; `TRIP_MANIFEST_HISTORY`: trip, order, its stop position and whatever else the row holds, added_at if known, left_at, and why if known), in the same transaction. The live tables keep meaning "blocked now" / "on the Trip now".
- Update `shared/test_no_hard_deletes.py`'s allowlist reasons for these two: "live link only; history kept in ...".
- Staff: show nothing new yet unless cheap (a line on the Trip's Staff page is fine); note in ARCHITECTURE.
- Also audit: soft-deletes 01 noted that Staff reports counting Farmers without `dashboard/services.farmer_users()` may still count deleted Accounts. Find every Staff count/list of Farmers (and Buyers, Movers: check how their deletion works) and make deleted Accounts leave them consistently, with tests.

## Tests
Test-first at the HTTP routes: answers unchanged; the history row written with the right times; blocking again after unblocking works; re-adding a Delivery to a Trip after it left works; the Staff counts.

## Docs
docs/ARCHITECTURE.md, docs/CHANGELOG.md, dashboard/ADMIN_GUIDE.md if Staff see anything new.

## Comments
