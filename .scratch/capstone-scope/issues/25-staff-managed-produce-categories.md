# 25: Produce Categories that Staff can add

**Source:** Grilling Q3, Q10 (owner, 2026-12-20)

**What to build:** Produce Categories become a table Staff keep (ticket 05 fixed them to four). Seed fruit, vegetable, grain and legume; a migration moves each Crop Type's category to the matching row and sets onion, garlic, ginger and mushroom crop types (by name, case ignored, if present) to vegetable. On the Crop types page Staff can add and rename categories, and retire one: a retired category takes no new Listings, Listings already up stay, and it can't be deleted while Crop Types use it. Every change is audited. Every active category can be listed. The Buyer browse filter (ticket 06) and `crop-types/` read the categories from the table (`category` stays a slug in the API, plus `category_name`).

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-24-25-categories-and-shelf-life)

- [x] ProduceCategory model and data migration (the four seeded, existing crop types moved, onion/garlic/ginger/mushroom to vegetable)
- [x] Add, rename, retire on the Crop types page, audited
- [x] New Listings refused for a retired category (API and SMS `LIST`)
- [x] Buyer `category` filter accepts any active category
- [x] Tests: add, rename, retire, filter, retired category refused
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Matching for the migration (farmers.0024): a crop type whose name has the
  whole word onion, garlic, ginger or mushroom, plural s allowed, case
  ignored ("Red Onion", "Oyster Mushroom", "Paddy Straw Mushrooms"), becomes
  a vegetable and its `unmapped_category` is cleared. A plain exact-name
  match would have missed the mushroom crop types in the Region III review
  seed. It sets them whatever category they had.
- The key (`slug`) is made from the name when a category is added and never
  changes, so a rename touches only the name; a new category whose key is
  taken is refused. `category` in the API stays the key.
- `CROP_TYPES.category` is a foreign key to the key (same column, same
  values), so the SQL seeds keep working. The field also accepts a key
  string when set (`CropType(category="vegetable")`), so code and tests
  written for ticket 05 keep working; reading `crop_type.category` now gives
  the ProduceCategory, and `category_id` the key.
- Beyond the ticket: Staff can bring back a retired category, and delete
  one no crop type uses (the ticket implies deletion only of unused ones).
  A crop type already in a retired category keeps it when Staff save it;
  none is newly given a retired one.
- Buyers can't filter by a retired category (the ticket says the filter
  accepts any *active* category); its Listings already up still show
  unfiltered. Added `GET /api/businesses/v3/produce-categories/` so the
  Buyer app can build the filter without hard-coding the four.
- The refusal for a crop type with no category still says "Farm to Home
  sells fresh fruits, vegetables, grains and legumes only" (paper
  Delimitation 3).
