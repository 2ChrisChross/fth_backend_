# 08: Regional crop calendar

**Paper:** Farmer 1 (crop calendar as a planning feature), Admin 3 (crop calendar data)

**What to build:** Staff keep a regional crop calendar per crop type for Central Luzon: typical planting months, harvest months and availability months (a crop may have more than one season), with a note and a source. Farmers see it when they fill a Listing's calendar ("Tomatoes are usually harvested in Pampanga from January to April"), and Buyers see expected availability on Preorder Listings. It is informational only, never a guarantee of yield (paper Chapter II, production risk). A Farmer's own calendar per Listing is unchanged.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-08-regional-calendar)

- [x] Staff editor for seasons per crop type (permission-guarded, audited)
- [x] `GET /api/farmers/crop-types/{id}/calendar/` and the season on Buyer Preorder Listings
- [x] Farmer web calendar form shows the reference beside the dates
- [x] Tests
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Seasons are whole months (1–12), not dates, and a range may cross the new
  year. Planting and availability are optional; blank availability means the
  harvest months.
- The Staff editor sits under Crop types with the same permission
  (`farmers.manage_crop_types`) rather than a new one: it is crop type data.
  Seasons are deleted, not retired (the audit log keeps the old values).
- A Preorder's `regional_season` is the first season (by first harvest month,
  then area) whose harvest or availability months include the month its
  harvest starts; other Listings get `null`. Not matched by the Farm's
  province: an owner may want that once seasons by province exist.
- The sentences are English only for now (the SMS ticket's languages later).
- No seasons are seeded: Staff enter them from DA Region III sources. The
  Farmer's calendar is never checked against them.
