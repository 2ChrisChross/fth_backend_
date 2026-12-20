# 22: Region III check on Farmer registration

**Paper:** Delimitation 1 (Region III and neighbouring areas)

**What to build:** `POST /api/farmers/v2/register/` checks the residence and Farm addresses the way `v2/farms/` and Buyer and Mover V2 registration already do (`check_address`): the province, city and barangay are in the Region III catalogue, they match the map pin, and the postal code fits. An address outside the catalogue is refused with the same messages those endpoints use. Neighbouring areas the catalogue does not cover cannot register by themselves; Staff-assisted registration (ticket 19) is how they join, and the catalogue can grow later. V1 `register/` is legacy and stays unchecked (record it in Known quirks).

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-22-region-iii-farmers)

- [x] Both addresses checked in Farmer V2 registration, with field-keyed errors
- [x] The Farmer web registration shows the errors beside the fields
- [x] Tests: inside, outside, pin mismatch, postal code
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- The Farmer web registration needed no change: it already posts both
  addresses to `address-check/` before uploading, and the shared
  registration script puts a `personal_address` / `farm_address` error at
  that address's map pin. A node test now pins this down for the Farmer's
  keys.
- Decision: both addresses are checked and both errors returned together
  (the Buyer and Mover endpoints stop at the first). Same messages, same
  keys as `address-check/`.
- V1 `register/` stays unchecked; recorded in API_GUIDE "Known quirks" and
  ARCHITECTURE §20 item 20. No GLOSSARY term was needed.
- The demo seed creates its addresses directly (Pampanga), not through
  registration, so it is unaffected.
- Side fix: `farmers/test_farmer_dashboard.js` "Home lists proposals…" had
  started failing on 2026-12-20 because its fixed Pickup Date (2026-12-19)
  became "yesterday", which its pattern did not allow. The pattern now
  allows "yesterday" too; no product code changed.
- 2026-12-20 (lead, on merging with ticket 19): the check is `check_region` on the V2 serializer, run before the uploads are read. Staff-assisted registration overrides it to skip the catalogue, so neighbouring-area Farmers can still join through Staff, as this ticket says.
