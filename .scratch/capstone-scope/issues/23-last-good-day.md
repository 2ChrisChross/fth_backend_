# 23: Freshness shows the last good day

**Source:** Grilling Q1 (owner, 2026-12-20)

**What to build:** A harvest's Freshness names its **last good day** (harvest day + shelf life − 1), the last day it is offered, instead of a "best before" day that is already the first day it is gone. The rule is unchanged: a 7-day shelf life is still 7 days on sale. The API's Freshness object gains `good_until` (the last good day); `best_before` stays for existing apps, documented as the day after, and is marked deprecated in the mobile changelog. Every portal shows "Good until Thu, Dec 24"; "Use soon" and "Past" keep their meaning. Order snapshots and the Staff pages follow.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-23-26-good-until-and-analytics)

- [x] `good_until` in every Freshness object (Listings, v3 Orders, Deliveries, Staff pages)
- [x] Every portal says "Good until <day>"; no screen says "best before"
- [x] Tests: a 7-day harvest from Dec 18 is good until Dec 24 and Past on Dec 25 (Manila days)
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- 2026-12-20 (agent): Built. Decisions, taken without anyone to ask:
  - The portal line keeps the level first: "Fresh · good until Thu, Dec 24",
    "Use soon · good until Tomorrow", "Past · was good until Thu, Dec 24".
    The Staff Listings page adds the days left: "Fresh · good until Thu,
    Dec 24 (3 days left)".
  - `days_left` is unchanged (days on sale from today, today included: 1 on
    the last good day), so existing apps keep their meaning.
  - `expires_at` (stored on Crops and Order terms) is unchanged, so no
    migration and no data change. `best_before_for` is renamed
    `expires_at_for`; the old name stays as an alias so other branches'
    tests keep working (ARCHITECTURE §20 item 28: remove with `best_before`).
  - `fthFormat.freshness` falls back to `best_before` − 1 day when
    `good_until` is missing (a cached answer from an older server).
  - SMS texts never mentioned the best-before day, so none changed.
