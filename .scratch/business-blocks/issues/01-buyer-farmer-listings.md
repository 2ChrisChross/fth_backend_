# 01: A block hides a Farmer's Listings from the Buyer

**Source:** owner, 2026-12-24 (see `../spec.md`, decisions 1–4).

**Status:** ready-for-agent

**Blocked by:** none

## What to build
- One small module (e.g. `shared/blocks.py`) that answers "is there a live block either way between this person and that one" as a queryset filter (an `Exists`/subquery on `MESSAGE_BLOCKS`, so a feed costs no extra query per row), plus the set form for a few people. Reuse it from `shared/conversations.py` where it fits; don't change what chat answers.
- `available_listings()` and `orderable_listings()` take the viewing Buyer (optional, so every other caller is unchanged) and leave out Listings whose Farmer is blocked with that Buyer, either way. Pass the Buyer from: `GET listings/`, `v3/listings/`, `v3/listings/<id>/quote/` (404 as today for a Listing not orderable), `GET farmers/<id>/` (404 "Farmer not found." for a blocked Farmer, as for one that isn't there), v1/v2 `orders/` and `v2/orders/` proposals (400 "Listing is not available."), `order_flow.propose` behind `v3/orders/` and each item of `v3/orders/batch/` (400 "Listing is not available.").
- Orders already made: unchanged (accept, decline, pay, ratings, chat refusal as today).
- Unblocking: everything shows again on the next request.

## Tests
Test-first at the HTTP routes, both directions (Buyer blocked Farmer; Farmer blocked Buyer): each route above; a third Buyer unaffected; unblock restores; both-blocked needs both to unblock; an Order made before the block still accepts and pays; query counts of the feeds do not grow with rows (existing ceilings still pass). Existing answer snapshots stay byte-identical when no block exists.

## Docs
API_GUIDE.md (each route: "a Farmer blocked with the Buyer, either way, is left out / answers as if not there"), farmers/MOBILE_API_CHANGELOG.md (new entry at the top of the dated entries, under the summary; add a line to the summary), docs/ARCHITECTURE.md, docs/CHANGELOG.md.

## Comments
