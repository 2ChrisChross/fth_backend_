# 01: Shelf life and Freshness

**Paper:** Farmer 5, Bulk Buyer 4, Admin 3 (shelf-life values)

**What to build:** Staff set a shelf life in days for each crop type on the dashboard (`CROP_TYPES.base_shelf_life_days`, today unused outside seeding). When a Farmer enters harvested stock for a Crop (`PATCH listings/{id}/` with `available_stock_kg` above 0 after none, or reports Crop Stage `harvesting`/`ready_for_delivery`), the Crop's `harvested_at` is set once per harvest and `expires_at` = `harvested_at` + shelf life. Listings, the Buyer's and Farmer's v3 Order and the Mover's Deliveries gain a `freshness` object: `{harvested_at, best_before, days_left, level}` with `level` one of `fresh`, `use_soon` (the last third of the shelf life) or `past`, or `null` when there is no harvest time or no shelf life. Everywhere it is shown, the portals label it as an estimate from the harvest date and the crop's shelf life, not proof of quality (Delimitation 6). Listings past their best-before date leave the Buyer's v3 feed, as v1 already does with `expires_at`.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Staff edit shelf life per crop type (permission-guarded, audited); blank means no Freshness
- [ ] `harvested_at`/`expires_at` set from the harvest entry; a new harvest after stock ran out starts a new Freshness
- [ ] `freshness` on v3 Listings, Orders (Buyer and Farmer) and Mover Deliveries; levels computed in Philippine time
- [ ] Past-best-before Crops are not offered in `v3/listings/`
- [ ] Portals show the level with the estimate label
- [ ] Tests: harvest entry, level boundaries, missing shelf life, feed exclusion
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
