# 05: Listings: app and SMS share the rules (candidate E)

**Source:** Architecture review of 2026-12-21 (candidate E), decisions Q28–Q32 in `../spec.md`.

**Status:** resolved (branch arch-05-listing-module)

**Blocked by:** 03 (stock entry calls the lifecycle); 02 (the gate inside the Listing operations)

## Problem

`create_listing` and `update_listing` in `farmers/marketplace.py` raise DRF `ValidationError` and `Http404`, so the SMS adapter (`farmers/sms_commands.py`) pre-validates with `CropListingInput`, translates DRF exceptions, keeps its own map-pin check (`has_pin`, vs `refuse_unpinned`) and re-wraps the Crop Type check. `update_listing` reaches `businesses.order_flow.enter_stock` by a function-local import.

## What to build

- A Listing module (post, change price or stock, take down) that refuses in plain terms with a code and the field it is about, e.g. `price_not_positive`, `farm_no_pin`, `crop_type_not_supported`, `stock_below_ordered` (Q28).
- Each adapter checks only its own format (SMS parser; app JSON); every rule lives in the Listing module (Q29). The app renders today's JSON field errors; SMS renders its catalogue reply.
- One map-pin rule: a visible Listing needs a pinned Farm; a hidden one may wait (SMS `LIST` is always visible, so refused until pinned, as today) (Q30).
- Adding stock calls the Order lifecycle (03) openly so Preorders take their share first (Q31).
- No SMS take-down command here (Q32; ticket 08).

## Tests

- Listing module tests without the API client, one per rule and code.
- One HTTP and one SMS test per refusal that each adapter renders it as today.

## Checklist

- [x] Listing module with coded refusals
- [x] HTTP and SMS adapters only translate; SMS copies of checks deleted
- [x] Stock entry through the lifecycle
- [x] Tests at the agreed seams
- [x] Docs: API_GUIDE, farmers/MOBILE_API_CHANGELOG.md (add-only codes), docs/ARCHITECTURE.md, docs/CHANGELOG.md

## Comments

### 2026-12-22 — built (branch arch-05-listing-module)

Built as specified: `farmers/listings.py` (`post`, `change`, `take_down`,
`check_post`, `check_change`; `NewListing`, `NewCrop`, `ExistingCrop`,
`ListingChange`, `TAKE_DOWN`; `ListingRefused(code, field, message)`).
`marketplace.py` reads the JSON and renders `http_error()`; `sms_commands.py`
reads the parser's words and texts `listing_refused()`. `has_pin`,
`unsupported`, `listing_input` and the serializer pre-validation are gone
from the SMS side. `enter_stock` is imported at the top, and
`farmers.listings` is a layer in `businesses/test_import_order.py`. Tests:
`farmers/test_listings.py` (module, no API client, one per rule and code)
and `farmers/test_listing_refusals.py` (one HTTP and one SMS test per
refusal; written and run green against the old code first, then kept green
through the change; the module tests were run red first).

Decisions the spec didn't settle, each the option closest to today:

- **`price_not_positive` became `price_negative`** (and `stock_negative`):
  today a price or stock of 0 is accepted (DRF `min_value=0`), by the app
  and by SMS, so the rule is "never negative" and the name says so. If 0
  should be refused, that is a behaviour change to decide separately.
- **No `stock_below_ordered`:** no such rule exists today. Stock entered
  below the accepted Preorders is taken by them and the shortfall alerted
  (`order_flow.enter_stock`, ticket 26), never refused. Left as is.
- **The other codes:** `farm_not_found`, `crop_not_found`,
  `crop_type_not_found`, `listing_not_found` (the old `Http404`s; the app
  still gets DRF's `"No <Model> matches the given query."`),
  `crop_has_no_type` (its message stays a bare string in JSON, as always),
  `crop_type_waiting`, `crop_type_rejected`, `crop_type_not_supported`,
  `category_retired`, `farm_no_pin`.
- **Codes are not on the wire.** Q28 keeps today's JSON; adding a `code`
  key into a field-error dict would read as a field to apps and the portal
  forms that show every key. Documented in API_GUIDE for reference.
- **Format vs rule:** which of mode A/B and its fields (`crop_id` vs
  `farm_id`+`crop_type_id`, stock only in mode B) is the JSON's shape and
  stays in `CropListingInput`; the module's types make a wrong shape
  impossible (`NewCrop` has stock, `ExistingCrop` none). Never negative is
  the module's rule, so the serializers lost `min_value=0`. Consequence: one
  refusal at a time (a negative amount is reported after the body's other
  field errors, not beside them). Single errors read as before.
- **Order of checks kept:** amounts, gate, ownership, crop type, pin, as
  before. SMS `LIST` still asks the gate first (`refuse_if_waiting`) and the
  crop type's rule (`refuse_unlistable`) before asking which Farm, so every
  before-code reply comes in today's order.
- **One SMS reply changed:** a Farm's pin lost between `LIST` and `YES` now
  gets `reply.farm_no_pin` (one code, one reply) instead of `reply.not_done`
  with the API message. Rare (a pin is only ever added); tested.
- **Out of scope, left in their views:** the schedule
  (`listings/<id>/calendar/`) and markup (`.../pricing/`) PATCHes, which
  ask the gate themselves (ARCHITECTURE §20 item 42). No SMS command
  reaches them, so no rule is written twice.
- `businesses/test_new_commitments.py` still drives `create_listing` /
  `update_listing`, now the HTTP adapter functions over the module, so the
  gate's own tests are unchanged.

