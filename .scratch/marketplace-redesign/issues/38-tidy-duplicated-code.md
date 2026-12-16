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

**Status:** ready-for-agent

- [ ] Each item is either fixed or marked here as not worth doing.
- [ ] Behaviour is unchanged, and the full test suite passes.

## Comments
- 2026-12-17 (user): Approved: fix what's still worth fixing after 41 and 47. Mark anything that no longer applies as not worth doing.
