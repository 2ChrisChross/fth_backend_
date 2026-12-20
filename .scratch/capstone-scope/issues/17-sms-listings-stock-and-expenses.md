# 17: SMS Listings, stock and expenses

**Paper:** Farmer 2 (listing creation, cost entry)

**What to build:** Farmers manage Listings by text: `LIST <crop> <kg> <price>` creates a Listing on their only Farm (or asks which Farm when they have several), `STOCK <listing no.> <kg>` enters harvested stock (Preorders take theirs first, as on the web), `PRICE <listing no.> <price>` changes the price, `EXP <listing no.> <amount> <note>` logs an operating expense, and `SUGGEST <listing no.>` replies with the suggested price and the Reference Price (ticket 03 when present). Each change goes through the confirmation code. Crop names match crop types by name or a short alias list Staff keep.

**Blocked by:** 16

**Status:** ready-for-agent

- [ ] Commands with confirmation, using the same services as the API
- [ ] Crop alias list for Staff
- [ ] Clear error texts under 160 characters
- [ ] Tests per command
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
