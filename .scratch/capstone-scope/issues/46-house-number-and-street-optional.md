# 46: The house number and street are optional

**Source:** Owner, 2026-12-20: "The house number and street should not be required fields in registration."

**What to build:**

- Every registration path, all roles and API versions, accepts an address with no house number and no street (left out, blank, or only spaces): Farmer V1 `register/` and V2 `v2/register/` (the home and the first Farm: `house_number`, `street`, `farm_house_number`, `farm_street`), Buyer and Mover V1 and V2 (`street_address` in each address object), Staff's Register a Farmer, and the local simulator.
- The web portals' registration forms (Farmer, Buyer, Mover) and the Register a Farmer page drop `required` on these fields and label them "(optional)".
- For consistency, the same where the same address is entered after registration: adding a Farm (`farms/`, `v2/farms/`, the web Add farm form) and editing a Farm's address (`PATCH farms/{id}/`, where `""` clears it).
- Still required, unchanged: barangay, town or city, province, postal code, and the confirmed map pin wherever it was required before (Region III check).
- A blank is stored as `""`, never `null`; max lengths unchanged.
- Wherever an address is shown, a blank house number or street leaves no stray comma, "None", "-" line or double space.

**Not in this ticket:** making other address parts optional; Movers or Staff editing a company address (no screen does that today).

**Blocked by:** none

**Status:** resolved (branch cap-46-optional-house-street)

- [x] Region III check (`dashboard.region3.validate_address`, and `check_address` on top) no longer needs `street_address`
- [x] Farmer V1 and V2, Staff-assisted, Buyer and Mover V1 and V2 serializers: the fields optional; Farm add and edit the same
- [x] One joiner for house number and street (`shared.registration.street_line`); blanks stored as `""`
- [x] Forms: no `required`, "(optional)" labels (portals, Add farm, Register a Farmer, simulator)
- [x] Shown addresses read cleanly (format.js `place`, a Staff `place` filter on the Farmer page, the Account address block)
- [x] Tests at each registration seam (missing, blank, spaces accepted; barangay, town, province, pin still refused) and for shown addresses (Python and node)
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, dashboard/ADMIN_GUIDE.md

## Comments

2026-12-20, agent: built test-first on `cap-46-optional-house-street`. No migration: `ADDRESSES.street_address` is already nullable (model and `20260930_local_dev_schema.sql`); new blanks are stored as `""` so they read the same as an empty form field. Decisions taken where the ticket left room:

- **One column, one joiner.** The house number and street are still one `street_address` column. `street_line(house, street)` joins what is set with one space: "12 Rizal St", "Rizal St", "12" (a house number alone is kept), or "". Farmer V1 and V2, Staff-assisted registration and `v2/farms/` all use it.
- **The check, not each form.** The Region III check required every address field; now `street_address` is the one optional field (`OPTIONAL_ADDRESS_FIELDS`). It may be missing, `null` or blank; anything else must be text. This also covers the web address check and the simulator, which call the same check.
- **Farm address editing (`PATCH farms/{id}/`)** may now clear the street with `""`. An edit that leaves `street_address` out keeps the old one (the default applies only when a Farm is created).
- **Staff-assisted registration** marks both house numbers and both streets "(optional)" in their labels; its other optional fields (middle name, username) are unchanged.
- **Shown addresses.** The only places that composed an address with the street were the Staff Farmer page (home and Farm address) and the Account address block; every other screen already joins only the parts that are set (format.js `place`, the Staff lists in `dashboard/services.py`) or shows the area without the street (Orders, Deliveries, Listings, SMS). The Farmer page now uses a new `{{ address|place }}` filter, checked against format.js with shared samples in `shared/format_samples.json`; format.js `place` also skips parts that are only spaces, for older rows.
- **No place needs a street.** Road distances, Delivery Fees, routing, grouping and filters use the map pin and the town and province. Nothing was found that needs the street, so nothing was kept required.
- **Seeds and demo data** still give streets; nothing there assumes one, so they were left as they are.
- **Not covered here:** the code letter of ticket 45 is on its own branch (`cap-45-code-letter`); if it prints the street line, it should leave the line out when it is blank.
