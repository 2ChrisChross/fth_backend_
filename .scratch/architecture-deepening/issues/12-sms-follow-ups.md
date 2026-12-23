# 12: SMS follow-ups: put a Listing back on sale, honest STOCK reply, ORDERS paging

**Source:** follow-ups found while building architecture tickets 08 and 10 (spec.md "Built" section; ARCHITECTURE §20 item 43). Owner, 2026-12-24: "Continue on working while I'm gone and do as much work as possible without my help".

**Status:** ready-for-agent

**Blocked by:** none

## What to build
1. **`ON <listing>`**: an SMS-only Farmer puts a Listing they took down (`OFF`) back on sale, mirroring `OFF` (architecture ticket 08: `farmers/sms_commands.py`, its YES-code confirmation, `farmers/test_sms_take_down.py`). Go through the Listing module (`farmers/listings.py`) exactly as the app's `PATCH is_active=true` does, so every rule is the same: a deleted Listing can't come back (404-like refusal), and if putting back on sale is a New Commitment there (check `listings.change` and GLOSSARY: New Commitment) it waits while Ratings Due, with the same reply the app's refusal maps to. Add `ON` to `HELP`/`NEXT_STEPS` where `OFF` is.
2. **`STOCK` on a hidden Listing**: today it replies `done.stock` "now has <kg>kg for sale" though it stays off sale. Reply with a new catalogue message saying the stock is saved and the Listing is still off sale (and how to put it back: `ON <id>`). `PRICE` likewise if its reply says "for sale".
3. **`ORDERS` paging**: since ORDERS names its next commands it shows fewer Orders and ends "More in the app" even to Farmers without the app. Add `ORDERS 2`, `ORDERS 3`… (same order, same page size as now), and end a page with "More: ORDERS <n+1>" instead of "More in the app".
All texts through the SMS catalogue (`shared/sms_catalogue.py`), English now, keyed so Filipino and Kapampangan can be added later (ADR 0008; capstone decision). Message length: keep within the catalogue's existing SMS length checks.

## Tests
Test-first at the SMS seam (inbound command → reply text and the Listing's state), as the existing SMS command tests do. A deleted Listing, someone else's Listing, a Listing already on sale, Ratings Due, wrong YES code.

## Docs
API_GUIDE.md (SMS commands), docs/ARCHITECTURE.md (remove/update §20 item 43), docs/CHANGELOG.md, farmers/MOBILE_API_CHANGELOG.md only if the app sees anything (it shouldn't), dashboard/ADMIN_GUIDE.md if it lists SMS commands.

## Comments
