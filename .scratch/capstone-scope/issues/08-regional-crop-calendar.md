# 08: Regional crop calendar

**Paper:** Farmer 1 (crop calendar as a planning feature), Admin 3 (crop calendar data)

**What to build:** Staff keep a regional crop calendar per crop type for Central Luzon: typical planting months, harvest months and availability months (a crop may have more than one season), with a note and a source. Farmers see it when they fill a Listing's calendar ("Tomatoes are usually harvested in Pampanga from January to April"), and Buyers see expected availability on Preorder Listings. It is informational only, never a guarantee of yield (paper Chapter II, production risk). A Farmer's own calendar per Listing is unchanged.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Staff editor for seasons per crop type (permission-guarded, audited)
- [ ] `GET /api/farmers/crop-types/{id}/calendar/` and the season on Buyer Preorder Listings
- [ ] Farmer web calendar form shows the reference beside the dates
- [ ] Tests
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
