# 07: One Strike module; Movers can ask for a Strike Review (candidate G)

**Source:** Architecture review of 2026-12-21 (candidate G), decisions Q38–Q41 in `../spec.md`.

**Status:** ready-for-agent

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

- [ ] Strike module for both parties
- [ ] Migration: Mover Strike removal; reviews for Mover Strikes
- [ ] Mover review in the portal and API; Staff review queue includes Movers
- [ ] Tests at the agreed seams
- [ ] Docs: API_GUIDE, farmers/MOBILE_API_CHANGELOG.md, ADMIN_GUIDE (Strike Reviews), docs/ARCHITECTURE.md, docs/CHANGELOG.md

## Comments
