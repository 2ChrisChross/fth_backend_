# 30: OpenStreetMap credit wherever Movers see a route

**What to build:** Ticket 13 requires routes shown in any portal to credit "© OpenStreetMap contributors". The Buyer and Farmer views do. Open Deliveries carry no attribution in their payload, and the Mover portal shows the route distance with no credit. Found in the 2026-12-16 review.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Open Delivery responses carry the same route attribution field as the Buyer and Farmer responses.
- [x] The Mover portal shows "© OpenStreetMap contributors" wherever it shows a route or road distance, including on Trips.
- [x] A test checks the attribution in the Open Delivery response.

## Comments

- 2026-12-17 (implementer, branch `ticket-30`): Open and chosen Delivery objects carry `route_attribution` like the Buyer and Farmer Orders; v3 Trips carry it too (`null` on v1 Trips). The Mover portal shows "km by road (© OpenStreetMap contributors)" on Open deliveries and My deliveries, and the credit under each v3 Trip's route, via `ordersV3.roadDistance()`. Tests: `movers/test_open_deliveries.py`, `movers/test_trips_v3.py`, `movers/test_web.py`, `shared/test_orders_v3.js`. No migrations.

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
