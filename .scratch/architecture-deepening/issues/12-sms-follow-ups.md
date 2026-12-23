# 12: SMS follow-ups: put a Listing back on sale, honest STOCK reply, ORDERS paging

**Source:** follow-ups found while building architecture tickets 08 and 10 (spec.md "Built" section; ARCHITECTURE §20 item 43). Owner, 2026-12-24: "Continue on working while I'm gone and do as much work as possible without my help".

**Status:** resolved (branch sms-follow-ups)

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

- 2026-12-24: Built (the owner asked to keep working without them).
  **`ON <listing>`** (`farmers/sms_commands.py`: `on_command`, action `on`,
  `PUT_ON_SALE`): what I found in `listings.change` is that putting a
  Listing back on sale is not `takes_down_only`, so it asks the New
  Commitment gate (`CHANGE_LISTING`) exactly as the app's `PATCH
  is_active=true` does (403 `ratings_pending` there), and also the map-pin
  rule for a hidden Listing put up. So `ON` calls `refuse_if_waiting`
  before the code, like `STOCK`/`PRICE`, and the gate runs again at `YES`;
  both reply `rating.first`/`rating.first_many`. `PUT_ON_SALE` is tested to
  equal what `CropListingUpdate` + `listing_change` build for `{"is_active":
  true}`. A deleted Listing is not in `owned_listings`, so it gets
  `reply.listing_unknown` (also when deleted between `ON` and `YES`). GLOSSARY
  New Commitment only said "posting a Listing or changing its price or
  stock"; it now also names "putting it back on sale", and Ratings Due names
  `ON`, matching the code (no behaviour changed). Texts: `confirm.on`
  "FTH: Put Listing 12 Tomato back on sale? Buyers can order it then. Reply
  YES 4821 within 10 min to confirm. Not you? Ignore this.", `done.on`
  "FTH: Listing 12 Tomato is on sale again: 80kg at P45.00/kg.",
  `reply.on_already` "FTH: Listing 12 Tomato is already on sale. To take it
  off sale, send OFF 12.", `usage.on` "FTH: Send ON <Listing no.> to put a
  Listing you took off sale back on sale, e.g. ON 12.". `done.off` and
  `reply.off_already` now end "To sell it again, send ON 12 or put it on
  sale in the app." (the app kept, `LIST` dropped).
  Decisions: the gate is asked before "already on sale", as the app's
  `_checked_change` does (so while Ratings Due, `ON` on a Listing already up
  gets the rate prompt); `ON` goes after `OFF` in `reply.help` (156 of 160);
  `NEXT_STEPS` doesn't name `ON` (nor `OFF`): it lists Order actions only,
  so "add to NEXT_STEPS where OFF is" meant nothing to add.
  **`STOCK` on a hidden Listing**: `done.stock_hidden` "FTH: Stock saved:
  Listing 12 Tomato has 80kg. It is still off sale; to sell it, send ON
  12." `done.price` ("is now P52.00/kg") never said "for sale", so `PRICE`
  is unchanged (a test pins it).
  **`ORDERS` paging** (`page_reply`; parser `orders_args`): `ORDERS <n>`, page
  1 by default; each page filled like page 1 was (all that's left if it
  fits, else as many as fit, at least one), newest first; every page but
  the last ends "More: ORDERS <n+1>" (no full stop after the command). New
  `orders.page_more` "FTH 3 Orders, page 2: <items>. More: ORDERS 3",
  `orders.page_last` "FTH 3 Orders, page 3: <items>", `orders.page_none`
  "FTH: No page 4: your Orders end on page 3. Send ORDERS for the newest.";
  no Orders is `orders.none` on any page. `usage.orders` adds "ORDERS 2 for
  more.". Decisions: pages are worked out on each request (nothing stored),
  so an Order made between `ORDERS` and `ORDERS 2` moves the rest along;
  `ORDERS` followed by anything but a page number 1-9999 now gets the
  `ORDERS` help, where extra words were ignored before (every other command
  refuses extra words the same way). Catalogue checks: `page`, `pages`,
  `next` have long values; one item with its commands fits every page
  message. Tests: `farmers/test_sms_put_back.py` (new),
  `farmers/test_sms_orders.py` (`OrdersPagingTests`),
  `farmers/test_sms_take_down.py`, `shared/test_sms_parser.py`,
  `shared/test_sms_catalogue.py`.
