# Road distance comes from OpenRouteService, checked by hand before launch

The Delivery Fee depends on the road distance from the Farm to the Business, so the distance has to be a real road route, not a straight line. We take it from hosted OpenRouteService, which is free (about 2,000 route requests a day) and built on OpenStreetMap data that can be stored and shown on our own map tiles. Before Payments go live, someone checks about 20 real Farm-to-Business routes against Google Maps by hand, because nobody has measured how complete OpenStreetMap is on rural Central Luzon roads. If traffic outgrows the free quota, we move to a self-hosted OSRM server on the same OpenStreetMap data.

## Considered Options

- **Google Maps Routes API.** The most accurate source, but its terms forbid using its results alongside a non-Google map, and the portals show our own map tiles.
- **Mapbox Directions.** Accurate and has a generous free tier (100,000 requests a month), but it is paid beyond that, and caching its results is restricted.
- **Self-hosted OSRM from the start.** Free with no quotas, but a Philippines build needs about 1–2 GB of RAM on a separate server. That's unnecessary before traffic justifies it.

## Consequences

- Routes must credit OpenStreetMap ("© OpenStreetMap contributors") wherever they are shown.
- The distance is fetched once, when the fee is quoted, and stored with the Order, so a later map update never changes a fee that has already been agreed.
- ADR 0006 adds OSRM as a second source, asked when OpenRouteService has no key or is down.
