# 34: Weight threshold: per province in kg, or per company in % of the vehicle?

**Source:** Frontend team request B4 (2026-12-20)

**What to build:** The server's Weight Threshold (ticket 11) is a weight in kg per destination province, set by Staff, that marks a Consolidation Group as a Ready Load. The mobile team instead saves, per Mover company in the app, "a minimum % load before a trip is dispatched". These are different rules. The owner decides: (a) keep the server's rule and have the app read `threshold_kg` from the groups API; (b) add a per-company dispatch minimum as a % of the chosen vehicle's capacity, which Movers set, beside the Staff rule; or (c) replace the Staff rule with (b).

**Blocked by:** None

**Status:** needs-info

- [ ] Owner decides (a), (b) or (c)
- [ ] Then: rewrite this ticket as ready-for-agent

## Comments
- 2026-12-20 (lead): (a) needs no server change beyond documentation. (b) needs vehicle capacities (Mover vehicles already have a capacity) and a company setting.
