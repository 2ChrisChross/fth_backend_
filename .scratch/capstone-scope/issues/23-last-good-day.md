# 23: Freshness shows the last good day

**Source:** Grilling Q1 (owner, 2026-12-20)

**What to build:** A harvest's Freshness names its **last good day** (harvest day + shelf life − 1), the last day it is offered, instead of a "best before" day that is already the first day it is gone. The rule is unchanged: a 7-day shelf life is still 7 days on sale. The API's Freshness object gains `good_until` (the last good day); `best_before` stays for existing apps, documented as the day after, and is marked deprecated in the mobile changelog. Every portal shows "Good until Thu, Dec 24"; "Use soon" and "Past" keep their meaning. Order snapshots and the Staff pages follow.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `good_until` in every Freshness object (Listings, v3 Orders, Deliveries, Staff pages)
- [ ] Every portal says "Good until <day>"; no screen says "best before"
- [ ] Tests: a 7-day harvest from Dec 18 is good until Dec 24 and Past on Dec 25 (Manila days)
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
