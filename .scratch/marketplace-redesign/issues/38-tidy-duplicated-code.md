# 38: Tidy the duplicated code

**What to build:** These are judgement calls from the 2026-12-16 review (code smells, not rule breaks). Decide which are worth doing. Most touch the release and cancellation code that ticket 25's build rewrites, so do them after it.
- The Mover's and the Farmer's "Arrived" views are near-copies.
- Releasing a Delivery (leave the Trip, set released, save) is written twice: once in cancellation, once in releases.
- The query for a Delivery that hasn't been released is repeated in five places.
- Trip status numbers are defined twice. The money-rounding helper is defined twice.
- Delivery Fee errors are told apart by searching the message text for "not configured", instead of by error type.
- `BUYER_PICKUP` is redefined as a string twice, next to the Fulfilment value it repeats.
- `release_stock` is imported under the name `return_stock`, and private `_notify` helpers are imported across modules.

**Blocked by:** 41, 47 (the cleanups after ticket 25's build)

**Status:** resolved

- [x] Each item is either fixed or marked here as not worth doing.
- [x] Behaviour is unchanged, and the full test suite passes.

## Comments
- 2026-12-17 (user): Approved: fix what's still worth fixing after 41 and 47. Mark anything that no longer applies as not worth doing.
- 2026-12-17 (implementer, branch `ticket-38`): All seven still applied after 39-47; all fixed, no behaviour change, 507 tests pass. Details in CHANGES.md "Ticket 38".
  - Arrived views: shared `arrival_photos.arrived_refusal` (the views keep their lookup, `arrive(key)` and success body).
  - Releasing: `trip_progress.mark_released`, used by `releases._release` and `cancellation.release_delivery` (which now uses `releases.active_delivery`).
  - Not-released query: `Delivery.objects.active()` in order_flow, open_deliveries, releases, trips_v3 and trip_progress. Not done in `completion.who_carried` (ticket 44 is rewriting completion): switch it after 44 merges.
  - Trip status numbers in `movers/models.py`; `money()` only in `order_flow`. `shared.notifications.TRIP_MESSAGES` still keys on 1/2/3 (shared doesn't import movers at module level): not worth doing.
  - Delivery Fee errors: `routing.RoutingUnavailable`, checked by type.
  - `BUYER_PICKUP` is the Fulfilment value; the unchosen answers are `order_flow.CANCEL`/`UNCHOSEN_CHOICES`.
  - `release_stock` imported by its name; `_notify` is public as `notify_order`. `_notify` stays as an alias so `completion.py` and tickets 37/44 merge cleanly. Follow-up after 37 and 44: switch them to `notify_order` and drop the alias.

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
