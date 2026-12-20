# 24: Suggested shelf life for Staff, with its source

**Source:** Grilling Q1, Q15–Q18 (owner, 2026-12-20); research in `../shelf-life-sources.md`

**What to build:** On the Crop types page, beside each crop type's shelf life, Staff see a suggestion from a table kept in the code (`farmers/shelf_life_reference.py` or a JSON data file): per crop type, a room-temperature (no cold chain) range in days, the conditions measured, the source and its URL, and the date checked. The low end is marked the safer choice; the field is never filled in for Staff. Where only a cold-storage figure exists, show "No room-temperature figure found" and the cold-storage figure labelled as such ("In cold storage (10–13 °C): up to 14 days. Expect shorter without cooling."), and suggest no number. Crop types are matched by name and by Crop Alias (case ignored). Seed the table only with figures the research file confirms from a primary source; leave out the ones it marks unconfirmed. No external service is called.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-24-25-categories-and-shelf-life)

- [x] Reference table with source, URL, conditions and date checked for each row
- [x] Crop types page shows the suggestion, low end marked, field left blank
- [x] Cold-storage-only rows labelled and never suggested
- [x] Tests: a matched crop, an alias match, a cold-storage-only crop, an unknown crop
- [x] ADMIN_GUIDE: how to read the suggestion; how a developer adds a row (with its source)
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Rows come only from figures `shelf-life-sources.md` read in a primary
  source (Acedo 1997, Acedo et al. 2009, ACIAR 2019, USDA Handbooks 66 and
  668 as reproduced by Kitinoja and Kader). Room temperature: pechay 2.3
  days, kangkong 1 day (3 bagged), eggplant 5 days, mango 10.3 days (and
  decay from 5–6 days when carbide-ripened, ACIAR), Saba banana 10.3 days,
  garlic 1–2 months. Cold storage only: tomato, okra, calamansi, onion,
  bitter gourd, string bean, squash, ginger.
- Left out: tomato's room figure ("13.b", illegible), okra's 2–3 days (an
  uncited claim in a review, not a primary source), calamansi (not
  confirmed) and onion (secondary only); mushrooms (the handbook figure is
  for button mushrooms and its two figures look inconsistent; Region III
  grows oyster and straw mushrooms); peanut and grains (no days figure).
- Kept with a caution: Acedo 1997 gives mango and banana the same figures;
  the research flags a possible printing error, and the row says so.
- Ranges are whole days rounded down (2.3 → 2), so a suggestion never
  promises more than was measured. A crop's range runs from its lowest to
  its highest room figure (mango 5–10 from two sources).
- Cold-storage figures are shown only where no room-temperature figure
  exists, as the ticket asks; crops with a room figure don't repeat the
  cold one.
- No API change, so API_GUIDE.md and farmers/MOBILE_API_CHANGELOG.md are
  unchanged: the suggestion is on the Staff page only. Citations are
  bibliographic details; conditions are written in our own words.
