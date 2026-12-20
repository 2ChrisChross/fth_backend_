# 14: Staff monitoring of Listings and Groups

**Paper:** Admin 2

**What to build:** The Staff dashboard gets a Listings page (all Listings with Farm, crop, stock, price, Freshness, Preorder room, active or not; filters as on other Staff lists) and a Consolidation page (current Consolidation Groups and Ready Loads, with their Deliveries and whether a Mover chose them). Both are read-only and need a new view permission.

**Blocked by:** 10

**Status:** resolved (branch cap-14-staff-monitoring)

- [x] Listings page with filters and pagination
- [x] Consolidation page
- [x] Permissions in the deny-by-default groups
- [x] Tests
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- 2026-12-20 (agent): Built as specified. Choices to confirm:
  - The new `farmers.view_marketplace_monitoring` is granted to **Auditor and Support editor** (migration farmers.0021); other groups don't get it.
  - "Whether a Mover chose them": suggested groups are by definition not chosen ("No Mover chose it yet"); a second section lists groups Movers chose as one (`chosen_group`) whose Orders are still Accepted, Picked up or Arrived. Orders a Mover chose one by one are not shown as groups.
  - The province filter matches the Farm's or the pickup address's province.
  - No API or mobile change, so API_GUIDE.md and farmers/MOBILE_API_CHANGELOG.md are unchanged; no new glossary term.
