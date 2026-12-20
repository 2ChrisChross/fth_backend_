# 24: Suggested shelf life for Staff, with its source

**Source:** Grilling Q1, Q15–Q18 (owner, 2026-12-20); research in `../shelf-life-sources.md`

**What to build:** On the Crop types page, beside each crop type's shelf life, Staff see a suggestion from a table kept in the code (`farmers/shelf_life_reference.py` or a JSON data file): per crop type, a room-temperature (no cold chain) range in days, the conditions measured, the source and its URL, and the date checked. The low end is marked the safer choice; the field is never filled in for Staff. Where only a cold-storage figure exists, show "No room-temperature figure found" and the cold-storage figure labelled as such ("In cold storage (10–13 °C): up to 14 days. Expect shorter without cooling."), and suggest no number. Crop types are matched by name and by Crop Alias (case ignored). Seed the table only with figures the research file confirms from a primary source; leave out the ones it marks unconfirmed. No external service is called.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Reference table with source, URL, conditions and date checked for each row
- [ ] Crop types page shows the suggestion, low end marked, field left blank
- [ ] Cold-storage-only rows labelled and never suggested
- [ ] Tests: a matched crop, an alias match, a cold-storage-only crop, an unknown crop
- [ ] ADMIN_GUIDE: how to read the suggestion; how a developer adds a row (with its source)
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
