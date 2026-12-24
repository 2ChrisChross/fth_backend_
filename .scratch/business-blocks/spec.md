# Blocks stop new business

**Source:** owner, 2026-12-24: "when blocking a user you would not be able to see their listings in the application." Then, on Movers: "If a mover gets blocked by a farmer or a buyer. It should prevent that mover from doing any business with either." Decisions in the owner's answers below (all the recommended options).

## Decisions (owner, 2026-12-24)
1. **Either side.** A live `MESSAGE_BLOCKS` row in either direction between two people counts. Applies Buyer–Farmer and Mover–Farmer, Mover–Buyer, whoever blocked.
2. **As if it isn't there.** Hidden things answer exactly as for something that doesn't exist or isn't available: left out of lists, the same 404s and the same 400 texts. No new code, no app change; a person can't tell they were blocked from these answers.
3. **Orders already made carry on.** Proposed and Accepted Orders, Deliveries already chosen, Trips, Payments, Payouts, Ratings: unchanged. A block stops only *new* business: seeing, being told of, proposing, choosing, naming.
4. **Unblock shows everything again at once.** Nothing is stored about hiding: it is read from the live blocks on every request. Both blocks must end if both blocked.
5. **Mover's Consolidation Groups** are formed from only the Open Deliveries that Mover may choose, so the rest of a group stays on offer to them; Ready Load alerts use the same per-Mover groups.
6. **v1/v2 too.** `GET /api/businesses/delivery-companies/` leaves out Movers blocked with the Buyer; a v1/v2 proposal naming a Mover blocked with the Buyer or with the Listing's Farmer answers 400 "Company is not available.".

## Where (from the map of 2026-12-24)
- Buyer sees/orders Listings: `businesses/commerce.py` `available_listings()` (v1/v2 feed `GET listings/`, v1/v2 proposals `orders/`, `v2/orders/`), `businesses/order_flow.py` `orderable_listings()` (v3 feed `v3/listings/`, `v3/listings/<id>/quote/`, `GET farmers/<id>/` profile, `propose` behind `v3/orders/` and `v3/orders/batch/`).
- Mover: `movers/open_deliveries.py` `open_deliveries()` is shared and must not change (releases, unchosen offers and shared pickup use it); add a per-Mover form beside it, used by the Open Deliveries list, `consolidation_groups.current_groups(terms=…)` in the groups list and in `choose_group`, and `ready_loads.matches`. Every choice goes through `open_deliveries.choose()`: refuse there as for an Order that isn't open.
- Not changed: shared pickup and pooling counts (no Mover in them), Trips (only Deliveries the Mover holds), Staff pages, Django admin.

## Tickets
- 01: Buyer–Farmer: Listings, profile and proposals.
- 02: Mover–Farmer and Mover–Buyer: Open Deliveries, groups, Ready Loads, choosing, v1 company.
