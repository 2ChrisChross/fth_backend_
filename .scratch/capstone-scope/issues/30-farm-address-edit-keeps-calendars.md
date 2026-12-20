# 30: Editing a Farm's address keeps its crop calendars' pickup address

**Source:** Frontend team request A3 (2026-12-20)

**What to build:** Bug: `PATCH v2/farms/{id}/` (FarmSerializer.update in `farmers/marketplace.py`) creates a new Address row, while the Farm's crop calendars keep `pickup_address` pointing at the old one, which may have no map pin, so ordering fails with "no map pin". Fix: update the Farm's address in place when nothing else uses it, and in any case move every crop calendar whose `pickup_address` was the Farm's old address to the new one, in the same transaction. Add a management command, `repair_calendar_pickup_addresses --dry-run/--apply`, that finds calendars pointing at an address their Farm no longer uses and repoints them, printing counts only (no names).

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-30-33-farm-address-and-prices)

- [x] Farm address edit keeps calendars on the Farm's current address
- [x] Repair command with --dry-run and --apply, counts only, audited
- [x] Tests: edit then order works; a calendar with its own pickup address (not the Farm's) is left alone; the command finds and repairs old rows
- [x] Ops step in ARCHITECTURE §20 and the deploy notes: run the command with --dry-run, then --apply
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- 2026-12-20 (agent): Decisions, taken without the owner (no one to ask), the conservative reading of the ticket:
  - "Nothing else uses it" means no row of any table points at the address (every foreign key to `ADDRESSES`, hidden ones included, so an Order's reservation counts), other than this Farm and its own crop calendars. Then the row is changed in place; otherwise a new row is made and the old one is never changed, so an Order keeps where its produce was collected.
  - The repair command moves a calendar only when its Farm is active and has an address, and its pickup address is a Farm address (`address_type` `farm`) other than the Farm's current one. Every code path that makes a calendar gives it its Farm's address, so such a row can only be one left behind. A calendar with no pickup address, or with another kind of address (its own pickup point), is left alone. A calendar on another Farm's address (possible only where two Farms share a row, as in tests and seeds) is moved too.
  - Dry run is the default as well as `--dry-run` (as `normalize_phone_numbers`); both flags together are refused. Output is counts of calendars and Farms only. The audit is one `CALENDAR_PICKUP_ADDRESS_REPAIRED` entry per moved calendar, ids only.
  - An accepted Order not yet picked up (v3) reads the calendar's pickup address, so its Mover now goes to the Farm's new address; its Delivery Fee stays as fixed at acceptance.
  - Two tests that asserted the old behaviour were changed: `farmers/test_marketplace.py` (the calendar now follows the Farm) and `dashboard/test_region3.py` (an address nothing else uses keeps its row).
  - No new glossary terms.
