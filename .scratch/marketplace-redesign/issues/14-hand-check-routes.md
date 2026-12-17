# 14: Hand-check 20 routes against Google Maps

**What to build:** Before Payments go live, a person checks about 20 real Farm-to-Business routes in Central Luzon. For each route, they compare the OpenRouteService distance with Google Maps and note any route that differs by more than 15%, with the reason if visible (for example a missing farm road). The results go in this ticket's Comments.

**Blocked by:** 13

**Status:** ready-for-human

- [ ] At least 20 routes checked, mostly from rural Farms.
- [ ] Each route's two distances are recorded.
- [ ] A decision is recorded: either OpenRouteService is good enough, or the gaps to fix in OpenStreetMap are listed.

- 2026-12-17 (Claude): Worksheet ready in `.scratch/private/route-check/` (git-ignored: it holds real Farm locations) (`worksheet.md`, `worksheet.csv`, and `fill_ors.py`, which fills the ORS column using the app's own `road_distance_km`). Routes 1-2 start at real dev-database Farm pins; routes 3-20 are stand-in Central Luzon farming towns, and every Buyer end is a stand-in, because the dev database has no Central Luzon Businesses. Still needed from a person: a free OpenRouteService key to run the script, then each route's Google Maps distance and the decision line.
