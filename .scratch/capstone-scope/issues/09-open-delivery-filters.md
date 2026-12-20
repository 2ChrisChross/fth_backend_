# 09: Open Delivery filters

**Paper:** Logistics 2

**What to build:** `GET /api/movers/open-deliveries/` takes filters: `max_km` (the Delivery's road distance), `max_km_to_pickup` and `max_km_from_dropoff` (straight-line km from the Mover's registered address to the pickup and drop-off areas, labelled straight-line since no route is fetched for a filter), `pickup_from`/`pickup_to` (Pickup Date), `min_kg`/`max_kg`, `min_lead_days`/`max_lead_days` (days from today to the Pickup Date), and `sort` (`pickup_date`, `fee`, `fee_per_km`, `weight`, `distance`). The Mover can save their filters as defaults. The Mover web Open Deliveries page shows them.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Server-side filters and sort with validation
- [ ] Saved default filters per Mover
- [ ] Mover web filters
- [ ] Tests per filter; a Mover with no address gets a clear message for the two distance-from filters
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
