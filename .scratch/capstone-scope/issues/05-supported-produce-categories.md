# 05: Supported produce categories

**Paper:** Delimitation 3

**What to build:** The paper supports fresh fruits and vegetables, grains and legumes, and excludes processed food and livestock. `CROP_TYPES.category` is free text today. Make it one of `fruit`, `vegetable`, `grain`, `legume` (a data migration maps the existing values and lists any it cannot map for Staff), let Staff edit crop types and their category on the dashboard, and refuse a Listing for a crop type with no supported category. `GET crop-types/` returns the category so apps can group the picker.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Category choices and data migration with a report of unmapped rows
- [ ] Staff crop-type editor (name, category, shelf life once ticket 01 lands)
- [ ] Listing creation refuses unsupported crop types with a clear message
- [ ] Tests
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
