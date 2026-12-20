# 06: Buyer browse filters

**Paper:** Bulk Buyer 2

**What to build:** `GET /api/businesses/v3/listings/` takes filters: `category`, `crop_type_id`, `province`, `municipality_city`, `kind` (`available` or `preorder`), `min_kg` (stock or Preorder room at least this), `max_price`, `harvest_from`/`harvest_to` for Preorders, and `freshness` (`fresh` only) once ticket 01 lands; and `sort` by `price`, `newest` or `harvest`. Filters combine with AND; an unknown value is a 400, not an empty list. The Buyer web Browse page shows them, search and the two most-used filters visible and the rest behind "Filters", as on Staff lists.

**Blocked by:** 01, 05

**Status:** ready-for-agent

- [ ] Server-side filters and sort with validation
- [ ] Pagination still works with filters
- [ ] Buyer web filters
- [ ] Tests per filter and combinations
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
