# 10: Consolidation Groups

**Paper:** Bulk Buyer 5, Logistics 3

**What to build:** The system groups Open Deliveries into Consolidation Groups: same drop-off area (the same Business, or the same municipality), pickups in the same province, and Pickup Dates that all fall within a window of 3 days or the shortest shelf life among the group's Crops if shorter (ticket 01; 3 days when unknown). Groups are worked out when asked, not stored, so they always match the current Open Deliveries. `GET /api/movers/open-deliveries/groups/` lists groups with their Deliveries, total kg, total Delivery Fees, pickup and drop-off areas and date span. `POST .../groups/choose/` with the group's `order_ids` chooses all of them in one transaction or none (another Mover may have chosen one first: 409 names it). The Buyer's Order shows when it is consolidated with others to the same place (count only). Record the grouping rule in an ADR. Pickup Dates, release Strikes and single choosing are unchanged.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Grouping rule in one module, with an ADR
- [ ] Groups endpoint and all-or-nothing group choose
- [ ] Buyer Order shows `consolidated_with` (a count)
- [ ] Mover web shows groups above single Deliveries
- [ ] Tests: window by shelf life, area matching, race on choose
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
