# 25: Produce Categories that Staff can add

**Source:** Grilling Q3, Q10 (owner, 2026-12-20)

**What to build:** Produce Categories become a table Staff keep (ticket 05 fixed them to four). Seed fruit, vegetable, grain and legume; a migration moves each Crop Type's category to the matching row and sets onion, garlic, ginger and mushroom crop types (by name, case ignored, if present) to vegetable. On the Crop types page Staff can add and rename categories, and retire one: a retired category takes no new Listings, Listings already up stay, and it can't be deleted while Crop Types use it. Every change is audited. Every active category can be listed. The Buyer browse filter (ticket 06) and `crop-types/` read the categories from the table (`category` stays a slug in the API, plus `category_name`).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] ProduceCategory model and data migration (the four seeded, existing crop types moved, onion/garlic/ginger/mushroom to vegetable)
- [ ] Add, rename, retire on the Crop types page, audited
- [ ] New Listings refused for a retired category (API and SMS `LIST`)
- [ ] Buyer `category` filter accepts any active category
- [ ] Tests: add, rename, retire, filter, retired category refused
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
