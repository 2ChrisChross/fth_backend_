# 22: Region III check on Farmer registration

**Paper:** Delimitation 1 (Region III and neighbouring areas)

**What to build:** `POST /api/farmers/v2/register/` checks the residence and Farm addresses the way `v2/farms/` and Buyer and Mover V2 registration already do (`check_address`): the province, city and barangay are in the Region III catalogue, they match the map pin, and the postal code fits. An address outside the catalogue is refused with the same messages those endpoints use. Neighbouring areas the catalogue does not cover cannot register by themselves; Staff-assisted registration (ticket 19) is how they join, and the catalogue can grow later. V1 `register/` is legacy and stays unchecked (record it in Known quirks).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Both addresses checked in Farmer V2 registration, with field-keyed errors
- [ ] The Farmer web registration shows the errors beside the fields
- [ ] Tests: inside, outside, pin mismatch, postal code
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
