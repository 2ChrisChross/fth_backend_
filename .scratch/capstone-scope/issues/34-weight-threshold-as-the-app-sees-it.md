# 34: Movers see which Orders fit their Vehicles

**Source:** Frontend team request B4 (2026-12-20); owner decision W1 (2026-12-20)

**What to build:** The person who runs the vehicles, the **Mover Manager**, sets each Vehicle's weight cap, never a Driver. An owner-driver is their own Mover Manager. Today the cap only stops a Trip from going over it. Now it also helps Movers choose Orders:
- Open Deliveries and Consolidation Groups show which of the Mover's Vehicles the load fits, for example "Fits your Elf truck: 820 of 1,000 kg". The data is a `fits_vehicles` list of vehicle id, name, cap and the load's kg.
- Open Delivery filters (ticket 09) gain "fits one of my vehicles", which can be saved like the other filters.
- The Vehicle form tells the Mover Manager that the cap is used to show which Orders fit.

Staff's Weight Threshold (ticket 11, kg per destination province, which marks a Ready Load) is unchanged. There is no per-company "% load before dispatch" rule. The mobile app drops its own per-company % and reads `fits_vehicles` and `threshold_kg` from the API.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `fits_vehicles` on Open Deliveries and Consolidation Groups; deleted Vehicles are left out
- [ ] Filter "fits one of my vehicles" in the API, the Mover portal and saved filters
- [ ] Vehicle form copy says what the cap is used for
- [ ] Tests: fits one, fits none, exactly at the cap, a deleted Vehicle ignored, the filter
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md (the app drops its own %), docs/ARCHITECTURE.md, docs/CHANGELOG.md

## Comments
- 2026-12-20 (owner): the person who owns the vehicles sets the weight limit, not the drivers, and they're told the limit helps them take Orders.
