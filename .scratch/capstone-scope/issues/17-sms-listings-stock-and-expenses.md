# 17: SMS Listings, stock and expenses

**Paper:** Farmer 2 (listing creation, cost entry)

**What to build:** Farmers manage Listings by text: `LIST <crop> <kg> <price>` creates a Listing on their only Farm (or asks which Farm when they have several), `STOCK <listing no.> <kg>` enters harvested stock (Preorders take theirs first, as on the web), `PRICE <listing no.> <price>` changes the price, `EXP <listing no.> <amount> <note>` logs an operating expense, and `SUGGEST <listing no.>` replies with the suggested price and the Reference Price (ticket 03 when present). Each change goes through the confirmation code. Crop names match crop types by name or a short alias list Staff keep.

**Blocked by:** 16

**Status:** resolved (branch cap-17-sms-listings)

- [x] Commands with confirmation, using the same services as the API
- [x] Crop alias list for Staff
- [x] Clear error texts under 160 characters
- [x] Tests per command
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Built 2026-12-20. Services extracted in `farmers/marketplace.py` (`create_listing`, `update_listing`, `add_expense`); the Farmer API views and the SMS actions both call them, and each SMS handler validates with the API's serializer before asking for a code, then again at `YES`.
- **Reference Price deferred:** ticket 03 (DA reference prices) is not built on this branch, so `SUGGEST` replies with the suggested price from expenses only, marked an estimate. When ticket 03 lands, add `{reference}` to `suggest.price` (or a second message) in `shared/sms_catalogue.py` and a value in `farmers/sms_commands.suggest_command`.
- Crop Aliases: new `CropAlias` model (`CROP_ALIASES`, `farmers.0020_crop_aliases`), the Staff **Crop names** page (`/dashboard/crop-names/`, permission `farmers.manage_crop_aliases`, menu group Orders, audited). Matching is the crop type's own name (any case, extra spaces ignored) first, then an alias. Aliases are global, not per language; that fits "command words are the same in every language" and lets Staff add Tagalog/Kapampangan crop names now.
- Farm choice: with several Farms the reply lists `F<id> <name>` and the Farmer sends LIST again ending with `F<id>` (no follow-up state is kept). Farm ids rather than 1, 2, 3 so a Farm added in between can't change which one a number means.
- `LIST` creates an active Listing titled with the crop type's name, Buyer Pickup only (Farmer Delivers off), on a new Crop with an empty harvest calendar at the Farm's address. Batch number, harvest calendar and Farmer Delivers stay app-only.
- `EXP` is dated today in Philippine time; the note becomes the expense `tag` (cut to 30 characters in texts, stored as sent within the serializer's limit).
- Numbers accept `45`, `45.50`, `1,200`, `P45`/`PHP45`/`₱45` and `100kg`; Listing numbers may start with `#`.
- Confirmation round trip (deferred from ticket 16) is tested here through LIST: once only, expiry, other phone, three wrong codes, code masked in the SMS log.
- 2026-12-20 (lead, on merging with ticket 05): `LIST` refuses a crop type with no category (not a fruit, vegetable, grain or legume) before sending a code, with the API's message as `reply.not_done`.
