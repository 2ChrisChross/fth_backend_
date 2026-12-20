# 10: Consolidation Groups

**Paper:** Bulk Buyer 5, Logistics 3

**What to build:** The system groups Open Deliveries into Consolidation Groups: same drop-off area (the same Business, or the same municipality), pickups in the same province, and Pickup Dates that all fall within a window of 3 days or the shortest shelf life among the group's Crops if shorter (ticket 01; 3 days when unknown). Groups are worked out when asked, not stored, so they always match the current Open Deliveries. `GET /api/movers/open-deliveries/groups/` lists groups with their Deliveries, total kg, total Delivery Fees, pickup and drop-off areas and date span. `POST .../groups/choose/` with the group's `order_ids` chooses all of them in one transaction or none (another Mover may have chosen one first: 409 names it). The Buyer's Order shows when it is consolidated with others to the same place (count only). Record the grouping rule in an ADR. Pickup Dates, release Strikes and single choosing are unchanged.

**Blocked by:** 01

**Status:** resolved (branch cap-10-consolidation-groups)

- [x] Grouping rule in one module, with an ADR
- [x] Groups endpoint and all-or-nothing group choose
- [x] Buyer Order shows `consolidated_with` (a count)
- [x] Mover web shows groups above single Deliveries
- [x] Tests: window by shelf life, area matching, race on choose
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- 2026-12-20 (agent): Built as specified. Choices made where the ticket was open, recorded in ADR 0009:
  - A window of 3 days means the latest Pickup Date minus the earliest is under 3 days (Monday to Wednesday); a 1-day shelf life groups only same-day pickups. Shelf life is the Crop Type's `base_shelf_life_days`; unknown or 0 counts as 3.
  - "Same municipality" is compared as town plus province (namesake towns in other provinces differ), case- and space-blind. Without a town and province on the Business address, only the same Business groups; without a pickup province, only the same pickup place.
  - Within an area, Deliveries are cut greedily in Pickup Date order. Group choose accepts any Open Deliveries that make one group together (not only the exact cut shown), so a slightly stale list still works.
  - `409` covers every Order no longer open (taken, withdrawn or not an Open Delivery), as `unavailable_order_ids`.
  - `consolidated_with` stays after the group is chosen: Deliveries chosen together share `DELIVERIES.chosen_group` (migration logistics.0016). Chosen one by one they are not consolidated. This also lets ticket 14 show chosen groups.
  - The groups list ignores the Mover's saved filters (ticket 09); filters narrow the single list.
  - ADR numbered 0009: 0008 is left for the SMS port ADR, which is 0007 on the SMS branches and clashes with the stop-order ADR.
