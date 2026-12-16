# 36: The mobile API changelog catches up

**What to build:** The project rules (fth-add-endpoint and fth-review) require every Farmer API change to be recorded in `farmers/MOBILE_API_CHANGELOG.md`. The redesign doesn't touch it. Found missing in the 2026-12-16 review:
- V1 `register/` now returns 400 for a phone number that's already taken.
- Editing a schedule no longer resets `calendar_status`.
- New fields: `farmer_delivers` and `crop_stage`.
- New endpoints: `payouts/`, `payout-number/`, and the v3 Orders.
- `/api/logistics/` is deprecated in favour of `/api/movers/`, but the changelog still points clients to the old prefix.

Wait for 27 and 32 so the changelog records the final field types and names.

**Blocked by:** 27, 32

**Status:** ready-for-agent

- [ ] Every item above is in the changelog, with the date and what a mobile client must change.
- [ ] Nothing in the changelog sends clients to `/api/logistics/` any more.
- [ ] Names and types match the code after 27 and 32.

## Comments
