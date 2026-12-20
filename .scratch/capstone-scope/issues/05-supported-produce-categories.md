# 05: Supported produce categories

**Paper:** Delimitation 3

**What to build:** The paper supports fresh fruits and vegetables, grains and legumes, and excludes processed food and livestock. `CROP_TYPES.category` is free text today. Make it one of `fruit`, `vegetable`, `grain`, `legume` (a data migration maps the existing values and lists any it cannot map for Staff), let Staff edit crop types and their category on the dashboard, and refuse a Listing for a crop type with no supported category. `GET crop-types/` returns the category so apps can group the picker.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-05-categories)

- [x] Category choices and data migration with a report of unmapped rows
- [x] Staff crop-type editor (name, category, shelf life once ticket 01 lands)
- [x] Listing creation refuses unsupported crop types with a clear message
- [x] Tests
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Mapping (farmers.0016): Fruit(s) → fruit; Vegetable(s), Veg, Leafy
  vegetable(s), Root crop(s), Root vegetable(s) → vegetable; Grain(s),
  Cereal(s) → grain; Legume(s), Pulse(s) → legume (case and outer spaces
  ignored). Anything else, such as Spice (Ginger) and Mushroom in the
  Region III review seed, is kept in `unmapped_category`, printed by the
  migration and named on the Crop types page until Staff choose a category.
  Treating root crops as vegetables is the builder's call; the owner may
  want Ginger and the mushrooms as vegetables too (one edit each on the
  page).
- `GET crop-types/` leaves out crop types with no category (rather than
  returning them with `category: null`), so a picker only offers what can be
  listed.
- Only Listing creation is refused. Existing Listings of a crop type with no
  category stay, and can still be edited or re-listed with PATCH.
- Shelf life on the editor came with ticket 01 (branch cap-01-freshness).
- New permission `farmers.manage_crop_types` is in no group, like the Rate
  Card's; grant it in Django admin.
