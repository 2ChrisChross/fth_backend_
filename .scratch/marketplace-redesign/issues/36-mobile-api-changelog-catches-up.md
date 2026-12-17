# 36: The mobile API changelog catches up

**What to build:** The project rules (fth-add-endpoint and fth-review) require every Farmer API change to be recorded in `farmers/MOBILE_API_CHANGELOG.md`. The redesign doesn't touch it. Found missing in the 2026-12-16 review:
- V1 `register/` now returns 400 for a phone number that's already taken.
- Editing a schedule no longer resets `calendar_status`.
- New fields: `farmer_delivers` and `crop_stage`.
- New endpoints: `payouts/`, `payout-number/`, and the v3 Orders.
- `/api/logistics/` is deprecated in favour of `/api/movers/`, but the changelog still points clients to the old prefix.

Wait for 27 and 32 so the changelog records the final field types and names.

**Blocked by:** 27, 32

**Status:** resolved

- [x] Every item above is in the changelog, with the date and what a mobile client must change.
- [x] Nothing in the changelog sends clients to `/api/logistics/` any more.
- [x] Names and types match the code after 27 and 32.

## Comments

- 2026-12-17 (implementer, branch `ticket-36`): Done, docs only. `farmers/MOBILE_API_CHANGELOG.md` has dated entries, each with an "App change" line, for the phone-in-use `400`, `crop_stage` and the kept `calendar_status`, `farmer_delivers`, `payout-number/`, `payouts/`, the Farmer's v3 Orders (with a type table of the v3 Order object taken from `terms_data`), and the move to `/api/movers/`. Older entries now name `/api/movers/`; `/api/logistics/` is left only in the deprecation heading and the `logistics` migration app label. Also added: lowercase Verification Codes (ticket 01) and the Mover `driver_id` breaking change (ticket 08), since both are mobile-visible and were missing. No migrations. See CHANGES.md "Ticket 36".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
