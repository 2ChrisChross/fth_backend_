# The server suggests a Trip's stop order from a travel-time matrix, and never guesses

A Mover Manager puts Deliveries from several Farms for several Buyers on one Trip (capstone ticket 13, the paper's Logistics 4). Working out a good order by hand is slow, so the server can suggest one. Every pickup comes first: produce is collected before anything is dropped off, the way trucks gather loads before joining NLEX or TPLEX. The drop-offs follow in order of travel time. The suggestion is built from a travel-time matrix between every pair of the Trip's places. It comes from the same sources as road distance (ADR 0006), in the same `ROUTING_PROVIDERS` order: OpenRouteService `v2/matrix/driving-car` (`OPENROUTESERVICE_MATRIX_URL`), then OSRM `table/v1/driving` with the same 350 m snapping radius. A deterministic nearest-neighbour start is improved by 2-opt and single-stop moves within the pickups and within the drop-offs. This is repeated from the closest (last pickup, first drop-off) pairs, as many starts as the Trip's size allows, and the shortest route wins. Ties keep the Mover's order, so the same Trip always gets the same suggestion. If no source answers, a stop has no map pin, or no road joins two stops, the Mover's own order is kept and the answer says why. The suggestion is a suggestion (Delimitation 6): the Mover can still plan in their own order and can ask again.

## Considered Options

- **Pairwise directions calls instead of a matrix.** No new endpoint, but a Trip of n places needs n² calls, which would use up OpenRouteService's free quota and break the public OSRM server's fair use within a few Trips.
- **Straight-line distances when the router is down.** Always available, but a guess across rivers and mountains. ADR 0003 and ADR 0006 rule guessing out for fees, and the stop order follows the same rule.
- **An exact solver (OR-Tools, or dynamic programming over subsets).** Optimal, but OR-Tools is a large new dependency and exact search grows too fast for 100 stops. On small road-like Trips the heuristic already matches the exact optimum in the tests.
- **Interleaving pickups and drop-offs.** Sometimes shorter, but the paper's practice is to collect first, and a truck carrying produce from one Farm past its Buyer to fetch another is what Movers avoid.

## Consequences

- A matrix call is one request per suggestion, cached for 7 days per list of places, like distances.
- OpenRouteService's free matrix allows 3,500 cells (59 places). Larger Trips fall through to OSRM, and the server refuses matrices over 100 places. Past that, the Mover's order is kept.
- The suggested route's minutes are stored on the manifests (`pickup_minutes`, `dropoff_minutes`), so once the Trip's first Delivery is Picked Up, each stop gets a clock-time ETA along the route (ticket 02). A Delivery leaving the Trip clears the suggestion.
- The driving time leaves out loading at each Farm and traffic. Stops are labelled estimates.
