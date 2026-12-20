# 11: Weight thresholds and Ready Loads

**Paper:** Logistics 3 (scheduled trucking with weight thresholds), Admin 3

**What to build:** Staff set weight thresholds: the kg at which a Consolidation Group is worth dispatching, one value per destination province, with a default. A group at or over its threshold is a Ready Load: it is marked in the groups list and Movers whose saved filters (ticket 09) match get one `load.ready` notification per group (not again unless it changes). A group under the threshold shows how many kg it still needs. Below-threshold groups can still be chosen; the threshold is a signal, not a lock.

**Blocked by:** 10

**Status:** resolved (branch cap-11-ready-loads)

- [x] Staff threshold editor (permission-guarded, audited)
- [x] `ready` and `kg_to_threshold` on each group
- [x] `load.ready` notification, de-duplicated
- [x] Tests
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- 2026-12-20 (agent): Built as specified. Choices to confirm:
  - **Default threshold 1,000 kg** (seeded by logistics.0017), a starting value for Staff to tune. Province rows use Region III catalogue names.
  - A Mover's saved filters "match" a group when **every** Delivery in it passes them (they would carry them all). A Mover with **no saved filters** hears of every Ready Load. Saved filters that no longer check out (a distance filter without a company pin) match nothing.
  - "Not again unless it changes" = once per Mover per set of Orders. A group that gains or loses a Delivery is announced again.
  - Announcements run after commit on events (a Mover-carried Order accepted, a Delivery given back or no-show, a Staff threshold change), not on a schedule. Deferred: a scheduled sweep, and announcing standing Ready Loads when a Mover saves new filters (ARCHITECTURE §20 item 24).
  - The editor permission `logistics.manage_weight_thresholds` is in no group, like the Rate Card's; Staff grant it by hand.
