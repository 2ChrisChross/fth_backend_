# 30: Editing a Farm's address keeps its crop calendars' pickup address

**Source:** Frontend team request A3 (2026-12-20)

**What to build:** Bug: `PATCH v2/farms/{id}/` (FarmSerializer.update in `farmers/marketplace.py`) creates a new Address row, while the Farm's crop calendars keep `pickup_address` pointing at the old one, which may have no map pin, so ordering fails with "no map pin". Fix: update the Farm's address in place when nothing else uses it, and in any case move every crop calendar whose `pickup_address` was the Farm's old address to the new one, in the same transaction. Add a management command, `repair_calendar_pickup_addresses --dry-run/--apply`, that finds calendars pointing at an address their Farm no longer uses and repoints them, printing counts only (no names).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Farm address edit keeps calendars on the Farm's current address
- [ ] Repair command with --dry-run and --apply, counts only, audited
- [ ] Tests: edit then order works; a calendar with its own pickup address (not the Farm's) is left alone; the command finds and repairs old rows
- [ ] Ops step in ARCHITECTURE §20 and the deploy notes: run the command with --dry-run, then --apply
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
