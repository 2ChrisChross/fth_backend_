# 12: Group pooling for Farmers

**Paper:** Farmer 6

**What to build:** A Farmer's accepted Order that a Mover will carry shows pooling: how many other Farms nearby (same municipality) ship to the same drop-off area within the same window, and their total kg, as a count, never names or exact places. The Farmer can tick "I'm open to a shared pickup" on the Order, which Consolidation Groups (ticket 10) put first. The Farmer web Order view shows it as a simple "3 nearby Farms are shipping to San Fernando this week" panel.

**Blocked by:** 10

**Status:** resolved (branch cap-12-group-pooling)

- [x] `pooling: {nearby_farms, total_kg, window_start, window_end}` on the Farmer's Order, or `null`
- [x] Open-to-shared-pickup flag stored per Order and used in group ordering
- [x] No other Farmer's name, Farm or pin is exposed
- [x] Farmer web panel
- [x] Tests including privacy
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- 2026-12-20 (agent): Built as specified. Choices to confirm:
  - "Nearby" = a pickup in the same municipality and province; "the same window" = each other Order's Pickup Date within this Order's window (3 days, or the shorter shelf life of the two); `window_start`/`window_end` span this Order's and theirs. Counted Orders are Accepted and Mover-carried, chosen by a Mover or not.
  - "Other Farms" excludes only this Order's Farm, so a Farmer's second Farm in the same town would count.
  - `pooling` is `null` when not applicable **or** when no other Farm is shipping so (the panel then shows only the toggle). `dropoff_area` (this Order's own Buyer's town) was added so the panel can name the town.
  - The shared-pickup flag can be set only while the Order is Accepted and Mover-carried. "Used in group ordering" = groups holding a flagged Order are listed first (then soonest); the greedy cut itself is unchanged.
  - The Mover portal doesn't show the group flag yet (the API has `open_to_shared_pickup` on each group); the ordering already puts them first.
