# OSRM is a second source of road distance, so one outage does not stop Delivery Fees

Every Delivery quote and proposal needs a road distance (ADR 0003), so while OpenRouteService was down, or before its key was set, no Delivery could be priced at all. Road distance now comes from a list of sources tried in order, `ROUTING_PROVIDERS` (default `openrouteservice,osrm`). OpenRouteService is still asked first when its key is set. When it has no key, is down or refuses, the server asks OSRM at `OSRM_URL`, which defaults to the public OSRM server (router.project-osrm.org). Both route on the same OpenStreetMap data, so the attribution and ADR 0003's hand-check of 20 routes stay as they are. A distance is still never guessed: if no source answers, the quote fails as before.

A source that answers "no road route" ends the search. Both read the same map, so asking the other would not change the answer. Asking anyway would only make the result depend on which server happened to be up. OSRM snaps a pin to the nearest road however far away it is, so every OSRM request limits snapping to 350 m, the radius OpenRouteService uses. A pin in a field or in the sea is refused the same way by both.

## Considered Options

- **A straight-line distance with a road factor when the router is down.** Always available, but it is a guess, and a fee built on it would be fixed when the Farmer accepts. ADR 0003 rules that out.
- **Replace OpenRouteService with OSRM.** Simpler, but it would drop the source that has a quota and an account. The public OSRM server is fair-use only and may block heavy traffic without notice.
- **GraphHopper or Mapbox as the second source.** Both need an account and a key, and both are paid beyond their free tier. Mapbox also restricts caching (ADR 0003).

## Consequences

- With no settings at all, Delivery Fees work through the public OSRM server. Its policy asks for about one request a second and a real User-Agent. Distances are cached for 7 days per pair of pins, which keeps traffic well under that at pilot volume.
- Moving to a self-hosted OSRM, ADR 0003's plan for when traffic outgrows the free tier, now only changes `OSRM_URL`.
- The two sources can differ by a few percent on the same route. That is harmless: the distance is fixed when the Farmer accepts and stored with the Order.
- Farm and Business pins are sent to whichever source answers. Both are third-party services, as OpenRouteService already was.
- The same answer from either source also gives the driving time, which the ETA uses (capstone ticket 02). It is cached and stored with the distance. A source that sends a distance with no time still prices the Delivery; only the ETA is left out.
- The Suggested Stop Order (ADR 0007) asks the same sources, in the same order, for a travel-time matrix: OpenRouteService `matrix`, then OSRM `table`.
