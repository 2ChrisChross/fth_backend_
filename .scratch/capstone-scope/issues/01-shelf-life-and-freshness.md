# 01: Shelf life and Freshness

**Paper:** Farmer 5, Bulk Buyer 4, Admin 3 (shelf-life values)

**What to build:** Staff set a shelf life in days for each crop type on the dashboard (`CROP_TYPES.base_shelf_life_days`, today unused outside seeding). When a Farmer enters harvested stock for a Crop (`PATCH listings/{id}/` with `available_stock_kg` above 0 after none, or reports Crop Stage `harvesting`/`ready_for_delivery`), the Crop's `harvested_at` is set once per harvest and `expires_at` = `harvested_at` + shelf life. Listings, the Buyer's and Farmer's v3 Order and the Mover's Deliveries gain a `freshness` object: `{harvested_at, best_before, days_left, level}` with `level` one of `fresh`, `use_soon` (the last third of the shelf life) or `past`, or `null` when there is no harvest time or no shelf life. Everywhere it is shown, the portals label it as an estimate from the harvest date and the crop's shelf life, not proof of quality (Delimitation 6). Listings past their best-before date leave the Buyer's v3 feed, as v1 already does with `expires_at`.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-01-freshness)

- [x] Staff edit shelf life per crop type (permission-guarded, audited); blank means no Freshness
- [x] `harvested_at`/`expires_at` set from the harvest entry; a new harvest after stock ran out starts a new Freshness
- [x] `freshness` on v3 Listings, Orders (Buyer and Farmer) and Mover Deliveries; levels computed in Philippine time
- [x] Past-best-before Crops are not offered in `v3/listings/`
- [x] Portals show the level with the estimate label
- [x] Tests: harvest entry, level boundaries, missing shelf life, feed exclusion
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Best-before is counted in Philippine days: the harvest's Manila day plus
  the shelf life. `expires_at` is 00:00 in Manila on that day, so on the
  best-before day itself the harvest is `past` and leaves the feed ("best
  before" read literally). `days_left` is 0 once past, never negative.
- "Once per harvest": stock entered for a Crop with none starts a new
  harvest only if the previous harvest's stock ran out
  (`CROPS.stock_entered_at`); if the Farmer reported the harvesting stage
  first, the stock entry keeps that time. Stock coming back from a cancelled
  Order is not a harvest entry. Topping up stock that is not at 0 keeps the
  harvest time (mixed old and new produce is treated as the older harvest).
- Orders keep their own Freshness (`ORDER_TERMS.harvested_at` /
  `expires_at`, copied when stock is held), so a later harvest of the same
  Crop does not make an in-flight Order look fresher. Orders accepted before
  this change have none.
- A new shelf life applies to harvests entered from then on (and to a
  harvest whose Crop Stage is reported again); existing harvests keep their
  best-before day.
- Existing Crops have no `harvested_at`, so they show no Freshness until
  their next harvest entry; no backfill was attempted.
- Portals: the Buyer's Listing cards, the Farmer's Crop cards and the Order
  details on every portal (Buyer, Farmer, Mover, via shared/orders_v3.js).
  The Order list rows (`noteDetails`) do not show it, to keep rows short.
