# 01: A block hides a Farmer's Listings from the Buyer

**Source:** owner, 2026-12-24 (see `../spec.md`, decisions 1–4).

**Status:** resolved (branch business-blocks)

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

### 2026-12-24 (built)
- `shared/blocks.py`: `without_blocked(queryset, person, *fields)` adds one
  `NOT EXISTS` on `MESSAGE_BLOCKS` (either way) per field to the same SQL;
  `block_pairs(user_ids, other_ids)` is the set form, one query;
  `live_blocks_with(user_id, other)`. Chat's `conversations.block_pairs`
  now calls `blocks.block_pairs([user.pk], ids)`: the same query and the
  same answers (shared suite green).
- `available_listings(buyer=None)` and `orderable_listings(now=None,
  buyer=None)` leave out Listings whose `crop__farm__user_id` is blocked
  with the Buyer. Passed from `GET listings/`, `v3/listings/`, the quote,
  v1/v2 `orders/` and `v2/orders/`, and `propose` (so `v3/orders/` and each
  batch item). `GET farmers/<id>/` checks one `EXISTS` after `active_user`
  and raises the same `NotFound("Farmer not found.")`.
- Choices the ticket left open: the profile's block check is its own
  (constant) query rather than a change to `active_user`, which every
  login uses. The Farmer's profile of a *different*, unblocked Farmer is
  unchanged. An idempotent replay of a proposal made before the block still
  returns its Order (it is an Order already made; the key check comes
  before the Listing check, as for a closed Listing).
- Measurements: feeds cost the same number of queries with and without a
  block, and the same however many Listings (test
  `test_the_feeds_queries_do_not_grow_with_listings`); the profile costs one
  query more. Existing answer snapshots and ceilings pass unchanged
  (businesses 389 OK, shared 421 OK).
- Tests: `businesses/test_business_blocks.py` (10): both directions, the
  other Buyer and the other Farmer unaffected, unblock, both-blocked, an
  Order made before the block through accept, Delivery and Payment, and
  every hidden answer compared with the answer for a switched-off Listing
  or a missing Farmer id.
