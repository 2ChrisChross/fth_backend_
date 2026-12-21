# 07: One Strike module; Movers can ask for a Strike Review (candidate G)

**Source:** Architecture review of 2026-12-21 (candidate G), decisions Q38–Q41 in `../spec.md`.

**Status:** resolved (branch arch-07-strike-module)

**Blocked by:** none (independent)

## Problem

GLOSSARY has one **Strike**; the code has `businesses.BuyerStrike` (given once per Order and Reason by `strikes.strike_buyer`, removable, reviewable through `strike_review.py`) and `movers.Strike` (created inline in `movers/releases._release`, no removal, no review). Four Staff pages query both side by side (`dashboard/marketplace_orders.py`, `marketplace_order_views.py`, `account_pages.py`, `audit_entries.py`).

## What to build

- Movers may ask for a **Strike Review** like Buyers (GLOSSARY, updated): within 30 days, one per Strike; Staff with the review permission remove it or keep it with a reply; the Mover is told; a removed Strike stops counting but stays in Staff history (Q38).
- One Strike module gives, counts (removed excluded), removes and reviews Strikes for either party; Staff pages and portals read from it (Q40). Both tables stay; `STRIKES` gains removal columns (migration), and Strike Reviews can point at either.
- Mover portal: see each Strike, why, what to do next, and ask for a review (same screens as the Buyer's).
- No once-only fix needed (Q39): a Mover Strike only comes with releasing the Mover's Delivery, so a repeat no-show is already refused (`movers/test_releases.py:111-113`).
- Not here: merging the two Code Request workflows (Q41; ticket 11).

## Tests

- Strike module: give, count, remove, review for each party.
- HTTP: a Mover asks for a review; Staff decide; the count and notices follow.
- Staff pages show both parties through the module.

## Checklist

- [x] Strike module for both parties
- [x] Migration: Mover Strike removal; reviews for Mover Strikes
- [x] Mover review in the portal and API; Staff review queue includes Movers
- [x] Tests at the agreed seams
- [x] Docs: API_GUIDE, farmers/MOBILE_API_CHANGELOG.md, ADMIN_GUIDE (Strike Reviews), docs/ARCHITECTURE.md, docs/CHANGELOG.md

## Comments

### 2026-12-21: built on branch arch-07-strike-module

- **Strike module:** `businesses/strikes.py` (parties `BUYER`, `MOVER`):
  `strike_buyer` / `strike_mover`, `counting` / `count_for` /
  `struck_people`, `history` / `on_order` / `recent` / `order_ids`,
  `remove`, `ask_for_review` / `decide_review` / `open_reviews` /
  `decided_reviews`, `next_step` (Mover reasons added), `standing()` for both
  portals. `strike_review.py` now only re-exports `next_step`,
  `strike_notice`, `unpaid_block_step`, `with_contact`, so the Order endings
  (`cancellation`, `lapses`, `payment_window`) are untouched for ticket 03.
- **Migrations:** `logistics.0018_strike_removal` (`STRIKES.removed_at`,
  `removed_by`), `businesses.0034_strike_reviews_for_movers`
  (`STRIKE_REVIEWS.mover_strike`, `strike` nullable, check constraint
  `ck_strike_review_one_strike`).
- **API (add-only):** Mover `GET strikes/` items gain `next_step`, `removed`,
  `review`, `can_ask_review`, `review_until`; `count` leaves out removed
  Strikes. New `POST /api/movers/strikes/<id>/review/`. `strike.reviewed`
  also goes to Mover Managers; new `strike.recorded`.
- **Staff:** Strike Reviews page and Needs attention include Movers' reviews;
  the Mover's Staff page shows each Strike's review and the decision form;
  Marketplace Orders, the Order page and the audit log read through the
  module; `dashboard/marketplace_order_views.py` only swaps its two Strike
  queries for `on_order()`.
- **Decisions taken without the owner** (mirroring the Buyer's review):
  1. A Staff no-show now tells the Mover (`strike.recorded`, in the app only,
     with the next step and the review offer), as Buyers are told of Strikes
     Staff give; a late release has no notice, like a late withdrawal.
  2. The Mover's next steps: late release "If you can't carry a Delivery,
     give it back at least 24 hours before the Pickup Date. That leaves time
     for another Mover to choose it."; no-show "Collect each Delivery you
     choose at the Farm on its Pickup Date. If you can't, give it back at
     least 24 hours before so another Mover can choose it."
  3. Audit names `MOVER_STRIKE_REMOVED_AFTER_REVIEW` /
     `MOVER_STRIKE_KEPT_AFTER_REVIEW` on `STRIKES`, with `mover_reason`.
  4. The permission keeps its name and label (`businesses.review_strikes`,
     "…a Buyer's Strike…"): Django does not rename existing permissions, and
     the codename is what grants it.
  5. The demo seed still gives only the Buyer a Strike: a seeded Mover
     Strike would reopen a Delivery and change the demo flows.
