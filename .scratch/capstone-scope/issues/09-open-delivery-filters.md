# 09: Open Delivery filters

**Paper:** Logistics 2

**What to build:** `GET /api/movers/open-deliveries/` takes filters: `max_km` (the Delivery's road distance), `max_km_to_pickup` and `max_km_from_dropoff` (straight-line km from the Mover's registered address to the pickup and drop-off areas, labelled straight-line since no route is fetched for a filter), `pickup_from`/`pickup_to` (Pickup Date), `min_kg`/`max_kg`, `min_lead_days`/`max_lead_days` (days from today to the Pickup Date), and `sort` (`pickup_date`, `fee`, `fee_per_km`, `weight`, `distance`). The Mover can save their filters as defaults. The Mover web Open Deliveries page shows them.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-09-open-delivery-filters)

- [x] Server-side filters and sort with validation
- [x] Saved default filters per Mover
- [x] Mover web filters
- [x] Tests per filter; a Mover with no address gets a clear message for the two distance-from filters
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

Decisions made while building (owner may want to confirm):
- **Sort direction:** `sort` takes the five names lowest or soonest first, and a leading `-` for highest or latest first (`sort=-fee`). The web offers Soonest/Latest Pickup Date, Highest Delivery Fee, Highest fee per km, Shortest road distance, Heaviest and Lightest first.
- **"Registered address" is the Mover's company address** (`Mover.address`, the `company_address` of V2 registration), not the Mover Manager's personal address. With no valid map pin there, the two straight-line filters give a 400: "Your company address has no map pin, so the distance from it can't be worked out. Ask Farm to Home to add the pin."
- **Saved defaults are per Mover**, not per Mover Manager Account (one Manager per Mover today), stored as JSON on `MOVERS.open_delivery_filters`. `GET open-deliveries/` never applies them by itself: clients read `open-deliveries/filters/` and send them, so the Home count and existing apps see every Open Delivery.
- A Delivery whose pickup or drop-off has no map pin is left out by the straight-line filter for that end (it can't be shown to be within range).
- The response objects are unchanged: straight-line km are not added to each Open Delivery.

Deferred:
- Showing each Open Delivery's straight-line km from the Mover's address on the web and in the API (only filtering now).
- The distance-from filters measure in Python after the database filters (pins are strings): fine at pilot volume; numeric latitude/longitude columns would move it into the database (ARCHITECTURE §20 item 19).
- Movers can't edit their company address and no Staff screen edits it, so a Mover with no pin can't use the two straight-line filters until it is added by hand.
