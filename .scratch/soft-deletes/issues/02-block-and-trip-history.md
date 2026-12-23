# 02: Unblocking and leaving a Trip keep their history

**Source:** soft-deletes 01's builder found two more hard deletes outside that ticket; the owner's rule (2026-12-24): "we never delete anything. Everything is just a soft delete". Owner, later: "Continue on working while I'm gone and do as much work as possible without my help".

**Status:** resolved (branch soft-deletes-02)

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

**2026-12-24, built on branch `soft-deletes-02`.** Decisions where the ticket
left a choice (each the one closest to today's behaviour):

- Unblocking: the person's own `MESSAGE_BLOCKS` row is locked, copied to
  `MESSAGE_BLOCK_HISTORY` (blocker, blocked, `blocked_at` = the block's
  `created_at`, `unblocked_at`) and then removed, all in the view's existing
  transaction. Unblocking with no block of your own keeps nothing and
  answers as before; the other person's block is untouched, as before.
  The change is only in `ConversationBlockView.delete`.
- Leaving a Trip: `leave_trip` locks the `TRIP_MANIFESTS` row, copies it to
  `TRIP_MANIFEST_HISTORY` (the live row's id, Trip, Order, drop-off and
  pickup places and minutes, `added_at`, `left_at`, `why`) and then removes
  it, before the suggestion is cleared, so the pickup places and minutes
  kept are those the Trip had. `left_at` is the release time
  (`Delivery.released_at`).
- `added_at`: the live table had no time, and a Trip has no creation time,
  so `TRIP_MANIFESTS` got a nullable `added_at`, set when the Trip is
  planned (`_save_trip`, v1 and v3). Rows from before stay empty, and so
  does their history's `added_at`.
- `why`: `given_back` (the Mover gave it back, late or not), `no_show`
  (Staff recorded a no-show), `order_ended` (its Order ended: withdrawn,
  or cancelled; `release_delivery`). Passed down through
  `mark_released(delivery, now, why)`; `movers/releases.py` and
  `movers/deliveries.py` say which. `order_flow` is unchanged.
- History rows' foreign keys mirror the live rows' (`CASCADE` to the
  Accounts for blocks; `SET_NULL` to Trip and Order), so seed tools that
  erase their own seeded Accounts keep working; real Accounts are only
  ever soft-deleted.
- Staff: nothing shows the history (there is no Staff Trip page; the
  Order's Staff page already shows "Given back"). Noted in ARCHITECTURE
  §11, §12 and §20 item 46.
- Staff counts audit: the Farmers list, its search, chips and the Reports
  card already used `farmer_users()`. Buyers and Movers had no Staff
  delete, and an Account is deleted only by `USERS.deleted_at`; a Business
  or Mover row may also be removed (`date_time_deleted`). Before: the
  Buyers list and Reports card counted every Business (removed ones and
  deleted Accounts too); the Movers list and card left out removed Movers
  but not deleted Mover Managers, and the Vehicles card counted those
  Movers' Vehicles. Now `buyer_businesses()` and `mover_companies()`
  (dashboard/services.py) leave out both, for the lists, their searches
  and chips, and the Reports cards; the Vehicles card counts the Vehicles
  of the Movers listed. A Business or Mover with no Account on record
  stays, as before. Left as they were: the Buyer and Mover pages still
  open by id (nothing links there from the lists any more; the Farmer page
  answers 404 since ticket 01), the Code Requests queue (ticket 01 kept a
  deleted Account's requests there), the simulator (already filtered), and
  Order, Strike and payout pages, which name people on Orders rather than
  list or count them.
- Guard: `shared/test_no_hard_deletes.py` keeps both `.delete(` calls,
  now "live link only; history kept in MESSAGE_BLOCK_HISTORY" /
  "... TRIP_MANIFEST_HISTORY".
- Migrations `api.0034_message_block_history` and
  `logistics.0020_trip_manifest_history` (depends on `api.0033`, not
  0034); if a parallel ticket also adds `logistics.0020` or `api.0034`,
  renumber or add a merge migration when merging.
