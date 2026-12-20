# 34: Movers see which Orders fit their Vehicles

**Source:** Frontend team request B4 (2026-12-20); owner decision W1 (2026-12-20)

**What to build:** The person who runs the vehicles, the **Mover Manager**, sets each Vehicle's weight cap, never a Driver. An owner-driver is their own Mover Manager. Today the cap only stops a Trip from going over it. Now it also helps Movers choose Orders:
- Open Deliveries and Consolidation Groups show which of the Mover's Vehicles the load fits, for example "Fits your Elf truck: 820 of 1,000 kg". The data is a `fits_vehicles` list of vehicle id, name, cap and the load's kg.
- Open Delivery filters (ticket 09) gain "fits one of my vehicles", which can be saved like the other filters.
- The Vehicle form tells the Mover Manager that the cap is used to show which Orders fit.

Staff's Weight Threshold (ticket 11, kg per destination province, which marks a Ready Load) is unchanged. There is no per-company "% load before dispatch" rule. The mobile app drops its own per-company % and reads `fits_vehicles` and `threshold_kg` from the API.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-34-vehicle-fit)

- [x] `fits_vehicles` on Open Deliveries and Consolidation Groups; deleted Vehicles are left out
- [x] Filter "fits one of my vehicles" in the API, the Mover portal and saved filters
- [x] Vehicle form copy says what the cap is used for
- [x] Tests: fits one, fits none, exactly at the cap, a deleted Vehicle ignored, the filter
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md (the app drops its own %), docs/ARCHITECTURE.md, docs/CHANGELOG.md

## Comments
- 2026-12-20 (owner): the person who owns the vehicles sets the weight limit, not the drivers, and they're told the limit helps them take Orders.
- 2026-12-20 (agent): Built as specified. Choices made where the ticket was open:
  - **Fits** means the load's kg are at or under the Vehicle's weight cap, the same test a Trip passes. A group fits on its `total_kg` (as one load); each Delivery inside a group also carries its own `fits_vehicles`. The list is smallest cap first (the snuggest fit), so the first entry reads "Fits your Elf truck: 820 of 1,000 kg".
  - Each entry is `vehicle_id`, `name` (the `truck_model`, else the plate), `plate_number`, `max_weight_capacity_kg` and `load_kg`. Removed (soft-deleted) Vehicles and any without a cap are left out. A Vehicle on a Trip **still counts**: the field is about the cap, not whether the Vehicle is free that day.
  - The filter is `fits_my_vehicles=true` (at or under the Mover's largest cap). `false` or empty is no filter and is never saved. A Mover with no Vehicle gets a 400 naming the filter ("You have no Vehicles with a weight cap yet…"), like the distance-from filters without a company pin (ticket 09).
  - A saved `fits_my_vehicles` also narrows Ready Load notices (ticket 11): the whole group must fit one Vehicle, not only each Delivery, since the notice says "Choose them all". The groups list itself still ignores filters (ticket 10).
  - On the Mover web, the fit shows on each group card and on the opened Open Delivery (under "Where"), not on the list rows, which come from the shared Order view-model; the filter narrows the rows. The registration form's first Vehicle got a short hint too.
  - No migration: saved filters are already JSON.
